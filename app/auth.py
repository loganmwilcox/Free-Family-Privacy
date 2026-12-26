"""Local accounts, server-side sessions and time-based second factors."""

import hashlib
import re
import secrets
from functools import cache
from threading import BoundedSemaphore
from typing import NoReturn

import pyotp
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import ForeignKey, String, Text, delete, or_, select, update
from sqlalchemy.orm import Mapped, Session, mapped_column

from app.config import settings
from app.crypto import seal, unseal
from app.db import Base, audit, get_db, now, uid

router = APIRouter(prefix="/api")
MAX_AGE = 12 * 3600
IDLE = 30 * 60
MAX_FAILURES = 5
LOCKOUT = 5 * 60
PRE_MFA_ROUTES = frozenset(
    {
        ("GET", "/api/session"),
        ("POST", "/api/logout"),
        ("POST", "/api/stop"),
        ("POST", "/api/mfa/start"),
        ("POST", "/api/mfa/enable"),
        ("POST", "/api/password"),
    }
)
HANDLE = r"[a-z0-9][a-z0-9_.-]{2,47}"
_hasher = PasswordHasher(memory_cost=65536, time_cost=3, parallelism=2)
_hash_slots = BoundedSemaphore(4)


class User(Base):
    __tablename__ = "users"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    username: Mapped[str] = mapped_column(String(48), unique=True)
    admin: Mapped[bool] = mapped_column(default=False)
    password_hash: Mapped[str] = mapped_column(Text)
    totp: Mapped[str | None] = mapped_column(Text)
    last_step: Mapped[int] = mapped_column(default=-1)
    failures: Mapped[int] = mapped_column(default=0)
    blocked_until: Mapped[int] = mapped_column(default=0)

    @property
    def mfa_enabled(self) -> bool:
        return self.totp is not None


class WebSession(Base):
    __tablename__ = "web_sessions"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    csrf: Mapped[str] = mapped_column(String(64))
    expires: Mapped[int]
    touched: Mapped[int]
    pending: Mapped[str | None] = mapped_column(Text)
    pending_until: Mapped[int] = mapped_column(default=0)


class Credentials(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)
    password: str = Field(min_length=1, max_length=256, repr=False)
    otp: str | None = Field(default=None, max_length=10, repr=False)


class Login(Credentials):
    username: str = Field(min_length=1, max_length=48)


class PasswordChange(Credentials):
    new_password: str = Field(min_length=12, max_length=256, repr=False)


class Code(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)
    otp: str = Field(max_length=10, repr=False)


def _hash(password: str) -> str:
    if not 12 <= len(password) <= 256 or not password.strip():
        raise ValueError("Use a passphrase between 12 and 256 characters")
    with _hash_slots:
        return _hasher.hash(password)


@cache
def _dummy_hash() -> str:
    return _hash(secrets.token_urlsafe(32))


def create_user(db: Session, username: str, password: str, admin: bool = False) -> User:
    """Provision an independent account for the operator or a redeemed invitation."""
    from app.identity import new_profile

    username = username.strip().lower()
    if not re.fullmatch(HANDLE, username):
        raise ValueError(
            "Use a local handle of 3 to 48 letters, digits, dots, underscores or dashes"
        )
    if db.scalar(select(User.id).where(User.username == username)):
        raise ValueError("Handle already in use")
    user = User(username=username, password_hash=_hash(password), admin=admin)
    db.add(user)
    db.flush()
    profile = new_profile(db, user, authorized=settings.demo)
    audit(db, user.id, profile.id, "account.created")
    return user


def _cookie() -> str:
    return "__Host-family_privacy" if settings.secure_cookie else "family_privacy"


def _session_id(request: Request) -> str:
    token = request.cookies.get(_cookie(), "")
    return hashlib.sha256(token.encode()).hexdigest()


def current_user(request: Request, db: Session = Depends(get_db, scope="function")) -> User:
    from app.identity import Profile

    timestamp = now()
    stmt = (
        select(User, WebSession, Profile.id)
        .join(WebSession, WebSession.user_id == User.id)
        .join(Profile, Profile.owner_id == User.id)
        .where(
            WebSession.id == _session_id(request),
            WebSession.expires > timestamp,
            WebSession.touched > timestamp - IDLE,
            Profile.synthetic == settings.demo,
        )
    )
    mutate = request.method not in {"GET", "HEAD", "OPTIONS"}
    if mutate:
        stmt = stmt.with_for_update(of=[User, WebSession])
    found = db.execute(stmt).one_or_none()
    if not found:
        raise HTTPException(401, "Sign in required")
    user, session, own_profile_id = found
    proof = request.headers.getlist("X-CSRF-Token")
    if mutate and (
        len(proof) != 1 or not secrets.compare_digest(proof[0].encode(), session.csrf.encode())
    ):
        raise HTTPException(403, "Invalid request token")
    if (
        not settings.demo
        and not user.mfa_enabled
        and (request.method, request.url.path) not in PRE_MFA_ROUTES
    ):
        raise HTTPException(403, "Enroll an authenticator before accessing household data")
    # Background checks for session or delegation expiry must not keep a browser unlocked.
    polling = (
        (
            request.method == "GET"
            and request.url.path
            in ("/api/dependents", "/api/browser", "/api/visits", "/api/qualification")
        )
        or request.url.path in ("/api/session", "/api/autopilot", "/api/household")
        or (
            request.url.path == "/api/state"
            and request.query_params.get("profile_id", own_profile_id) != own_profile_id
        )
    )
    if not polling and timestamp - session.touched >= 60:
        db.execute(update(WebSession).where(WebSession.id == session.id).values(touched=timestamp))
    request.state.session = session
    return user


def session_state(request: Request, user: User) -> dict:
    return {
        "id": user.id,
        "username": user.username,
        "admin": user.admin,
        "mfa_enabled": user.mfa_enabled,
        "mfa_required": not settings.demo and not user.mfa_enabled,
        "csrf": request.state.session.csrf,
    }


def _issue(
    request: Request, response: Response, db: Session, user: User, *, revoke_all: bool = False
) -> dict:
    timestamp = now()
    obsolete = [
        WebSession.expires <= timestamp,
        WebSession.touched <= timestamp - IDLE,
        WebSession.id == _session_id(request),
    ]
    if revoke_all:
        obsolete.append(WebSession.user_id == user.id)
    db.execute(delete(WebSession).where(or_(*obsolete)))
    if not revoke_all:
        stale = (
            select(WebSession.id)
            .where(WebSession.user_id == user.id)
            .order_by(WebSession.touched.desc(), WebSession.id)
            .offset(7)
        )
        db.execute(delete(WebSession).where(WebSession.id.in_(stale)))
    token = secrets.token_urlsafe(32)
    session = WebSession(
        id=hashlib.sha256(token.encode()).hexdigest(),
        user_id=user.id,
        csrf=secrets.token_urlsafe(32),
        touched=timestamp,
        expires=timestamp + MAX_AGE,
    )
    db.add(session)
    db.flush()
    request.state.session = session
    response.set_cookie(
        _cookie(),
        token,
        max_age=MAX_AGE,
        secure=settings.secure_cookie,
        httponly=True,
        samesite="strict",
        path="/",
    )
    return session_state(request, user)


def _check_lock(user: User) -> None:
    if user.blocked_until > now():
        raise HTTPException(429, "Too many attempts. Try again in five minutes.")


def _reject(db: Session, user: User | None, *, step_up: bool = False) -> NoReturn:
    # This is deliberately the first write on authentication failure paths.
    # Persist the lockout and redacted audit despite request rollback.
    if user:
        user.failures += 1
        if user.failures >= MAX_FAILURES:
            user.blocked_until = now() + LOCKOUT
            user.failures = 0
        audit(db, user.id, None, "authentication.failed")
        db.commit()
    raise HTTPException(
        403 if step_up else 401, "Check your credentials and use a fresh code if MFA is enabled"
    )


def matching_step(secret: str, code: str | None) -> int | None:
    if not code or not re.fullmatch(r"[0-9]{6}", code):
        return None
    totp = pyotp.TOTP(secret)
    step = now() // totp.interval
    for candidate in (step, step - 1, step + 1):
        if secrets.compare_digest(totp.generate_otp(candidate), code):
            return candidate
    return None


def _use_code(db: Session, user: User, secret: str, code: str | None, *, step_up: bool) -> None:
    _check_lock(user)
    if (candidate := matching_step(secret, code)) is not None:
        # Atomic compare-and-set also protects concurrent redemption on SQLite.
        result = db.execute(
            update(User)
            .where(User.id == user.id, User.last_step < candidate)
            .values(last_step=candidate)
        )
        if result.rowcount == 1:
            return
    _reject(db, user, step_up=step_up)


def reauthenticate(db: Session, user: User | None, credentials: Credentials) -> None:
    step_up = not isinstance(credentials, Login)
    if user:
        _check_lock(user)
    encoded = user.password_hash if user else _dummy_hash()
    with _hash_slots:
        try:
            ok = _hasher.verify(encoded, credentials.password)
        except (InvalidHashError, VerificationError):
            ok = False
    if not user or not ok:
        _reject(db, user, step_up=step_up)
    if user.mfa_enabled:
        secret = unseal(user.totp, f"totp:{user.id}")
        _use_code(db, user, secret, credentials.otp, step_up=step_up)
    user.failures = 0
    user.blocked_until = 0


@router.post("/login")
def login(
    body: Login,
    request: Request,
    response: Response,
    db: Session = Depends(get_db, scope="function"),
) -> dict:
    from app.identity import Profile

    if not body.username.isprintable():
        _reject(db, None)
    user = db.scalar(
        select(User)
        .join(Profile, Profile.owner_id == User.id)
        .where(User.username == body.username.strip().lower(), Profile.synthetic == settings.demo)
        .with_for_update(of=User)
    )
    reauthenticate(db, user, body)
    if _hasher.check_needs_rehash(user.password_hash):
        user.password_hash = _hash(body.password)
    audit(db, user.id, None, "authentication.login")
    return _issue(request, response, db, user)


def demo_login(request: Request, response: Response, db: Session, user: User) -> dict:
    from app.identity import Profile

    if (
        not settings.demo
        or not user
        or user.username != "demo"
        or user.mfa_enabled
        or not db.scalar(select(Profile.synthetic).where(Profile.owner_id == user.id))
    ):
        raise HTTPException(404, "Demo unavailable")
    audit(db, user.id, None, "authentication.demo")
    return _issue(request, response, db, user)


@router.post("/logout")
def logout(
    request: Request,
    response: Response,
    user: User = Depends(current_user),
    db: Session = Depends(get_db, scope="function"),
) -> dict:
    db.delete(request.state.session)
    audit(db, user.id, None, "authentication.logout")
    response.delete_cookie(
        _cookie(), secure=settings.secure_cookie, httponly=True, samesite="strict"
    )
    return {"ok": True}


def _allow_change(user: User) -> None:
    if settings.demo and user.username == "demo":
        raise HTTPException(403, "The shared demo account cannot change credentials")


@router.post("/mfa/start")
def start_mfa(
    body: Credentials,
    request: Request,
    user: User = Depends(current_user),
    db: Session = Depends(get_db, scope="function"),
) -> dict:
    _allow_change(user)
    if user.mfa_enabled:
        raise HTTPException(409, "MFA is already enabled")
    reauthenticate(db, user, body)
    secret = pyotp.random_base32()
    session = request.state.session
    session.pending = seal(secret, f"enroll:{user.id}:{session.id}")
    session.pending_until = now() + 300
    audit(db, user.id, None, "mfa.started")
    return {
        "secret": secret,
        "uri": pyotp.TOTP(secret).provisioning_uri(
            name=user.username, issuer_name="Family Privacy"
        ),
    }


@router.post("/mfa/enable")
def enable_mfa(
    body: Code,
    request: Request,
    response: Response,
    user: User = Depends(current_user),
    db: Session = Depends(get_db, scope="function"),
) -> dict:
    _allow_change(user)
    session = request.state.session
    if user.mfa_enabled or not session.pending or session.pending_until <= now():
        raise HTTPException(409, "Restart MFA enrollment")
    secret = unseal(session.pending, f"enroll:{user.id}:{session.id}")
    _use_code(db, user, secret, body.otp, step_up=True)
    user.totp = seal(secret, f"totp:{user.id}")
    user.failures = 0
    audit(db, user.id, None, "mfa.enabled")
    return _issue(request, response, db, user, revoke_all=True)


@router.post("/mfa/disable")
def disable_mfa(
    body: Credentials,
    request: Request,
    response: Response,
    user: User = Depends(current_user),
    db: Session = Depends(get_db, scope="function"),
) -> dict:
    _allow_change(user)
    if not settings.demo:
        raise HTTPException(403, "An authenticator is required for household accounts")
    if not user.mfa_enabled:
        raise HTTPException(409, "MFA is already disabled")
    reauthenticate(db, user, body)
    user.totp = None
    user.last_step = -1
    audit(db, user.id, None, "mfa.disabled")
    return _issue(request, response, db, user, revoke_all=True)


@router.post("/password")
def change_password(
    body: PasswordChange,
    request: Request,
    response: Response,
    user: User = Depends(current_user),
    db: Session = Depends(get_db, scope="function"),
) -> dict:
    _allow_change(user)
    if not body.new_password.strip() or body.password == body.new_password:
        raise HTTPException(422, "Choose a different passphrase")
    reauthenticate(db, user, body)
    user.password_hash = _hash(body.new_password)
    audit(db, user.id, None, "password.changed")
    return _issue(request, response, db, user, revoke_all=True)


@router.post("/sessions/revoke")
def revoke_sessions(
    body: Credentials,
    request: Request,
    response: Response,
    user: User = Depends(current_user),
    db: Session = Depends(get_db, scope="function"),
) -> dict:
    _allow_change(user)
    reauthenticate(db, user, body)
    audit(db, user.id, None, "sessions.revoked")
    return _issue(request, response, db, user, revoke_all=True)
