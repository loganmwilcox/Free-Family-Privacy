"""Owner-only, offline request drafts and calendar reminders. No dispatcher."""

from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy import BigInteger, ForeignKey, Text, select
from sqlalchemy.orm import Mapped, Session, mapped_column

from app.auth import User, current_user
from app.crypto import seal, unseal
from app.db import Base, audit, get_db, now, uid
from app.identity import Profile, access
from app.models import Task
from app.operations import broker, guard

router = APIRouter(prefix="/api/rights", tags=["Privacy rights"])


@dataclass(frozen=True)
class Rule:
    title: str
    effective: date
    review: date
    source: str
    requirements: dict[str, str]
    request_days: int
    extension_days: int
    appeal_days: int
    free_responses: int


# Keep policy separate from templates and persistence. New laws need their own review.
TN = Rule(
    title="Tennessee Information Protection Act",
    effective=date(2025, 7, 1),
    review=date(2026, 12, 21),
    source="Tenn. Code Ann. §§ 47-18-3302 to 3305, 3308 to 3313",
    requirements={
        "resident": "I am a Tennessee resident acting for myself in a personal capacity.",
        "target": "This controller does business in Tennessee and targets residents here.",
        "revenue": "I verified its revenue exceeds $25 million.",
        "volume": "It handles personal information for at least 175,000 consumers in a calendar year or at least 25,000 with over 50% of gross revenue from selling personal information.",
        "scope": "I checked the information and controller are covered, including public record and sector exclusions.",
    },
    request_days=45,
    extension_days=45,
    appeal_days=60,
    free_responses=2,
)
ACTIONS = {
    "access": ("Access", "Please provide access to the personal information you process about me."),
    "confirm": (
        "Confirm processing",
        "Please confirm whether you process personal information about me.",
    ),
    "correct": (
        "Correct information",
        "Please correct the inaccuracies I identify through your secure correction process.",
    ),
    "delete": (
        "Delete information",
        "Please delete personal information provided by or obtained about me. Explain any retention or alternative suppression.",
    ),
    "copy": (
        "Portable copy",
        "Please provide a portable, readily usable copy of the personal information I supplied that you process by automated means, where technically feasible.",
    ),
    "sale": ("Opt out of sale", "I opt out of the sale of my personal information."),
    "ads": (
        "Opt out of targeted ads",
        "I opt out of processing my personal information for targeted advertising.",
    ),
    "profiling": (
        "Restrict profiling",
        "I opt out of profiling used to make decisions with legal or similarly significant effects on me.",
    ),
    "appeal": (
        "Appeal a refusal",
        "Please review your refusal of my previous request. Provide your decision and reasons in writing, together with any further review options.",
    ),
}
DISCLAIMER = "Draft for personal review. This is not legal advice. Nothing is sent or filed."
ESCALATION = [
    "Preserve the request, proof of receipt, identity checks, replies and material dates.",
    "Check the controller’s refusal and use its free appeal channel promptly. Keep the appeal and written outcome.",
    "For a denied Tennessee appeal, use the complaint method the controller provides to locate the attorney general independently. Verify the official channel and redact unrelated data.",
    "Describe the facts, disputed action and requested resolution. Review before filing. No complaint is submitted here.",
]


class RightsRecord(Base):
    __tablename__ = "rights_records"

    id: Mapped[str] = mapped_column(primary_key=True, default=uid)
    profile_id: Mapped[str] = mapped_column(
        ForeignKey("profiles.id", ondelete="CASCADE"), index=True
    )
    payload: Mapped[str] = mapped_column(Text)
    updated_at: Mapped[int] = mapped_column(BigInteger, default=now)

    @property
    def context(self) -> str:
        return f"rights:{self.profile_id}:{self.id}"

    def read(self) -> dict:
        return unseal(self.payload, self.context)

    def save(self, data: dict) -> None:
        self.payload = seal(data, self.context)
        self.updated_at = now()


Key = Annotated[str, StringConstraints(min_length=1, max_length=100)]


class RequestPlan(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)
    profile_id: Key
    broker_id: Key
    action: Key
    basis: Literal["voluntary", "TN"] = "voluntary"
    checks: list[Key] = Field(default_factory=list, max_length=10)
    received_on: str | None = Field(None, pattern=r"^\d{4}-\d{2}-\d{2}$")


class Update(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)
    profile_id: Key
    id: Key
    action: Literal["close", "deny", "extend"]
    notice_on: str | None = Field(None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    reason_given: bool = False


def _today() -> date:
    return datetime.fromtimestamp(now(), UTC).date()


def _observed(value: str | None) -> date:
    try:
        day = date.fromisoformat(value or "")
    except ValueError:
        raise HTTPException(422, "Enter the actual date of receipt.") from None
    if day > _today():
        raise HTTPException(422, "Receipt cannot be in the future.")
    return day


def _calendar(received: date, days: int) -> dict:
    due = received + timedelta(days=days)
    return {"due_on": due.isoformat(), "remind_on": (due - timedelta(days=7)).isoformat()}


def plan(data: RequestPlan) -> dict:
    """Build an unsigned, identifying-field-free draft. Never infer legal eligibility."""
    if data.action not in ACTIONS:
        raise HTTPException(422, "Unknown request type.")
    if data.action == "appeal" and "denial" not in data.checks:
        raise HTTPException(422, "Confirm that you received a refusal before appealing.")
    received = _observed(data.received_on) if data.received_on else None
    notes = [
        "Review the controller’s current official instructions before deciding whether to proceed.",
        "Give only the minimum necessary information. Handle sensitive verification separately and stop if payment is requested.",
    ]
    if data.action == "correct":
        notes.append(
            "Identify the error and requested correction directly in the controller’s secure channel."
        )
    if data.action == "appeal":
        notes.append(
            "Specify the prior request reference and grounds for review using the controller’s appeal process."
        )
    if data.basis == "TN":
        if not TN.requirements.keys() <= set(data.checks) or (received or _today()) < TN.effective:
            raise HTTPException(
                422, "Confirm Tennessee eligibility and timing or choose voluntary."
            )
        prefix = f"I am making a personal request under the {TN.title}."
        days = TN.appeal_days if data.action == "appeal" else TN.request_days
        notes.extend(
            [
                f"{TN.source}. Eligibility is based on your confirmations. Resolve any doubt before using the draft.",
                "Authentication may be required. The controller may require an existing account. It cannot require a new one for these rights.",
                f"Information is generally free up to {TN.free_responses} times annually. Excessive, repetitive, technically infeasible or manifestly unfounded requests can incur fees or refusal.",
                f"Calendar estimate from receipt, {days} days. Verify actual dates and any exceptions independently.",
            ]
        )
        if data.action != "appeal":
            notes.append(
                "One additional 45-day period may apply with timely notice and reason when reasonably necessary. A refusal with justification and appeal instructions is due within 45 days."
            )
    else:
        prefix = "Please consider this voluntary privacy request."
        days = 30
        notes.append(
            "The 30-day follow-up is a household reminder. No statutory deadline or entitlement is asserted."
        )
    calendar = _calendar(received, days) if received else {"due_on": None, "remind_on": None}
    return {
        "draft": f"{prefix}\n\n{ACTIONS[data.action][1]}\n\nPlease respond securely, explain any limits and provide review instructions if you decline.",
        "basis": data.basis,
        **calendar,
        "disclaimer": DISCLAIMER,
        "notes": notes,
        "escalation": ESCALATION if data.basis == "TN" else [],
    }


def _owner(data: RequestPlan, db: Session, user: User) -> Profile:
    profile = access(db, user, data.profile_id, owner_only=True)
    broker(data.broker_id)
    return guard(db, profile, data.broker_id)


def _records(db: Session, profile: Profile):
    return db.scalars(
        select(RightsRecord)
        .where(RightsRecord.profile_id == profile.id)
        .order_by(RightsRecord.updated_at.desc())
    )


def rights_state(db: Session, profile: Profile) -> dict:
    """Root API supplies only the authenticated owner's profile."""
    tracked = [record.read() for record in _records(db, profile)]
    due = [r for r in tracked if r["status"] == "open" and r["remind_on"] <= _today().isoformat()]
    return {
        "actions": [{"id": k, "label": v[0]} for k, v in ACTIONS.items()],
        "requirements": [{"id": k, "label": v} for k, v in TN.requirements.items()],
        "tracked": tracked,
        "reminders": sorted(due, key=lambda r: r["due_on"]),
        "reviewed_on": TN.review.isoformat(),
        "source": TN.source,
        "disclaimer": DISCLAIMER,
    }


@router.post("/preview")
def preview(
    data: RequestPlan,
    db: Session = Depends(get_db, scope="function"),
    user: User = Depends(current_user),
):
    _owner(data, db, user)
    return plan(data)


@router.post("/track")
def track(
    data: RequestPlan,
    db: Session = Depends(get_db, scope="function"),
    user: User = Depends(current_user),
):
    """Record an owner-reported receipt only. This has no effect on evidence or cases."""
    profile = _owner(data, db, user)
    if not data.received_on:
        raise HTTPException(422, "Track a request only after confirming receipt.")
    draft = plan(data)
    key = data.model_dump(include={"broker_id", "action", "received_on", "basis"})
    for row in _records(db, profile):
        tracked = row.read()
        if all(tracked[k] == v for k, v in key.items()):
            return tracked
    row = RightsRecord(id=uid(), profile_id=profile.id)
    entry = {
        "id": row.id,
        **key,
        "due_on": draft["due_on"],
        "remind_on": draft["remind_on"],
        "status": "open",
        "extended": False,
        "rule_review": TN.review.isoformat() if data.basis == "TN" else None,
    }
    row.save(entry)
    db.add(row)
    audit(db, user.id, profile.id, "rights.tracked", row.id)
    return entry


@router.post("/update")
def update(
    data: Update,
    db: Session = Depends(get_db, scope="function"),
    user: User = Depends(current_user),
):
    profile = access(db, user, data.profile_id, owner_only=True)
    row = db.scalar(
        select(RightsRecord)
        .where(RightsRecord.id == data.id, RightsRecord.profile_id == profile.id)
        .with_for_update()
    )
    if row is None:
        raise HTTPException(404, "Request not found.")
    entry = row.read()
    if entry["status"] != "open":
        raise HTTPException(409, "This request is already closed.")
    if data.action == "extend":
        if entry["basis"] != "TN" or entry["action"] == "appeal" or entry["extended"]:
            raise HTTPException(409, "This record cannot be extended.")
        notice = _observed(data.notice_on)
        if (
            not data.reason_given
            or not entry["received_on"] <= notice.isoformat() <= entry["due_on"]
        ):
            raise HTTPException(422, "An extension needs timely notice with a reason.")
        entry.update(_calendar(date.fromisoformat(entry["due_on"]), TN.extension_days))
        entry.update(extended=True, notice_on=notice.isoformat())
    else:
        entry["status"] = "denied" if data.action == "deny" else "closed"
    row.save(entry)
    # Expire any daily reminder for the previous due date, including extensions.
    overdue = db.scalar(
        select(Task)
        .where(
            Task.profile_id == profile.id,
            Task.kind == "deadline",
            Task.active_key.endswith("/" + row.id),
        )
        .with_for_update()
    )
    if overdue:
        overdue.completed_at = now()
        overdue.active_key = None
    audit(db, user.id, profile.id, "rights.updated", row.id)
    return entry


def purge(db: Session, profile: Profile, cutoff: int) -> None:
    for row in _records(db, profile):
        if row.updated_at < cutoff and row.read()["status"] != "open":
            db.delete(row)
