"""Private, owner-reported targets. Stored references are never network destinations."""

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import BigInteger, ForeignKey, Text, delete, select
from sqlalchemy.orm import Mapped, Session, mapped_column

from app import jurisdictions
from app import operations as ops
from app.auth import User, current_user
from app.crypto import seal, unseal
from app.db import Base, audit, get_db, now, uid
from app.identity import Profile, access
from app.models import Task
from app.workflows.references import display_reference, plain_label

router = APIRouter(prefix="/api/targets")
MAX_TARGETS = 500
# All follow-ups are voluntary operating intervals, never statutory deadlines.
INTERVALS = {
    "review": 7,
    "submitted": 30,
    "acknowledged": 14,
    "denied": 7,
    "claimed_suppressed": 30,
    "escalated": 14,
}
TRANSITIONS = {
    "review": {"submitted", "closed"},
    "submitted": {"escalated", "acknowledged", "claimed_suppressed", "denied", "closed"},
    "acknowledged": {"escalated", "claimed_suppressed", "denied", "closed"},
    "denied": {"review", "closed", "escalated"},
    "escalated": {"review", "closed", "claimed_suppressed", "denied"},
    "claimed_suppressed": {"review", "closed"},
    "closed": {"review"},
}


class Target(Base):
    __tablename__ = "custom_targets"
    id: Mapped[str] = mapped_column(primary_key=True, default=uid)
    profile_id: Mapped[str] = mapped_column(
        ForeignKey("profiles.id", ondelete="CASCADE"), index=True
    )
    created_at: Mapped[int] = mapped_column(BigInteger)
    updated_at: Mapped[int] = mapped_column(BigInteger)
    payload: Mapped[str] = mapped_column(Text)

    @property
    def context(self) -> str:
        return f"target:{self.profile_id}:{self.id}:{self.updated_at}"

    def contents(self) -> dict:
        return unseal(self.payload, self.context)


class Subject(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", hide_input_in_errors=True)
    profile_id: str = Field(min_length=1, max_length=36)


class Research(Subject):
    controller: str = Field(max_length=80, default="")
    policy: str = Field(max_length=1024, default="")
    channel: Literal["unknown", "manual", "email", "form"] = "unknown"
    jurisdiction: str = Field(default="voluntary", max_length=16)
    eligible: bool = False

    @field_validator("controller")
    @classmethod
    def label(cls, value):
        return plain_label(value).strip() if value else ""

    @field_validator("policy")
    @classmethod
    def reference(cls, value):
        return display_reference(value) if value else ""


class Check(Subject):
    surface: Literal["source", "index", "fresh_search"]
    outcome: Literal["visible", "not_observed", "inaccessible", "ambiguous", "failed"]


class Intake(Subject):
    category: Literal["search_result", "directory", "public_document", "public_filing", "other"]
    label: str = Field(min_length=1, max_length=80, repr=False)
    url: str = Field(min_length=1, max_length=1024, repr=False)
    request: Literal["access", "deletion", "suppression", "deindex", "correction", "redaction"]

    @field_validator("label")
    @classmethod
    def safe_label(cls, value: str):
        clean = plain_label(value).strip()
        if not clean:
            raise ValueError("Supply a descriptive service name")
        return clean

    @field_validator("url")
    @classmethod
    def reference(cls, value: str):
        return display_reference(value)


class Update(Subject):
    previous: str = Field(min_length=1, max_length=30)
    status: Literal[
        "review", "submitted", "acknowledged", "claimed_suppressed", "denied", "escalated", "closed"
    ]


def _owned(db, user, body):
    return ops.guard(db, access(db, user, body.profile_id, owner_only=True))


def _find(db: Session, profile_id: str, target_id: str) -> Target:
    row = db.scalar(
        select(Target)
        .filter_by(profile_id=profile_id, id=target_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if not row:
        raise HTTPException(404, "Target unavailable")
    return row


def _save(db: Session, row: Target, record: dict, status: str, actor: str):
    at = now() if record.get("history") else row.created_at
    row.updated_at = at
    record["status"] = status
    record.setdefault("history", []).append({"status": status, "at": at})
    if old := record.get("task_id"):
        task = db.scalar(
            select(Task).filter_by(id=old, profile_id=row.profile_id).with_for_update()
        )
        if task and task.completed_at is None:
            task.completed_at = at
            task.active_key = None
            db.flush()
    record["task_id"] = None
    record["due_at"] = None
    if status in INTERVALS:
        due = at + INTERVALS[status] * ops.DAY
        task = ops.task(db, row.profile_id, "target_review", due=due, reference=row.id)
        record.update(task_id=task.id, due_at=due)
        record.setdefault("reminders", []).append(task.id)
    row.payload = seal(record, row.context)
    db.add(row)
    audit(db, actor, row.profile_id, "target.updated", row.id)
    db.flush()
    return {"id": row.id, "status": status}


def _remove(db: Session, row: Target, actor: str | None):
    ids = row.contents().get("reminders", [])
    db.execute(
        delete(Task).where(
            Task.profile_id == row.profile_id, Task.kind == "target_review", Task.id.in_(ids)
        )
    )
    db.delete(row)
    audit(db, actor, row.profile_id, "target.erased", row.id)


def target_state(db: Session, profile: Profile) -> list[dict]:
    """Caller must first resolve owner-only access. Delegates receive an empty list."""
    result = []
    pending = set(
        db.scalars(
            select(Task.id).filter_by(
                profile_id=profile.id, kind="target_review", completed_at=None
            )
        )
    )
    for row in db.scalars(
        select(Target)
        .filter_by(profile_id=profile.id)
        .order_by(Target.updated_at.desc(), Target.id)
    ):
        data = row.contents()
        data.pop("reminders", None)
        if data.get("task_id") not in pending:
            data.update(due_at=None, task_id=None)
        result.append(
            {**data, "id": row.id, "created_at": row.created_at, "updated_at": row.updated_at}
        )
    return result


@router.post("")
def create(
    body: Intake,
    user: User = Depends(current_user),
    db: Session = Depends(get_db, scope="function"),
):
    profile = _owned(db, user, body)
    # The owner row serializes intake. Compare bounded decrypted values locally,
    # without creating a reusable plaintext-domain or URL fingerprint index.
    known = target_state(db, profile)
    if len(known) >= MAX_TARGETS:
        raise HTTPException(409, "Review existing targets before adding more")
    # The same page can require distinct requests to different search engines.
    if any(
        t["url"] == body.url
        and t["request"] == body.request
        and (
            body.category != "search_result"
            or t["category"] != "search_result"
            or t["label"].casefold() == body.label.casefold()
        )
        for t in known
    ):
        raise HTTPException(409, "That listing and request already have a target")
    row = Target(id=uid(), profile_id=profile.id, created_at=now())
    return _save(db, row, body.model_dump(exclude={"profile_id"}), "review", user.id)


@router.post("/{target_id}/update")
def update(
    target_id: str,
    body: Update,
    user: User = Depends(current_user),
    db: Session = Depends(get_db, scope="function"),
):
    profile = _owned(db, user, body)
    row = _find(db, profile.id, target_id)
    data = row.contents()
    if (
        data["status"] != body.previous
        or body.status not in TRANSITIONS[data["status"]]
        or len(data["history"]) >= 128
    ):
        raise HTTPException(409, "Status change unavailable. Review this target.")
    return _save(db, row, data, body.status, user.id)


def _annotate(db, row, data, actor, event):
    if len(data["history"]) >= 128:
        raise HTTPException(409, "Review the target history before continuing")
    # Adding evidence must never postpone an existing deadline.
    row.updated_at = now()
    data["history"].append({**event, "at": row.updated_at})
    row.payload = seal(data, row.context)
    audit(db, actor, row.profile_id, "target." + event["status"], row.id)
    return {"id": row.id}


@router.post("/{target_id}/research")
def research(
    target_id: str,
    body: Research,
    user: User = Depends(current_user),
    db: Session = Depends(get_db, scope="function"),
):
    profile = _owned(db, user, body)
    row = _find(db, profile.id, target_id)
    data = row.contents()
    if body.jurisdiction not in jurisdictions.JURISDICTIONS or (
        body.jurisdiction != "voluntary" and not (body.eligible and body.policy and body.controller)
    ):
        raise HTTPException(422, "Review the controller, policy and your eligibility first")
    data["research"] = body.model_dump(exclude={"profile_id"})
    return _annotate(db, row, data, user.id, {"status": "research_saved"})


@router.post("/{target_id}/check")
def check(
    target_id: str,
    body: Check,
    user: User = Depends(current_user),
    db: Session = Depends(get_db, scope="function"),
):
    profile = _owned(db, user, body)
    row = _find(db, profile.id, target_id)
    data = row.contents()
    if (body.surface == "index" and data["category"] != "search_result") or data[
        "status"
    ] == "closed":
        raise HTTPException(409, "Check the target and surface")
    # An owner observation can record a return, never verify independent absence.
    last = next(
        (
            e
            for e in reversed(data["history"])
            if e.get("surface") == body.surface and e.get("outcome") in {"visible", "not_observed"}
        ),
        {},
    )
    returned = body.outcome == "visible" and last.get("outcome") == "not_observed"
    if returned:
        task = ops.task(db, profile.id, "target_review", due=now(), reference=row.id)
        task.due_at = now()
        data.update(task_id=task.id, due_at=task.due_at)
        if task.id not in data.setdefault("reminders", []):
            data["reminders"].append(task.id)
    return _annotate(
        db,
        row,
        data,
        user.id,
        {
            "status": "returned" if returned else "checked",
            "surface": body.surface,
            "outcome": body.outcome,
        },
    )


@router.post("/{target_id}/delete")
def remove(
    target_id: str,
    body: Subject,
    user: User = Depends(current_user),
    db: Session = Depends(get_db, scope="function"),
):
    # A stop cannot prevent an owner from removing a stored reference.
    profile = access(db, user, body.profile_id, owner_only=True)
    ops.installation(db, lock=True)  # Serialize with retention in the worker.
    _remove(db, _find(db, profile.id, target_id), user.id)
    return {"deleted": True}


def purge(db: Session, profile: Profile, cutoff: int):
    for row in db.scalars(
        select(Target)
        .where(Target.profile_id == profile.id, Target.updated_at < cutoff)
        .with_for_update()
    ):
        _remove(db, row, None)
