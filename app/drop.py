"""Owner-recorded California DROP dates. Never contact the state or a broker."""

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException
from pydantic import Field
from sqlalchemy import delete
from sqlalchemy.orm import Session

from app import jurisdictions, routes
from app import operations as ops
from app.auth import User, current_user
from app.config import settings
from app.crypto import seal, unseal
from app.db import audit, get_db, now, uid
from app.identity import Input, Profile, access, identifiers, require_adult
from app.models import DropFiling, Task

router = APIRouter(prefix="/api/drop")
CHECKS = {"drop_check_45": 45, "drop_verify_90": 90}
ZONE = ZoneInfo("America/Los_Angeles")


class Current(Input):
    profile_id: str = Field(max_length=36)
    revision: str = Field(max_length=36)


class Record(Input):
    profile_id: str = Field(max_length=36)
    revision: str | None = Field(default=None, max_length=36)
    filed_on: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    reference: str = Field(default="", max_length=64, pattern=r"^[A-Za-z0-9._-]*$", repr=False)
    confirmed_ca_filing: bool


class Complaint(Current):
    broker_id: str = Field(max_length=128)
    still_visible: bool


def _today():
    return datetime.fromtimestamp(now(), ZONE).date()


def _read(row):
    return unseal(row.encrypted, f"drop:{row.profile_id}:{row.revision}")


def summary(db, pid, *, private=False):
    row = db.get(DropFiling, pid)
    if row is None:
        return None
    data = _read(row)
    filed = date.fromisoformat(data["filed_on"])
    return {
        "revision": row.revision,
        "filed_on": data["filed_on"],
        "check_45": (filed + timedelta(days=45)).isoformat(),
        "verify_90": (filed + timedelta(days=90)).isoformat(),
        "can_review": _today() > filed + timedelta(days=90),
        **({"reference": data["reference"]} if private else {}),
    }


def revision(db, pid):
    row = db.get(DropFiling, pid, populate_existing=True)
    if row is None:
        raise HTTPException(
            409, "Record your California DROP filing before skipping registered contacts."
        )
    _read(row)  # authenticate the filing as well as the revision bound into the approval
    return row.revision


def _owner(db, user, body, *, removing=False):
    owner = access(db, user, body.profile_id, owner_only=True)
    ops.lock_work(db)
    if not removing:
        owner = ops.guard(db, owner)
        require_adult(identifiers(owner))
        if settings.demo:
            raise HTTPException(409, "Real filing records are unavailable in the demo.")
    row = db.get(DropFiling, owner.id, populate_existing=True)
    if (row.revision if row else None) != body.revision:
        raise HTTPException(409, "The DROP filing changed. Refresh before continuing.")
    return row


def _clear_tasks(db, pid):
    db.execute(delete(Task).where(Task.profile_id == pid, Task.kind.in_(CHECKS)))


@router.get("")
def read(
    profile_id: str,
    user: User = Depends(current_user),
    db: Session = Depends(get_db, scope="function"),
):
    owner = access(db, user, profile_id, owner_only=True)
    result = summary(db, owner.id, private=True)
    if result:
        result["brokers"] = sorted(_registered()) if result["can_review"] else []
        audit(db, user.id, owner.id, "drop.viewed")
    return result


@router.post("")
def record(
    body: Record,
    user: User = Depends(current_user),
    db: Session = Depends(get_db, scope="function"),
):
    row = _owner(db, user, body)
    if not body.confirmed_ca_filing:
        raise HTTPException(422, "Confirm your California residency and filing.")
    try:
        filed = date.fromisoformat(body.filed_on)
    except ValueError:
        raise HTTPException(422, "Check the filing date.") from None
    if not date(2026, 1, 1) <= filed <= _today():
        raise HTTPException(422, "Enter a California filing date from January 2026 through today.")
    pid = body.profile_id
    details = {"filed_on": body.filed_on, "reference": body.reference}
    if row and _read(row) == details:
        return summary(db, pid)
    if not row:
        row = DropFiling(profile_id=pid)
        db.add(row)
    row.revision = uid()
    row.encrypted = seal(details, f"drop:{pid}:{row.revision}")
    _clear_tasks(db, pid)
    for kind, days in CHECKS.items():
        due = datetime.combine(filed + timedelta(days=days), time(9), tzinfo=ZONE)
        ops.task(db, pid, kind, due=int(due.timestamp()), reference=row.revision)
    audit(db, user.id, pid, "drop.recorded")
    return summary(db, pid)


@router.post("/remove")
def remove(
    body: Current,
    user: User = Depends(current_user),
    db: Session = Depends(get_db, scope="function"),
):
    row = _owner(db, user, body, removing=True)
    _clear_tasks(db, body.profile_id)
    db.delete(row)
    audit(db, user.id, body.profile_id, "drop.removed")
    return {"ok": True}


def _registered():
    return {
        bid for r in routes.book().values() if r.group == "filed" and r.filings for bid in r.brokers
    }


@router.post("/complaint")
def complaint(
    body: Complaint,
    user: User = Depends(current_user),
    db: Session = Depends(get_db, scope="function"),
):
    row = _owner(db, user, body)
    if not body.still_visible:
        raise HTTPException(422, "Check that your information is still shown before drafting.")
    filed = _read(row)["filed_on"]
    if _today() <= date.fromisoformat(filed) + timedelta(days=90):
        raise HTTPException(409, "Review the status after the 90-day check.")
    if body.broker_id not in _registered():
        raise HTTPException(404, "Registered contact unavailable")
    broker = ops.broker(body.broker_id)
    ops.guard(db, db.get(Profile, body.profile_id), body.broker_id)
    audit(db, user.id, row.profile_id, "drop.draft")
    return jurisdictions.drop_complaint_draft(broker["name"], filed)
