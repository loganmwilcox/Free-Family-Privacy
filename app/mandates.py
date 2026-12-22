"""Narrow, revocable permission to coordinate another adult's local checklist."""

import hashlib
import secrets
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import Field
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app import autopilot, routes, sending
from app import operations as ops
from app.auth import Credentials, User, current_user, reauthenticate
from app.config import settings
from app.db import audit, get_db, now
from app.identity import Input, Profile, access, identifiers, require_adult
from app.models import HouseholdMandate, MailMandate

router = APIRouter(prefix="/api/mandates")
SCOPE = "guided_checks"
TERM = 365 * ops.DAY


class Grant(autopilot.Subject):
    username: str = Field(min_length=3, max_length=48)
    scope: Literal["guided_checks"]
    verification: Credentials


class Revoke(autopilot.Subject):
    mandate_id: str = Field(max_length=36)


class Stop(Input):
    code: str = Field(pattern=r"^[a-zA-Z0-9_-]{43}$", repr=False)


class Check(autopilot.Done):
    mandate_id: str = Field(max_length=36)


def _active():
    return (HouseholdMandate.scope == SCOPE, HouseholdMandate.granted_at > now() - TERM)


def permissions(db: Session, profile: Profile) -> dict:
    """Show grants to their owner even during a stop. Keep case sharing separate."""
    if settings.demo:
        return {"given": [], "received": []}
    given = (
        select(HouseholdMandate, User.username)
        .select_from(HouseholdMandate)
        .join(Profile, Profile.id == HouseholdMandate.manager_profile_id)
        .join(User, User.id == Profile.owner_id)
        .where(HouseholdMandate.profile_id == profile.id, *_active())
    )
    received = (
        select(HouseholdMandate, User.username)
        .select_from(HouseholdMandate)
        .join(Profile, Profile.id == HouseholdMandate.profile_id)
        .join(User, User.id == Profile.owner_id)
        .where(
            HouseholdMandate.manager_profile_id == profile.id,
            *_active(),
            User.totp.is_not(None),
            Profile.authorized,
            ~Profile.suspended,
            ~Profile.synthetic,
        )
    )

    def describe(rows):
        return [
            {
                "id": m.id,
                "username": username,
                "profile_id": m.profile_id,
                "expires_at": m.granted_at + TERM,
            }
            for m, username in rows
        ]

    return {
        **sending.permissions(db, profile),
        "given": describe(db.execute(given)),
        "received": [] if ops.installation(db).stopped else describe(db.execute(received)),
    }


@router.post("")
def grant(
    body: Grant, user: User = Depends(current_user), db: Session = Depends(get_db, scope="function")
):
    owner = access(db, user, body.profile_id, owner_only=True)
    if settings.demo or not user.mfa_enabled:
        raise HTTPException(403, "Enrolled household accounts required")
    reauthenticate(db, user, body.verification)
    ops.lock_work(db)
    owner = ops.guard(db, owner)
    require_adult(identifiers(owner))
    manager = db.scalar(
        select(Profile)
        .join(User, Profile.owner_id == User.id)
        .where(
            User.username == body.username.strip().lower(),
            User.id != user.id,
            User.totp.is_not(None),
            ~Profile.synthetic,
        )
    )
    if not manager:
        raise HTTPException(404, "Enrolled household account unavailable")
    db.execute(delete(HouseholdMandate).where(HouseholdMandate.granted_at <= now() - TERM))
    code = secrets.token_urlsafe(32)
    mandate = HouseholdMandate(
        profile_id=owner.id,
        manager_profile_id=manager.id,
        scope=body.scope,
        revocation_digest=hashlib.sha256(code.encode()).hexdigest(),
        granted_at=now(),
    )
    db.add(mandate)
    db.flush()
    audit(db, user.id, owner.id, "checklist.granted", manager.id)
    return {"id": mandate.id, "code": code}


def _remove(db, actor, *where):
    ops.lock_work(db)
    row = db.scalar(select(HouseholdMandate).where(*where))
    if row:
        audit(db, actor, row.profile_id, "checklist.revoked", row.manager_profile_id)
        db.delete(row)
    return {"ok": True}


@router.post("/revoke")
def revoke(
    body: Revoke,
    user: User = Depends(current_user),
    db: Session = Depends(get_db, scope="function"),
):
    owner = access(db, user, body.profile_id, owner_only=True)
    ops.lock_work(db)
    sending.revoke(
        db,
        db.scalar(select(MailMandate).filter_by(id=body.mandate_id, profile_id=owner.id)),
        user.id,
    )
    return _remove(
        db, user.id, HouseholdMandate.profile_id == owner.id, HouseholdMandate.id == body.mandate_id
    )


@router.post("/revoke-by-code")
def revoke_by_code(body: Stop, db: Session = Depends(get_db, scope="function")):
    # No login, profile ID, account lookup or indication of which grant existed.
    ops.lock_work(db)
    digest = hashlib.sha256(body.code.encode()).hexdigest()
    sending.revoke(db, db.scalar(select(MailMandate).filter_by(revocation_digest=digest)), None)
    return _remove(
        db,
        None,
        HouseholdMandate.revocation_digest == digest,
    )


def _subject(db, user, pid, mandate_id=None):
    if not settings.demo and user.mfa_enabled:
        manager = select(Profile.id).where(Profile.owner_id == user.id, ~Profile.synthetic)
        stmt = (
            select(Profile)
            .join(HouseholdMandate, HouseholdMandate.profile_id == Profile.id)
            .join(User, User.id == Profile.owner_id)
            .where(
                Profile.id == pid,
                ~Profile.synthetic,
                User.totp.is_not(None),
                HouseholdMandate.manager_profile_id.in_(manager),
                *_active(),
            )
        )
        if mandate_id is not None:
            stmt = stmt.where(HouseholdMandate.id == mandate_id)
        profile = db.scalar(stmt)
        if profile:
            profile = ops.guard(db, profile, lock=False)
            require_adult(identifiers(profile))
            return profile
    raise HTTPException(404, "Checklist unavailable")


@router.get("/guided")
def checklist(
    profile_id: str,
    user: User = Depends(current_user),
    db: Session = Depends(get_db, scope="function"),
):
    profile = _subject(db, user, profile_id)
    return autopilot.guided_sites(db, profile.id)


@router.post("/guided")
def mark(
    body: Check, user: User = Depends(current_user), db: Session = Depends(get_db, scope="function")
):
    ops.lock_work(db)
    profile = _subject(db, user, body.profile_id, body.mandate_id)
    if not any(site["id"] == body.broker_id for site in routes.guided()):
        raise HTTPException(404, "Unknown site")
    profile = ops.guard(db, profile, body.broker_id)
    require_adult(identifiers(profile))
    autopilot.record_check(db, user, profile, body)
    return {"ok": True}
