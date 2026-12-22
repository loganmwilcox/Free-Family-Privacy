"""Owner-only discovery, monitoring and evidence intake. No transport authority."""

from dataclasses import asdict
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import Field
from sqlalchemy import delete, exists, func, select
from sqlalchemy.orm import Session

from app import migration
from app import operations as ops
from app.auth import User, current_user
from app.crypto import seal, unseal
from app.db import audit, get_db, now
from app.identity import access, discovery_fields, identifiers
from app.models import BrowserWork, Capture, CatalogBaseline, Task
from app.workflows import assisted, exports, manual
from app.workflows.store import Case, File, by_broker, find

router = APIRouter(prefix="/api/discovery")
DB = Depends(get_db, scope="function")
ACTOR = Depends(current_user)


class Subject(assisted.Strict):
    profile_id: str = Field(max_length=36)


class Search(Subject):
    broker_id: str = Field(max_length=128)


class Preview(Search):
    options: assisted.Options


class Check(Search):
    reading: assisted.Reading
    policy_version: int


class Confirm(Search):
    policy_version: int
    url: str = Field(min_length=1, max_length=1024, repr=False)
    shown: list[str] = Field(min_length=1, max_length=8)
    checked: Literal[True]


class Export(Search):
    policy_version: int
    authorized: bool
    format: Literal["csv", "jsonld"]
    evidence: str = Field(max_length=exports.MAX_BYTES, repr=False)


class Watch(Search):
    frequency: Literal["default", "weekly", "monthly", "quarterly", "off"]


def owner(db, user, body):
    profile = access(db, user, body.profile_id, owner_only=True)
    broker = ops.broker(body.broker_id)
    if broker.get("synthetic"):
        raise HTTPException(409, "Use the isolated scan for this broker")
    return ops.guard(db, profile, body.broker_id), broker


@router.post("/plan")
def preview(body: Preview, user: User = ACTOR, db: Session = DB):
    profile, broker = owner(db, user, body)
    audit(db, user.id, profile.id, "discovery.preview", broker["id"])
    return assisted.plan(broker, identifiers(profile), body.options)


@router.post("/watch")
def watch(body: Watch, user: User = ACTOR, db: Session = DB):
    from app.scheduler import schedule

    if body.frequency == "off":
        profile = access(db, user, body.profile_id, owner_only=True)
        ops.installation(db, lock=True)
        if not db.scalar(
            select(Case.id).filter_by(profile_id=profile.id, broker_id=body.broker_id)
        ):
            raise HTTPException(404, "Monitor unavailable")
    else:
        profile, _ = owner(db, user, body)
    at = now()
    file = by_broker(db, profile.id, body.broker_id, at)
    from app.workflows.recipes import SITES

    if (
        body.broker_id in SITES
        or file.data.get("source") == "fixture"
        or (file.case.progress == "dismissed" and body.frequency != "off")
    ):
        raise HTTPException(409, "Monitoring unavailable")
    file.data["monitor"] = body.frequency
    file.data.setdefault("source", "owner")
    if not file.case.sequence:
        file.case.progress = "manual"
        file.case.verification = "limited"
    file.save(db, "monitor_changed", at, frequency=body.frequency)
    schedule(db, profile, at)
    audit(db, user.id, profile.id, "discovery.schedule", file.case.id)
    return {"frequency": body.frequency}


def _reviews(profile_id, bid):
    return (
        select(Task)
        .where(
            Task.profile_id == profile_id,
            Task.broker_id == bid,
            Task.completed_at.is_(None),
            Task.kind.in_(("manual_discovery", "check_review", "recheck")),
            ~exists().where(BrowserWork.task_id == Task.id),
        )
        .with_for_update()
    )


def _finish_reviews(db, profile_id, bid, at):
    for task in db.scalars(_reviews(profile_id, bid)):
        task.completed_at = at
        task.active_key = None


def queue_review(db, profile, case, at, *, inconclusive=False):
    """One owner reminder per product. Callers guard consent and stops under lock."""
    if case.profile_id != profile.id or case.progress == "dismissed":
        return
    data = File.load(case).data
    if not inconclusive and data.get("monitor") == "off":
        return
    pending = db.scalar(_reviews(profile.id, case.broker_id))
    if pending:
        if inconclusive and pending.due_at and pending.due_at > at:
            pending.due_at = at
        return
    if inconclusive:
        kind = "check_review"
    elif case.exposure in {"confirmed", "reappeared"} and data["urls"]:
        kind = "recheck"
    else:
        kind = "manual_discovery"
    ops.task(db, profile.id, kind, case.broker_id, case.id, due=at)


@router.post("/import")
def import_evidence(body: Export, user: User = ACTOR, db: Session = DB):
    """Discover leads only. An old export is neither a fresh sighting nor an absence."""
    from app.scheduler import schedule

    profile, broker = owner(db, user, body)
    if not body.authorized or profile.policy_version != body.policy_version:
        raise HTTPException(409, "Review your discovery permissions before importing")
    result = exports.analyze(body.format, body.evidence, discovery_fields(profile), broker)
    at = now()
    file = by_broker(db, profile.id, body.broker_id, at)
    c, d = file.case, file.data
    if c.progress == "dismissed":
        raise HTTPException(409, "Review the dismissed case before tracking again")
    if not c.sequence:
        c.progress, c.verification = "review", "limited"
        d["source"] = "import"
        d["limitation"] = "Local file analysis only. Check the public listing before acting."
    # A successful file read cannot restore health after a restricted site check.
    if d.get("source") == "import":
        c.health = result["health"]
    if result["candidates"]:
        if "cleared" in d:
            result["outcome"] = "possible_return"
        if c.exposure == "unknown":
            c.exposure = "possible"
    # Retain the last actual observation, originals, deadlines and broker response.
    # Do not combine owner checks across a new, untrusted result.
    d.pop("checks", None)
    d.pop("observation_policy", None)
    method = "offline_" + body.format
    d["assessment"] = {**result, "method": method, "at": at}
    file.save(
        db,
        "export_analyzed",
        at,
        method=method,
        version=exports.VERSION,
        result=result["outcome"],
        confidence=result["confidence"],
        matches=len(result["candidates"]),
    )
    queue_review(db, profile, c, at, inconclusive=True)
    schedule(db, profile, at)
    audit(db, user.id, profile.id, "discovery.imported", c.id)
    return {"case_id": c.id, "outcome": result["outcome"], "confidence": result["confidence"]}


@router.post("/check")
def check(body: Check, user: User = ACTOR, db: Session = DB):
    profile, broker = owner(db, user, body)
    if profile.policy_version != body.policy_version:
        raise HTTPException(409, "Profile changed. Review the search again.")
    fields = discovery_fields(profile)
    reading = body.reading
    if reading.original:
        reading.original = manual._source(reading.original, broker["domains"])
    result = assisted.assess(reading, fields, broker)
    at = now()
    file = by_broker(db, profile.id, body.broker_id, at)
    if reading.original and reading.original not in file.data["urls"]:
        raise HTTPException(409, "Choose an existing listing for this case")
    if file.case.progress == "dismissed":
        raise HTTPException(409, "Review the dismissed case before tracking again")
    if not file.case.sequence:
        file.case.progress = "review"
        file.case.verification = "limited"
        file.data["source"] = "owner"
        file.save(db, "assisted_started", at)
    if result.outcome in {"confirmed", "possible"}:
        if result.outcome == "confirmed" or file.case.exposure not in {"confirmed", "reappeared"}:
            for candidate in reading.rows:
                file = manual.log_observation(
                    db,
                    profile.id,
                    broker,
                    fields,
                    candidate.model_dump(),
                    at,
                    profile.policy_version,
                )
    c, d = file.case, file.data
    c.health = result.health
    d["source"] = "owner"
    d["assessment"] = {**asdict(result), "at": at, "method": reading.method}
    if result.outcome != "confirmed":
        d.pop("observation_policy", None)
    if result.outcome == "not_observed":
        # Only previously corroborated URLs can contribute to a pair.
        if c.exposure in {"confirmed", "reappeared"} and d["urls"]:
            d["checks"] = assisted.paired(
                d.get("checks"),
                policy=profile.policy_version,
                originals=d["urls"],
                method=reading.method,
                reference=reading.original,
                at=at,
            )
            if d["checks"].get("second") == at:
                d["cleared"] = at
        d["limitation"] = (
            "Owner reports no listing on this check. Independent verification is still unavailable."
        )
    elif result.outcome != "confirmed":
        d.pop("checks", None)
        d["limitation"] = "Check inconclusive. Review access and identity before acting."
    if result.outcome in {"confirmed", "not_observed"}:
        _finish_reviews(db, profile.id, c.broker_id, at)
        checks = d.get("checks", {})
        if checks and not checks.get("second") and d.get("monitor") != "off":
            db.flush()
            due = checks["first"] + assisted.GAP_DAYS * ops.DAY if checks.get("first") else at
            ops.task(db, profile.id, "recheck", c.broker_id, c.id, due=due)
    file.save(
        db,
        "assisted_check",
        at,
        method=reading.method,
        result=result.outcome,
        confidence=result.confidence,
        reason=reading.outcome,
        original_checked=bool(reading.original),
    )
    if result.outcome not in {"confirmed", "not_observed"}:
        queue_review(db, profile, c, at, inconclusive=True)
    audit(db, user.id, profile.id, "discovery.assessed", c.id)
    return {"case_id": c.id, **asdict(result)}


@router.post("/confirm")
def confirm(body: Confirm, user: User = ACTOR, db: Session = DB):
    """The owner points at saved details the page shows. The usual matcher still decides."""
    profile, _ = owner(db, user, body)
    vault = {f["id"]: f for f in identifiers(profile) if f["discover"]}
    kinds = {"name", "first_name", "middle_name", "last_name", "email", "phone", "address"}
    kinds |= {"city", "state", "birth_year", "birth_date"}
    row, names = {"url": body.url}, []
    for ref in body.shown:
        field = vault.get(ref)
        if not field or field["kind"] not in kinds or field.get("to_year"):
            raise HTTPException(409, "Choose current details that you allow for discovery")
        kind, value = field["kind"], field["value"]
        if kind in {"name", "first_name", "middle_name", "last_name"}:
            names.append(field)
            continue
        if kind == "birth_date":
            kind, value = "birth_year", value[:4]
        if row.setdefault(kind, value) != value:
            raise HTTPException(409, "Choose one of each kind of detail")
    from app.autopilot import full_name

    row["name"] = full_name(names)
    reading = assisted.Reading(
        method="fresh_search", outcome="listings", complete=True, rows=[manual.Observation(**row)]
    )
    checked = Check(
        profile_id=body.profile_id,
        broker_id=body.broker_id,
        policy_version=body.policy_version,
        reading=reading,
    )
    result = check(checked, user, db)
    if result["outcome"] != "confirmed":
        raise HTTPException(
            422,
            "Those details could also fit someone else. Include an email and another detail, "
            "or a phone and birth year, if the page shows them.",
        )
    return result


def review_catalog(db, profile):
    """Compare stable IDs, including new releases with unchanged row counts."""
    context = f"catalog:{profile.id}"
    current = {b["id"] for b in ops.inventory()[1] if b["tier"] != "Synthetic"}
    baseline = db.get(CatalogBaseline, profile.id, with_for_update=True)
    if baseline:
        previous = set(unseal(baseline.encrypted, context))
        new = current - previous
        for bid in sorted(new):
            ops.task(db, profile.id, "new_broker", bid)
        if previous == current:
            return
        audit(db, None, profile.id, "catalog.changed")
    else:
        baseline = CatalogBaseline(profile_id=profile.id)
        db.add(baseline)
    baseline.encrypted = seal(sorted(current), context)


class Image(Subject):
    phase: Literal["before", "after"]
    image: dict = Field(max_length=3)
    redacted: Literal[True]


class Phase(Subject):
    phase: Literal["before", "after"]


def _capture_context(c, row):
    return f"capture:{c.profile_id}:{c.broker_id}:{c.id}:{row.phase}:{row.at}"


def _capture(db, user, body, cid, *, erase=False):
    profile = access(db, user, body.profile_id, owner_only=True)
    c = find(db, profile.id, cid)
    if erase:
        ops.installation(db, lock=True)
    else:
        ops.guard(db, profile, c.broker_id)
    row = db.get(Capture, (cid, body.phase), with_for_update=True)
    return c, row


@router.post("/{cid}/capture")
def capture(cid: str, body: Image, user: User = ACTOR, db: Session = DB):
    c, row = _capture(db, user, body, cid)
    if row:
        raise HTTPException(409, "Delete the previous image first")
    if len(migration._pixels(body.image)) > 160000:
        raise HTTPException(422, "Use a smaller redacted crop")
    count = db.scalar(
        select(func.count())
        .select_from(Capture)
        .join(Case)
        .where(Case.profile_id == body.profile_id)
    )
    if count >= 32:
        raise HTTPException(409, "Review retained screenshots before adding more")
    row = Capture(case_id=c.id, phase=body.phase, at=now())
    row.encrypted = seal(body.image, _capture_context(c, row))
    db.add(row)
    audit(db, user.id, c.profile_id, "capture.saved", cid)
    return {"at": row.at}


@router.post("/{cid}/view")
def view(cid: str, body: Phase, user: User = ACTOR, db: Session = DB):
    c, row = _capture(db, user, body, cid)
    if not row:
        raise HTTPException(404, "No image")
    audit(db, user.id, c.profile_id, "capture.viewed", cid)
    return {"png": migration._png(unseal(row.encrypted, _capture_context(c, row)))}


@router.post("/{cid}/erase")
def erase(cid: str, body: Phase, user: User = ACTOR, db: Session = DB):
    c, row = _capture(db, user, body, cid, erase=True)
    if row:
        db.delete(row)
        audit(db, user.id, c.profile_id, "capture.erased", cid)
    return {"erased": True}


def purge(db, profile, cutoff):
    db.execute(
        delete(Capture).where(
            Capture.case_id.in_(select(Case.id).filter_by(profile_id=profile.id)),
            Capture.at < cutoff,
        )
    )
