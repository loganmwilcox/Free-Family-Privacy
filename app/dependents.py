"""Guardian-only local reviews. No adult case, destination, dispatch or field-release path."""

from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import Field
from sqlalchemy import Text, delete, select, update
from sqlalchemy.orm import Mapped, Session, mapped_column

from app import operations as ops
from app.auth import Credentials, User, current_user, reauthenticate
from app.config import settings
from app.crypto import seal, unseal
from app.db import Base, audit, get_db, now, uid
from app.identity import BrokerId, Input, Profile, access
from app.models import Task, subject_key

router = APIRouter(prefix="/api/dependents")
LABELS = ("Clover", "Fern", "Maple", "Pine", "Oak", "Birch", "Elm", "Cedar", "Spruce", "Palm")
REVIEW = "guardian_review"


class Dependent(Base):
    __tablename__ = "dependents"
    id: Mapped[str] = mapped_column(primary_key=True, default=uid)
    profile_id: Mapped[str] = subject_key()
    revision: Mapped[int] = mapped_column(nullable=False)
    encrypted: Mapped[str] = mapped_column(Text)
    __mapper_args__ = {"version_id_col": revision}

    def context(self, profile):
        return f"guardian:{profile.owner_id}:{profile.id}:{self.id}:local-review"


class Declaration(Input):
    profile_id: str = Field(max_length=36)
    label: str = Field(max_length=12)
    relationship: Literal["parent", "legal_guardian", "adult_guardian"]
    birth_year: int | None = Field(None, ge=1900, le=9999)
    authority_confirmed: bool
    agreement: bool = False
    review_removal: bool = False
    days: int = Field(90, ge=1, le=90)
    verification: Credentials | None = None


class Subject(Input):
    profile_id: str = Field(max_length=36)
    dependent_id: str = Field(max_length=36)


class Observation(Subject):
    broker_id: BrokerId
    outcome: Literal["possible", "unknown", "not_seen"]


class Review(Subject):
    broker_id: BrokerId
    observation_id: str = Field(max_length=36)
    decision: Literal["dismiss", "hold", "assess"]
    corroborated: bool = False
    provider_accepts_guardian: bool = False
    authority_checked: bool = False
    eligibility_checked: bool = False


class GuardianDraft(Subject):
    broker_id: BrokerId
    observation_id: str = Field(max_length=36)
    action: Literal["draft", "record_sent"]
    confirmed_listing: bool
    sent_manually: bool = False


def _scope(body, at):
    if not body.authority_confirmed or body.label not in LABELS:
        raise HTTPException(422, "Choose a local label and confirm your authority")
    year = datetime.fromtimestamp(at, UTC).year
    expires = at + body.days * ops.DAY
    if body.relationship == "adult_guardian":
        if body.birth_year is not None:
            raise HTTPException(422, "Do not supply an adult's birth year")
        band = "adult"
    else:
        if body.birth_year is None or not 0 <= year - body.birth_year < 18:
            raise HTTPException(422, "Child enrollment ends in the year they turn 18")
        band = "child" if year - body.birth_year < 13 else "teen"
        transition = body.birth_year + (13 if band == "child" else 18)
        expires = min(expires, int(datetime(transition, 1, 1, tzinfo=UTC).timestamp()))
    if band != "child" and not body.agreement:
        raise HTTPException(422, "The dependent must agree to this local review")
    # Nothing supplied for account verification or the precise birth year is retained.
    return {
        "label": body.label,
        "relationship": body.relationship,
        "age_band": band,
        "agreement": body.agreement,
        "review_removal": body.review_removal,
        "granted_at": at,
        "expires": expires,
        "observations": [],
    }


def _rows(db, profile):
    return db.scalars(select(Dependent).filter_by(profile_id=profile.id).order_by(Dependent.id))


def _active(entry, at):
    return entry["granted_at"] <= at < entry["expires"]


def _tasks(profile, observations):
    return (
        Task.profile_id == profile.id,
        Task.kind == REVIEW,
        Task.id.in_([o["id"] for o in observations]),
    )


def _prune_observations(db, profile, entry, cutoff):
    old = [o for o in entry["observations"] if o["at"] < cutoff]
    if not old:
        return False
    db.execute(delete(Task).where(*_tasks(profile, old)))
    entry["observations"] = [o for o in entry["observations"] if o["at"] >= cutoff]
    return True


def _erase(db, profile, row, entry):
    db.execute(delete(Task).where(*_tasks(profile, entry["observations"])))
    db.delete(row)


def purge(db, profile, cutoff):
    at = now()
    for row in _rows(db, profile):
        entry = unseal(row.encrypted, row.context(profile))
        if entry["expires"] <= at:
            _erase(db, profile, row, entry)
        elif _prune_observations(db, profile, entry, cutoff):
            row.encrypted = seal(entry, row.context(profile))


def after_restore(db):
    # Logical backups deliberately omit dependent data and declarations.
    db.execute(delete(Task).where(Task.kind == REVIEW))


@router.get("")
def records(
    profile_id: str,
    user: User = Depends(current_user),
    db: Session = Depends(get_db, scope="function"),
):
    profile = access(db, user, profile_id, owner_only=True)
    at = now()
    entries = []
    for row in _rows(db, profile):
        entry = unseal(row.encrypted, row.context(profile))
        if _active(entry, at):
            entry["observations"] = [
                o for o in entry["observations"] if o["at"] >= at - profile.retention_days * ops.DAY
            ]
            entries.append({"id": row.id, **entry})
    return {"entries": entries, "labels": LABELS, "year": datetime.fromtimestamp(at, UTC).year}


@router.post("")
def enroll(
    body: Declaration,
    user: User = Depends(current_user),
    db: Session = Depends(get_db, scope="function"),
):
    profile = access(db, user, body.profile_id, owner_only=True)
    if not settings.demo:
        if not body.verification:
            raise HTTPException(403, "Confirm your password and a fresh authenticator code")
        reauthenticate(db, user, body.verification)
    # Serialize the per-owner label limit also on SQLite, which ignores FOR UPDATE.
    if db.get_bind().dialect.name == "sqlite":
        db.execute(
            update(Profile)
            .filter_by(id=profile.id, owner_id=user.id)
            .values(policy_version=Profile.policy_version)
        )
    profile = ops.guard(db, profile)
    at = now()
    entry = _scope(body, at)
    purge(db, profile, at - profile.retention_days * ops.DAY)
    for current in _rows(db, profile):
        if unseal(current.encrypted, current.context(profile))["label"] == body.label:
            raise HTTPException(409, "That local label is already in use")
    row = Dependent(id=uid(), profile_id=profile.id)
    row.encrypted = seal(entry, row.context(profile))
    db.add(row)
    audit(db, user.id, profile.id, "dependent.enrolled")
    return {"id": row.id}


def _load(db, user, body, *, revoke=False):
    profile = access(db, user, body.profile_id, owner_only=True)
    if revoke:
        ops.installation(db, lock=True)
    else:
        profile = ops.guard(db, profile, body.broker_id)
        ops.broker(body.broker_id)
    row = db.scalar(
        select(Dependent).filter_by(id=body.dependent_id, profile_id=profile.id).with_for_update()
    )
    if not row:
        raise HTTPException(404, "Dependent unavailable")
    entry = unseal(row.encrypted, row.context(profile))
    if not revoke and not _active(entry, now()):
        raise HTTPException(409, "Guardian authority ended. Review enrollment in Family.")
    return profile, row, entry


@router.post("/observe")
def observe(
    body: Observation,
    user: User = Depends(current_user),
    db: Session = Depends(get_db, scope="function"),
):
    profile, row, entry = _load(db, user, body)
    at = now()
    _prune_observations(db, profile, entry, at - profile.retention_days * ops.DAY)
    observations = entry["observations"]
    if any(o["state"] == "review" and o["broker_id"] == body.broker_id for o in observations):
        raise HTTPException(409, "Review the previous concern first")
    if len(observations) >= 64:
        raise HTTPException(409, "Observation limit reached for this enrollment")
    item = {
        "id": uid(),
        "broker_id": body.broker_id,
        "at": at,
        "outcome": body.outcome,
        "state": {"possible": "review", "unknown": "unknown", "not_seen": "unverified"}[
            body.outcome
        ],
    }
    if body.outcome == "possible":
        # Only this generic adult reminder crosses into the common task queue.
        item["id"] = ops.task(db, profile.id, REVIEW, due=at, reference=item["id"]).id
    observations.append(item)
    row.encrypted = seal(entry, row.context(profile))
    audit(db, user.id, profile.id, "dependent.observed")
    return item


def _eligible(broker):
    return (
        broker["category"] == "People Search Site"
        and broker.get("researched")
        and not any(broker.get(k) for k in ("restricted", "unavailable", "conflicts"))
        and broker.get("health") not in {"changed", "unsupported"}
    )


@router.post("/review")
def review(
    body: Review,
    user: User = Depends(current_user),
    db: Session = Depends(get_db, scope="function"),
):
    profile, row, entry = _load(db, user, body)
    at = now()
    item = next((o for o in entry["observations"] if o["id"] == body.observation_id), None)
    if (
        not item
        or item["broker_id"] != body.broker_id
        or item["state"] != "review"
        or item["at"] < at - profile.retention_days * ops.DAY
    ):
        raise HTTPException(409, "This observation is unavailable for review")
    status = "dismissed" if body.decision == "dismiss" else "held"
    if body.decision == "assess":
        if not entry["review_removal"]:
            raise HTTPException(403, "This enrollment does not allow removal eligibility review")
        # Directory and adult workflow data can only constrain this assessment.
        # A positive result is a local assertion, never permission to contact anyone.
        broker = ops.broker(body.broker_id)
        if not _eligible(broker):
            status = "restricted"
        elif (
            body.corroborated
            and body.provider_accepts_guardian
            and body.authority_checked
            and body.eligibility_checked
        ):
            status = "manual_only"
    item.update(state=status, reviewed_at=at)
    row.encrypted = seal(entry, row.context(profile))
    db.execute(
        update(Task).where(*_tasks(profile, [item])).values(active_key=None, completed_at=at)
    )
    audit(db, user.id, profile.id, "dependent.reviewed")
    return item


@router.post("/draft")
def draft(
    body: GuardianDraft,
    user: User = Depends(current_user),
    db: Session = Depends(get_db, scope="function"),
):
    profile, row, entry = _load(db, user, body)
    at = now()
    broker = ops.broker(body.broker_id)
    latest = next(
        (o for o in reversed(entry["observations"]) if o["broker_id"] == body.broker_id), None
    )
    if (
        not body.confirmed_listing
        or entry["relationship"] not in {"parent", "legal_guardian"}
        or entry["age_band"] not in {"child", "teen"}
        or not entry["review_removal"]
        or not latest
        or latest["id"] != body.observation_id
        or latest["state"] != "manual_only"
        or latest["at"] < at - profile.retention_days * ops.DAY
        or latest.get("requested_at")
        or not _eligible(broker)
    ):
        raise HTTPException(409, "Review an eligible, confirmed public listing first.")
    if body.action == "record_sent":
        if not latest.get("drafted_at") or not body.sent_manually:
            raise HTTPException(409, "Review the draft and confirm the manual request first.")
        latest["requested_at"] = at
        result = {"recorded": True}
        audit(db, user.id, profile.id, "dependent.manual_request_recorded")
    else:
        latest["drafted_at"] = at
        result = {
            "draft": (
                f"To the privacy team at {broker['name']},\n\n"
                "I am the parent or legal guardian of a minor whose information is publicly "
                "visible at [exact listing URL]. Please suppress this listing and prevent its "
                "republication. Please tell me how to verify my authority securely, using only "
                "the minimum necessary information, and confirm the outcome."
            )
        }
        audit(db, user.id, profile.id, "dependent.drafted")
    row.encrypted = seal(entry, row.context(profile))
    return result


@router.post("/revoke")
def revoke(
    body: Subject,
    user: User = Depends(current_user),
    db: Session = Depends(get_db, scope="function"),
):
    profile, row, entry = _load(db, user, body, revoke=True)
    _erase(db, profile, row, entry)
    audit(db, user.id, profile.id, "dependent.revoked")
    return {"revoked": True}
