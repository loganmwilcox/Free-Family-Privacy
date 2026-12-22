"""Database-backed leases with fencing. Only transactional local actions may be retried."""

import json
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime

from fastapi import HTTPException
from sqlalchemy import and_, or_, select, update

from app import db as database
from app import mail
from app import operations as ops
from app.config import settings
from app.db import audit, now, uid
from app.identity import Profile
from app.models import Domain, Job
from app.operations import DAY
from app.registry import HOLDS

LEASE = 180
MAX_FAILURES = 3
CHECKS = {"weekly": 7 * DAY, "monthly": 30 * DAY, "quarterly": 90 * DAY}


def _domain(job):
    if not job.broker_id:
        return f"{job.kind}/{job.profile_id}"
    from app.cases import scope

    return min(scope(job.broker_id))


def schedule(db, profile, at):
    from app.cases import Case, demo_brokers

    plans = [
        ("deadlines", None, DAY),
        ("retention", None, DAY),
        ("report", None, 30 * DAY),
        ("quarterly_report", None, 90 * DAY),
        ("catalog_review", None, 30 * DAY),
        ("private_review", None, 90 * DAY),
    ]
    if settings.mail_file and not settings.demo:
        plans.append(("inbox", None, 900))
    tracked = {c.broker_id: c for c in db.scalars(select(Case).filter_by(profile_id=profile.id))}

    from app.workflows.store import File

    synthetic = {b["id"] for b in demo_brokers()} if settings.demo else set()
    watches = {}
    if profile.authorized and not profile.suspended:
        for bid, case in tracked.items():
            if bid in synthetic:
                continue
            try:
                watches[bid] = File.load(case).data.get("monitor", "default")
            except ValueError:
                # A damaged case has no usable consent. Continue unrelated schedules.
                watches[bid] = "off"
                ops.task(db, profile.id, "health", bid, case.id)

    def interval(bid):
        if watches.get(bid) in CHECKS:
            return CHECKS[watches[bid]]
        case = tracked.get(bid)
        if profile.frequency == "monthly" and case and case.exposure in ("confirmed", "reappeared"):
            return 7 * DAY
        return CHECKS[profile.frequency]

    plans.extend(("discovery", bid, interval(bid)) for bid in sorted(synthetic))
    manual = [
        bid
        for bid, case in tracked.items()
        if bid not in synthetic
        and bid not in HOLDS
        and case.progress != "dismissed"
        and watches.get(bid) != "off"
    ]
    if not manual and not settings.demo:
        plans.append(("manual_review", None, CHECKS[profile.frequency]))
    plans.extend(("manual_review", bid, interval(bid)) for bid in manual)
    plans.extend(
        ("verification", c.broker_id, DAY)
        for c in db.scalars(select(Case).filter_by(profile_id=profile.id, progress="verifying"))
    )
    if not profile.authorized or profile.suspended:
        plans = [("retention", None, DAY)]
    else:
        from app.discovery import review_catalog
        from app.models import CatalogBaseline

        if not db.get(CatalogBaseline, profile.id):
            review_catalog(db, profile)
    current = {job.key: job for job in db.scalars(select(Job).filter_by(profile_id=profile.id))}
    keep = set()
    for kind, bid, interval in plans:
        key = f"{profile.id}/{kind}/{bid or ''}"
        keep.add(key)
        if key in current:
            job = current[key]
            if job.interval != interval:
                job.interval = interval
                job.due_at = (job.last_run or at) + interval
            continue
        due = at + interval
        if kind == "discovery" and bid not in tracked:
            due = at
        job = Job(
            key=key, profile_id=profile.id, kind=kind, broker_id=bid, interval=interval, due_at=due
        )
        db.add(job)
        if not db.get(Domain, _domain(job)):
            db.add(Domain(id=_domain(job)))
            db.flush()
    for key, job in current.items():
        if (
            key not in keep
            and job.status != "running"
            and profile.authorized
            and not profile.suspended
        ):
            db.delete(job)


def heartbeat(db, at):
    system = ops.installation(db, lock=True)
    from app import browser_tasks

    browser_tasks.recover(db, at)
    system.last_seen = at
    if system.stopped:
        return
    for profile in db.scalars(select(Profile).where(Profile.synthetic == settings.demo)):
        try:
            with db.begin_nested():
                schedule(db, profile, at)
        except ValueError:
            ops.task(db, profile.id, "health", reference="schedule")


def claim(db, at):
    """Short claim transaction. A stale worker cannot publish after lease recovery."""
    from app.cases import scope

    system = ops.installation(db)
    if system.stopped:
        return
    eligible = or_(
        and_(Job.status == "running", Job.lease_until <= at),
        and_(Job.status == "pending", Job.due_at <= at),
    )
    stmt = (
        select(Job)
        .join(Profile)
        .where(
            eligible,
            or_(Job.kind == "retention", and_(~Profile.suspended, Profile.authorized)),
            Profile.synthetic == settings.demo,
        )
        .order_by(Job.due_at, Job.id)
        .with_for_update(skip_locked=True, of=Job)
        .limit(50)
    )
    for job in db.scalars(stmt):
        if job.broker_id and set(json.loads(system.paused)).intersection(scope(job.broker_id)):
            continue
        domain = db.get(Domain, _domain(job), with_for_update=True)
        if not domain or domain.quarantined or domain.available > at:
            continue
        prior = job.lease
        token = uid()
        updated = db.execute(
            update(Job)
            .where(Job.id == job.id, Job.lease == prior, eligible)
            .values(lease=token, lease_until=at + LEASE, status="running")
            .execution_options(synchronize_session=False)
        )
        if updated.rowcount == 1:
            domain.available = at + LEASE
            domain.lease = token
            if prior:
                audit(db, None, job.profile_id, "job.recovered", job.id)
            db.expire(job)
            return job.id, token


def _run(db, profile, job, at, batch):
    from app import cases, rights

    if job.kind in ("discovery", "verification"):
        if not settings.demo or not profile.synthetic:
            raise ValueError
        if job.kind == "verification" and not db.scalar(
            select(cases.Case.id).filter_by(
                profile_id=profile.id, broker_id=job.broker_id, progress="verifying"
            )
        ):
            return
        c = cases.scan(db, profile, job.broker_id, at)
        if c.health in ("broken", "failed"):
            return False
    elif job.kind in {"report", "quarterly_report"}:
        ops.report(db, profile, 90 if job.kind == "quarterly_report" else 30)
    elif job.kind == "inbox":
        mail.process(db, profile, batch)
    elif job.kind == "retention":
        ops.purge(db, profile)
    elif job.kind == "catalog_review":
        from app.discovery import review_catalog

        review_catalog(db, profile)
        ops.task(db, profile.id, "catalog")
    elif job.kind in ("manual_review", "private_review"):
        kind = "access" if job.kind == "private_review" else "manual_discovery"
        if job.broker_id:
            case = db.scalar(
                select(cases.Case).filter_by(profile_id=profile.id, broker_id=job.broker_id)
            )
            from app.workflows.store import File

            if (
                not case
                or case.broker_id in HOLDS
                or case.progress == "dismissed"
                or File.load(case).data.get("monitor") == "off"
            ):
                return
            from app.discovery import queue_review

            queue_review(db, profile, case, at)
        else:
            ops.task(db, profile.id, kind)
    elif job.kind == "deadlines":
        for track in rights.rights_state(db, profile)["reminders"]:
            due = datetime.combine(
                date.fromisoformat(track["due_on"]), datetime.min.time(), tzinfo=UTC
            )
            ops.task(
                db,
                profile.id,
                "deadline",
                track["broker_id"],
                due=int(due.timestamp()),
                reference=track["id"],
            )
        for c in db.scalars(
            select(cases.Case).where(
                cases.Case.profile_id == profile.id, cases.Case.progress == "submitted"
            )
        ):
            due = cases.case_due(c)
            if due and due <= at:
                ops.task(db, profile.id, "follow_up", c.broker_id, c.id, due)
    else:
        raise ValueError("Unknown job kind")


def finish(db, claim_id, at, *, failed=False, batch=()):
    # Keep the lock order stable for concurrent claim, stop, consent and deletion.
    jid, token = claim_id
    system = ops.installation(db, lock=True)
    job = db.get(Job, jid, with_for_update=True, populate_existing=True)
    if not job or job.lease != token or job.lease_until <= at:
        return False
    domain = db.get(Domain, _domain(job), with_for_update=True)
    if domain.lease != token:
        return False
    job.status = "pending"
    domain.available = at + 5
    job.lease = job.lease_until = domain.lease = None
    try:
        profile = db.get(Profile, job.profile_id, with_for_update=True)
        if job.kind != "retention" or system.stopped or profile.synthetic != settings.demo:
            profile = ops.guard(db, profile, job.broker_id)
    except HTTPException:
        job.due_at = at + 60
        return False
    if not failed:
        failed = _run(db, profile, job, at, batch) is False
    if failed:
        job.attempts += 1
        domain.failures += 1
        job.last_error = "mail_unavailable" if job.kind == "inbox" else "check_failed"
        job.due_at = domain.available = at + min(3600, 60 * 2 ** (job.attempts - 1))
        if job.attempts >= MAX_FAILURES or domain.failures >= MAX_FAILURES:
            domain.quarantined = True
            job.status = "dead"
            ops.task(db, profile.id, "health", job.broker_id, reference=job.id)
        audit(db, None, profile.id, "job.failed", job.id)
    else:
        job.last_run = at
        job.due_at = at + job.interval
        job.attempts = domain.failures = 0
        job.last_error = None
        audit(db, None, profile.id, "job.completed", job.id)
    return True


def retry(db, profile, jid):
    job = db.scalar(
        select(Job).where(Job.id == jid, Job.profile_id == profile.id).with_for_update()
    )
    if not job or job.status != "dead":
        raise HTTPException(409, "No failed job to retry")
    domain = db.get(Domain, _domain(job), with_for_update=True)
    domain.quarantined = False
    domain.failures = domain.available = job.attempts = 0
    job.due_at = now()
    job.status = "pending"
    job.last_error = None


def tick():
    with database.Sessions.begin() as db:
        ticket = claim(db, now())
        inbox_id = None
        if ticket:
            job = db.get(Job, ticket[0])
            if job.kind == "inbox":
                inbox_id = job.profile_id
    if not ticket:
        return False
    try:
        batch = mail.fetch(inbox_id) if inbox_id else []
        with database.Sessions.begin() as db:
            finish(db, ticket, now(), batch=batch)
    except Exception:
        with database.Sessions.begin() as db:
            finish(db, ticket, now(), failed=True)
    return True


def run():
    settings.validate()
    with ThreadPoolExecutor(max_workers=settings.concurrency) as pool:
        next_beat = 0
        while True:
            try:
                if now() >= next_beat:
                    with database.Sessions.begin() as db:
                        heartbeat(db, now())
                    next_beat = now() + 30
                work = list(pool.map(lambda _: tick(), range(settings.concurrency)))
                time.sleep(0.5 if any(work) else 5)
            except Exception:
                print('{"event":"worker.unavailable","retry_seconds":10}', flush=True)
                time.sleep(10)


if __name__ == "__main__":
    run()
