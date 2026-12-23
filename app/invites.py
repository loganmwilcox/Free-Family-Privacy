"""Local enrollment by one-time invitation. No outbound delivery."""

import hashlib
import secrets

import pyotp
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import Field
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app import auth
from app.auth import Credentials, User, current_user
from app.config import settings
from app.crypto import seal, unseal
from app.db import audit, get_db, now
from app.identity import Input
from app.models import HouseholdInvite
from app.operations import DAY

router = APIRouter(prefix="/api/auth/invites")


def administrator(user: User = Depends(current_user)) -> User:
    if settings.demo or not user.admin or not user.mfa_enabled:
        raise HTTPException(403, "Household administrator required")
    return user


class Revoke(Input):
    id: str = Field(max_length=36)


class Start(Input):
    token: str = Field(pattern=r"^[a-zA-Z0-9_-]{43}$", repr=False)
    username: str = Field(pattern=f"^{auth.HANDLE}$")

    def digest(self):
        return hashlib.sha256(self.token.encode()).hexdigest()


class Redeem(Start):
    enrollment: str = Field(max_length=512, repr=False)
    password: str = Field(min_length=12, max_length=256, repr=False)
    otp: str = Field(pattern=r"^[0-9]{6}$", repr=False)


@router.get("")
def pending(user: User = Depends(administrator), db: Session = Depends(get_db, scope="function")):
    rows = db.scalars(
        select(HouseholdInvite)
        .where(HouseholdInvite.issuer_id == user.id, HouseholdInvite.expires_at > now())
        .order_by(HouseholdInvite.expires_at)
    )
    return [{"id": row.id, "expires_at": row.expires_at} for row in rows]


@router.post("")
def issue(
    body: Credentials,
    user: User = Depends(administrator),
    db: Session = Depends(get_db, scope="function"),
):
    auth.reauthenticate(db, user, body)
    db.execute(delete(HouseholdInvite).where(HouseholdInvite.expires_at <= now()))
    token = secrets.token_urlsafe(32)
    row = HouseholdInvite(
        issuer_id=user.id, digest=hashlib.sha256(token.encode()).hexdigest(), expires_at=now() + DAY
    )
    db.add(row)
    db.flush()
    audit(db, user.id, None, "invite.created", row.id)
    return {"id": row.id, "token": token, "expires_at": row.expires_at}


@router.post("/revoke")
def revoke(
    body: Revoke,
    user: User = Depends(administrator),
    db: Session = Depends(get_db, scope="function"),
):
    result = db.execute(
        delete(HouseholdInvite).where(
            HouseholdInvite.id == body.id, HouseholdInvite.issuer_id == user.id
        )
    )
    if not result.rowcount:
        raise HTTPException(404, "Invitation unavailable")
    audit(db, user.id, None, "invite.revoked", body.id)
    return {"ok": True}


def _available(body: Start, request: Request, db: Session):
    session = db.get(auth.WebSession, auth._session_id(request))
    if settings.demo or (
        session and session.expires > now() and session.touched > now() - auth.IDLE
    ):
        raise HTTPException(403, "Use a signed-out household browser")
    issuer = select(User.id).where(User.admin, User.totp.is_not(None))
    return (
        HouseholdInvite.digest == body.digest(),
        HouseholdInvite.expires_at > now(),
        HouseholdInvite.issuer_id.in_(issuer),
    )


@router.post("/start")
def start(body: Start, request: Request, db: Session = Depends(get_db, scope="function")):
    if not db.scalar(select(HouseholdInvite.id).where(*_available(body, request, db))):
        raise HTTPException(404, "Invitation unavailable")
    secret = pyotp.random_base32()
    enrollment = seal(
        {"secret": secret, "until": now() + 300}, f"invite:{body.digest()}:{body.username}"
    )
    return {"secret": secret, "enrollment": enrollment}


@router.post("/redeem")
def redeem(
    body: Redeem,
    request: Request,
    response: Response,
    db: Session = Depends(get_db, scope="function"),
):
    # Consume atomically. Any failure, including a concurrent handle collision,
    # rolls the deletion back together with account and session creation.
    invite = db.scalar(
        delete(HouseholdInvite).where(*_available(body, request, db)).returning(HouseholdInvite.id)
    )
    if not invite:
        raise HTTPException(404, "Invitation unavailable")
    try:
        setup = unseal(body.enrollment, f"invite:{body.digest()}:{body.username}")
    except ValueError:
        raise HTTPException(409, "Restart authenticator setup") from None
    step = auth.matching_step(setup["secret"], body.otp)
    if setup["until"] <= now() or step is None:
        raise HTTPException(409, "Check the code or restart authenticator setup")
    try:
        user = auth.create_user(db, body.username, body.password)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
    user.totp = seal(setup["secret"], f"totp:{user.id}")
    user.last_step = step
    audit(db, user.id, None, "invite.redeemed", invite)
    audit(db, user.id, None, "mfa.enabled")
    return auth._issue(request, response, db, user)
