"""Shared policy checks and read models for API and scheduler."""

import json
from collections import Counter
from functools import lru_cache

from fastapi import HTTPException
from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.config import settings
from app.crypto import seal, unseal
from app.db import Audit, now, uid
from app.models import Installation, Job, Message, Report, Task

DAY = 86400


def installation(db: Session, *, lock=False, create=False) -> Installation:
    row = db.get(Installation, 1, with_for_update=True if lock else None, populate_existing=lock)
    if row is None:
        if not create:
            raise RuntimeError("Commission the installation before use")
        row = Installation(id=1, sentinel=seal({"demo": settings.demo}, "installation"))
        db.add(row)
        db.flush()
    if unseal(row.sentinel, "installation") != {"demo": settings.demo}:
        raise RuntimeError("Demo and household databases must be separate")
    return row


def lock_work(db):
    """Serialize task assignment and sensitive transitions, including on SQLite."""
    if db.get_bind().dialect.name == "sqlite":
        db.execute(
            update(Installation).where(Installation.id == 1).values(stopped=Installation.stopped)
        )
    return installation(db, lock=True)


def nonmail_holds(db, pid, *, admitted_task=None, web_site=None):
    from app.models import BrowserWork
    from app.workflows.store import Case

    pending = (
        select(Task.broker_id)
        .join(BrowserWork)
        .where(
            Task.profile_id == pid,
            Task.kind == "deletion",
            Task.completed_at.is_(None),
            BrowserWork.state.in_(("admitted", "uncertain")),
            Task.id != admitted_task,
        )
    )
    submitted = select(Case.broker_id).where(
        Case.profile_id == pid, Case.progress.in_(("submitted", "verifying"))
    )
    from app.models import WebVisit
    from app.visits import HOLD, distinct, group

    own = db.get(WebVisit, (pid, web_site)) if web_site else None
    sites = db.scalars(
        select(WebVisit).where(
            WebVisit.profile_id == pid,
            WebVisit.state.in_((*HOLD, "armed")),
            WebVisit.site != web_site,
        )
    )
    return set(db.scalars(pending.union(submitted))) | {
        bid for row in sites if not distinct(own, row) for bid in group(row.product)
    }


def delivery_holds(db, pid, *, exclude=None, for_browser=False, admitted_task=None, web_site=None):
    """Check the other channel's durable intent before authorizing any delivery."""
    from app.autopilot import ATTENTION, Outreach

    # Browser work must additionally avoid racing already queued mail. A courier
    # must be able to finish its own request or an explicitly authorized reminder.
    condition = (
        Outreach.state.not_in(("skipped", "bounced", "resolved"))
        if for_browser
        else Outreach.state.in_(("sending", "uncertain", *ATTENTION))
    )
    rows = db.scalars(
        select(Outreach).where(Outreach.profile_id == pid, Outreach.id != exclude, condition)
    )
    return nonmail_holds(db, pid, admitted_task=admitted_task, web_site=web_site) | {
        bid for row in rows for bid in unseal(row.encrypted, row.context)["brokers"]
    }


def guard(db, profile, broker_id=None, *, lock=True):
    from app.cases import scope
    from app.identity import Profile
    from app.registry import HOLDS

    system = installation(db, lock=lock)
    if lock:
        profile = db.get(Profile, profile.id, with_for_update=True, populate_existing=True)
    if (
        system.stopped
        or not profile
        or profile.suspended
        or not profile.authorized
        or profile.synthetic != settings.demo
    ):
        raise HTTPException(409, "Processing is paused or consent is missing")
    paused = set(json.loads(system.paused))
    if broker_id in HOLDS:
        raise HTTPException(409, HOLDS[broker_id])
    if broker_id and paused.intersection(scope(broker_id)):
        raise HTTPException(409, "Broker processing is paused")
    return profile


@lru_cache(maxsize=2)
def catalog(demo: bool):
    from app.registry import load_catalog

    rows = {b["id"]: b for b in load_catalog()}
    if demo:
        from app.cases import demo_brokers

        rows.update({b["id"]: b for b in demo_brokers()})
    from app.routes import book, guided

    mailed = {bid for route in book().values() for bid in route.brokers}
    listed = {bid for site in guided() for bid in (site["id"], *site["covers"])}
    for bid, row in rows.items():
        row["autopilot"] = bid in mailed
        row["guided"] = bid in listed
    fields = (
        "autopilot",
        "guided",
        "id",
        "name",
        "domains",
        "tier",
        "category",
        "health",
        "researched",
        "tested",
        "contact_validated",
        "discoverable",
        "local_discovery",
        "automated",
        "assisted",
        "verifiable",
        "parent",
    )
    return rows, [{k: b.get(k) for k in fields} for b in rows.values()]


def inventory():
    return catalog(settings.demo)


def broker(bid):
    row = inventory()[0].get(bid)
    if row is None:
        raise HTTPException(404, "Unknown broker")
    return row


INSTRUCTIONS = {
    "drop_check_45": "Check your California DROP request status at 45 days. This is a reminder only.",
    "drop_verify_90": "At 90 days, review DROP status and recheck any visible listings independently.",
    "web_visit": "A browser is waiting. Open Browser tasks in Action Center to continue.",
    "web_review": "The page changed or refused the request. Review Browser tasks for the guided route.",
    "web_uncertain": "The browser may have sent a request. Check your inbox and reconcile before repeating.",
    "browser": "Open Browser tasks in Action Center to review this session.",
    "guardian_review": "Open Family to review a private concern. No information is sent.",
    "new_broker": "New catalog entry. Check provenance and eligibility before deciding whether to monitor it.",
    "additional_exposure": "A confirmed check found another listing or a new matching detail. Review current requests before taking further action.",
    "returned": "A listing is visible again after two checks found nothing. Review it, then send a new request.",
    "still_listed": "The broker reported this as handled at least a week ago, but the listing is still visible. Send a new request or appeal.",
    "check_review": "Review this inconclusive check in Exposures. Stop at restrictions. No contact has been triggered.",
    "recheck": "Revisit the original listing and repeat a fresh search. Record each result in Exposures.",
    "target_review": "Open Custom targets in Brokers to review the private reference and reported response. Completing this reminder does not verify an outcome.",
    "research": "Check the current privacy policy, controller and no-cost routes. Keep unverified contacts quarantined.",
    "manual_discovery": "Check the public route manually. Stop at payment or authentication. Record only observations for your own profile.",
    "false_negative": "Compare the listing with your current and historical identifiers. Record a new observation only if it belongs to you.",
    "access": "Check for a free consumer disclosure route. Confirm eligibility and recipient before sharing any identifiers.",
    "deletion": "Review the original listing, match signals and minimum required fields before deciding whether to request deletion.",
    "appeal": "Review the denial and applicable deadlines. Prepare a local draft in Rights.",
    "follow_up": "Review the outstanding response or human verification step. Do not repeat an uncertain submission.",
    "email_review": "Inspect the original in the dedicated mailbox. Validate the sender independently. No link has been opened.",
    "deadline": "A tracked privacy request is due soon or overdue. Review the deadline and response before following up.",
    "health": "Scheduled checks have repeatedly failed. Investigate the integration and retry manually.",
    "catalog": "Review catalog changes and source provenance offline. Validate destinations before approving any integration.",
    "autopilot_reply": "A broker answered an Autopilot request and needs you. Open the original in your mailbox, check the sender, then mark it handled in Autopilot.",
    "mailbox": "Your mailbox refused the saved app password. Open Autopilot and connect it again.",
    "confirm": "Review this time-sensitive confirmation in the dedicated mailbox. Ignore unexpected instructions.",
}


def task(db, profile_id, kind, broker_id=None, case_id=None, due=None, reference=None):
    key = "/".join((profile_id, kind, broker_id or "", case_id or "", reference or ""))
    entry = db.scalar(select(Task).where(Task.active_key == key))
    if not entry:
        entry = Task(
            profile_id=profile_id,
            kind=kind,
            broker_id=broker_id,
            case_id=case_id,
            reason=kind,
            active_key=key,
            due_at=due,
        )
        db.add(entry)
        db.flush()
    return entry


def tasks(db, pid):
    from app.browser_tasks import work_summary
    from app.models import BrowserWork
    from app.registry import HOLDS

    return [
        dict(
            id=t.id,
            kind=t.kind,
            broker_id=t.broker_id,
            case_id=t.case_id,
            created_at=t.created_at,
            due_at=t.due_at,
            status="done" if t.completed_at else "open",
            detail=HOLDS.get(t.broker_id, INSTRUCTIONS[t.reason]),
            **({"browser": work_summary(t, w)} if w else {}),
        )
        for t, w in db.execute(
            select(Task, BrowserWork)
            .outerjoin(BrowserWork)
            .where(Task.profile_id == pid)
            .order_by(Task.completed_at.asc().nullsfirst(), Task.created_at.desc())
            .limit(500)
        )
    ]


def metrics(rows):
    return dict(
        total=len(rows),
        active=sum(x["exposure"] in ("confirmed", "reappeared") for x in rows),
        verified=sum(x["verification"] == "verified" and x["exposure"] == "absent" for x in rows),
        reappeared=sum(x["exposure"] == "reappeared" for x in rows),
        # Part of active. The owner found nothing twice, which is not independent proof.
        owner_absent=sum(
            bool(x.get("owner_absent")) and x["exposure"] in ("confirmed", "reappeared")
            for x in rows
        ),
        limited=sum(x["verification"] in ("limited", "unverifiable") for x in rows),
        pending=sum(
            x["progress"] in ("drafted", "prepared", "authorized", "submitted", "verifying")
            for x in rows
        ),
    )


def trend(rows, days=90):
    """Reconstruct end-of-day counts from observed events only, omitting prehistory."""
    today = now() // DAY
    events = sorted(
        ((e["at"], x["id"], e["exposure"]) for x in rows for e in x["history"] if "exposure" in e),
        key=lambda event: event[0],
    )
    if not events:
        return []
    by_case = {}
    result = []
    i = 0
    for day in range(max(today - days + 1, events[0][0] // DAY), today + 1):
        while i < len(events) and events[i][0] < (day + 1) * DAY:
            _, key, exposure = events[i]
            by_case[key] = exposure
            i += 1
        active = sum(v in ("confirmed", "reappeared") for v in by_case.values())
        result.append({"at": min(now(), (day + 1) * DAY - 1), "active": active})
    return result


def report(db, profile, days=30):
    from app.cases import case_states
    from app.reporting import summary

    rows = case_states(db, profile, redacted=True)
    snapshot = summary(db, profile, rows, days) | {
        "at": now(),
        "statuses": dict(Counter(r["verification"] for r in rows)),
    }
    rid = uid()
    db.add(
        Report(
            id=rid,
            profile_id=profile.id,
            at=snapshot["at"],
            encrypted=seal(snapshot, f"report:{profile.id}:{rid}"),
        )
    )
    return snapshot


def reports(db, pid):
    return [
        unseal(r.encrypted, f"report:{pid}:{r.id}")
        for r in db.scalars(
            select(Report).where(Report.profile_id == pid).order_by(Report.at.desc()).limit(60)
        )
    ]


def jobs(db, pid):
    return [
        {
            k: getattr(j, k)
            for k in (
                "id",
                "kind",
                "broker_id",
                "status",
                "due_at",
                "attempts",
                "last_error",
                "interval",
                "last_run",
            )
        }
        for j in db.scalars(select(Job).where(Job.profile_id == pid).order_by(Job.due_at))
    ]


def purge(db, profile):
    from app import cases, dependents, discovery, migration, rights, targets, visits

    cutoff = now() - profile.retention_days * DAY
    for model, column in (
        (Message, Message.at),
        (Task, Task.completed_at),
        (Report, Report.at),
        (Audit, Audit.at),
    ):
        db.execute(delete(model).where(model.profile_id == profile.id, column < cutoff))
    for module in (cases, rights, migration, targets, discovery, dependents, visits):
        module.purge(db, profile, cutoff)
