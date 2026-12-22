"""Optional, zero-PII alerts (everyday email, ntfy, Pushover, Discord, Slack, webhook).

Notifications send ONLY aggregate counts and generic reminders (never names, addresses,
broker names, or email content). Delivery runs exclusively in the isolated courier container.
"""

import hashlib
import http.client
import json
import re
import socket
import ssl
from datetime import UTC, datetime
from typing import Annotated, Literal
from urllib.parse import urlencode, urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import BigInteger, ForeignKey, Text, func, or_, select, update
from sqlalchemy.orm import Mapped, Session, mapped_column

from app import mail
from app import operations as ops
from app.auth import User, current_user
from app.config import settings
from app.crypto import seal, unseal
from app.db import Base, audit, get_db, now, uid
from app.identity import Profile, access, identifiers

router = APIRouter(prefix="/api/notifications")

Provider = Literal["email", "ntfy", "pushover", "discord", "slack", "webhook"]
ClockTime = Annotated[str, Field(pattern=r"^(?:[01][0-9]|2[0-3]):[0-5][0-9]$")]
DIGEST_INTERVAL = {"daily": ops.DAY, "weekly": 7 * ops.DAY}


class NotificationConfig(Base):
    __tablename__ = "notification_configs"

    profile_id: Mapped[str] = mapped_column(
        ForeignKey("profiles.id", ondelete="CASCADE"), primary_key=True
    )
    enabled: Mapped[bool] = mapped_column(default=False)
    provider: Mapped[str] = mapped_column(default="ntfy")
    revision: Mapped[str] = mapped_column(default=uid)
    status: Mapped[str] = mapped_column(default="idle")  # idle | pending | ok | failed
    error: Mapped[str | None]
    last_sent_at: Mapped[int | None] = mapped_column(BigInteger)
    # Replies not alerted yet. A throttled or failed alert is retried, never dropped.
    owed: Mapped[int] = mapped_column(default=0)
    urgent: Mapped[bool] = mapped_column(default=False)
    encrypted: Mapped[str] = mapped_column(Text)


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)


class Subject(Strict):
    profile_id: str = Field(max_length=36)


class SaveNotification(Subject):
    enabled: bool = True
    provider: Provider
    email_id: str | None = Field(default=None, max_length=36)
    topic: str | None = Field(default=None, max_length=128)
    url: str | None = Field(default=None, max_length=512, repr=False)
    token: str | None = Field(default=None, max_length=256, repr=False)
    user_key: str | None = Field(default=None, max_length=128, repr=False)
    on_attention: bool = True
    on_error: bool = True
    digest: Literal["off", "daily", "weekly"] = "off"
    urgent_alerts: bool = False
    quiet_start: ClockTime | None = None
    quiet_end: ClockTime | None = None
    quiet_zone: str = Field(
        default="UTC", max_length=64, pattern=r"^(?:UTC|[A-Za-z0-9_+-]+(?:/[A-Za-z0-9_+-]+){1,2})$"
    )

    @model_validator(mode="after")
    def validate_window(self):
        if bool(self.quiet_start) != bool(self.quiet_end) or (
            self.quiet_start and self.quiet_start == self.quiet_end
        ):
            raise ValueError("Provide two different times for quiet hours")
        try:
            if self.quiet_zone != "UTC":
                ZoneInfo(self.quiet_zone)
        except ZoneInfoNotFoundError:
            raise ValueError("Choose a supported time zone") from None
        return self


def quiet(config: dict, at: int) -> bool:
    """Local wall clock, including both occurrences of a repeated hour."""
    start, end = config.get("quiet_start"), config.get("quiet_end")
    if not start or not end:
        return False
    zone = config["quiet_zone"]
    local = datetime.fromtimestamp(at, UTC if zone == "UTC" else ZoneInfo(zone)).strftime("%H:%M")
    return start <= local < end if start < end else local >= start or local < end


def due_count(db: Session, profile_id: str, at: int) -> int:
    """Only counts cross the courier boundary. Never open a browser packet or task label."""
    from app.autopilot import counts
    from app.models import BrowserWork, Task

    pending = db.scalar(
        select(func.count())
        .select_from(Task)
        .outerjoin(BrowserWork, BrowserWork.task_id == Task.id)
        .where(
            Task.profile_id == profile_id,
            Task.completed_at.is_(None),
            or_(Task.due_at.is_(None), Task.due_at <= at),
            Task.kind != "autopilot_reply",  # Also represented by the outreach review count.
            or_(
                BrowserWork.task_id.is_(None),
                BrowserWork.state.in_(("attention", "uncertain", "waiting")),
            ),
        )
    )
    return pending + counts(db, profile_id)["review"]


def saved_email(profile: Profile, email_id: str | None) -> str | None:
    """An address the adult already keeps in their vault. Never free text."""
    return next(
        (f["value"] for f in identifiers(profile) if f["kind"] == "email" and f["id"] == email_id),
        None,
    )


def approved_email(profile: Profile, config: dict) -> str | None:
    address = saved_email(profile, config.get("email_id"))
    if address and hashlib.sha256(address.encode()).hexdigest() == config.get("address_digest"):
        return address
    return None


def _validate_https(url: str) -> str:
    raw = url.strip()
    try:
        parts = urlsplit(raw)
        port = parts.port
    except ValueError:
        raise HTTPException(422, "Enter a valid public HTTPS URL.") from None
    host = (parts.hostname or "").lower()
    if (
        parts.scheme != "https"
        or port not in (None, 443)
        or parts.username
        or parts.password
        or not host
        or not re.fullmatch(r"(?:[a-z0-9][a-z0-9-]{0,62}\.)+[a-z]{2,63}", host)
        or host.endswith((".localhost", ".local", ".internal", ".home.arpa", ".lan"))
    ):
        raise HTTPException(422, "Enter a valid public HTTPS URL.")
    return raw


def _post_public(
    url: str, body: bytes, headers: dict, timeout: int = 12, *, authorize=None
) -> None:
    parts = urlsplit(url)
    host = parts.hostname or ""
    port = parts.port or 443
    if parts.scheme != "https" or port != 443:
        raise ValueError("Notifications require HTTPS on port 443")
    candidates = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    if not candidates or not all(mail._public_address(c[4][0]) for c in candidates):
        raise OSError("Refused non-public notification host")
    raw = socket.create_connection((candidates[0][4][0], 443), timeout=timeout)
    context = ssl.create_default_context()
    try:
        sock = context.wrap_socket(raw, server_hostname=host)
    except Exception:
        raw.close()
        raise
    conn = http.client.HTTPSConnection(host, 443, timeout=timeout, context=context)
    conn.sock = sock
    try:
        path = parts.path or "/"
        if parts.query:
            path += "?" + parts.query
        if authorize:
            authorize()
        conn.request("POST", path, body=body, headers=headers)
        resp = conn.getresponse()
        resp.read(4096)
        if resp.status < 200 or resp.status >= 300:
            raise OSError(f"Notification HTTP {resp.status}")
    finally:
        conn.close()


def read_config(row: NotificationConfig) -> dict:
    return unseal(row.encrypted, f"notify:{row.profile_id}:{row.revision}")


def checkpoint(row: NotificationConfig, **changes):
    # Reload sealed settings. Never persist the courier's transient address or mailbox secrets.
    row.encrypted = seal(read_config(row) | changes, f"notify:{row.profile_id}:{row.revision}")


def send_alert(
    config: dict,
    title: str,
    message: str,
    *,
    urgent: bool = False,
    poster=_post_public,
) -> None:
    """Deliver a zero-PII notification to the configured provider."""
    provider = config["provider"]
    if provider == "ntfy":
        base = (config.get("url") or "https://ntfy.sh").rstrip("/")
        topic = config["topic"]
        headers = {
            "Title": title[:120],
            "Priority": "high" if urgent else "default",
            "Content-Type": "text/plain; charset=utf-8",
        }
        if config.get("token"):
            headers["Authorization"] = f"Bearer {config['token']}"
        poster(f"{base}/{topic}", message.encode("utf-8"), headers)
        return
    if provider == "pushover":
        form = urlencode(
            {
                "token": config["token"],
                "user": config["user_key"],
                "title": title[:120],
                "message": message[:512],
                "priority": "1" if urgent else "0",
            }
        ).encode("utf-8")
        poster(
            "https://api.pushover.net/1/messages.json",
            form,
            {"Content-Type": "application/x-www-form-urlencoded"},
        )
        return
    if provider == "discord":
        payload = json.dumps({"content": f"**{title}**\n{message}"}).encode("utf-8")
        poster(config["url"], payload, {"Content-Type": "application/json"})
        return
    if provider == "slack":
        payload = json.dumps({"text": f"*{title}*\n{message}"}).encode("utf-8")
        poster(config["url"], payload, {"Content-Type": "application/json"})
        return
    if provider == "webhook":
        payload = json.dumps(
            {
                "event": "family_privacy.alert",
                "urgent": urgent,
                "title": title,
                "message": message,
                "at": now(),
            }
        ).encode("utf-8")
        headers = {"Content-Type": "application/json"}
        if config.get("token"):
            headers["Authorization"] = f"Bearer {config['token']}"
        poster(config["url"], payload, headers)
        return
    raise ValueError("Unknown notification provider")


def notification_state(db: Session, profile: Profile) -> dict:
    row = db.get(NotificationConfig, profile.id)
    cfg = read_config(row) if row else {}
    timing = {
        "digest": cfg.get("digest", "off"),
        "urgent_alerts": cfg.get("urgent_alerts", False),
        "quiet_start": cfg.get("quiet_start"),
        "quiet_end": cfg.get("quiet_end"),
        "quiet_zone": cfg.get("quiet_zone", "UTC"),
        "next_digest_at": cfg.get("next_digest_at") if row and row.enabled else None,
    }
    if not row:
        return {
            **timing,
            "enabled": False,
            "provider": "ntfy",
            "status": "idle",
            "error": None,
            "on_attention": True,
            "on_error": True,
            "topic": "",
            "email_id": "",
            "has_secret": False,
        }
    changed = row.enabled and row.provider == "email" and not approved_email(profile, cfg)
    return {
        **timing,
        "enabled": row.enabled,
        "provider": row.provider,
        "status": "failed" if changed else row.status,
        "error": "address_changed" if changed else row.error,
        "on_attention": cfg.get("on_attention", True),
        "on_error": cfg.get("on_error", True),
        "topic": cfg.get("topic", "") if row.provider == "ntfy" else "",
        "email_id": cfg.get("email_id", ""),
        "has_secret": bool(cfg.get("token") or cfg.get("url") or cfg.get("user_key")),
    }


def _owner(db: Session, user: User, pid: str) -> Profile:
    return access(db, user, pid, owner_only=True)


@router.get("")
def get_config(
    profile_id: str,
    user: User = Depends(current_user),
    db: Session = Depends(get_db, scope="function"),
):
    return notification_state(db, _owner(db, user, profile_id))


@router.post("")
def save_config(
    body: SaveNotification,
    user: User = Depends(current_user),
    db: Session = Depends(get_db, scope="function"),
):
    if settings.demo:
        raise HTTPException(409, "Notifications cannot be connected in the demo.")
    profile = ops.guard(db, _owner(db, user, body.profile_id))
    payload: dict = {
        "provider": body.provider,
        "on_attention": body.on_attention,
        "on_error": body.on_error,
        "digest": body.digest,
        "urgent_alerts": body.urgent_alerts,
        "quiet_start": body.quiet_start,
        "quiet_end": body.quiet_end,
        "quiet_zone": body.quiet_zone if body.quiet_start else "UTC",
    }
    if body.digest in DIGEST_INTERVAL:
        payload["next_digest_at"] = now() + DIGEST_INTERVAL[body.digest]
    if body.provider == "email":
        address = saved_email(profile, body.email_id)
        if not address:
            raise HTTPException(422, "Choose an email address saved in your details.")
        payload["email_id"] = body.email_id
        payload["address_digest"] = hashlib.sha256(address.encode()).hexdigest()
    elif body.provider == "ntfy":
        topic = (body.topic or "").strip()
        if not re.fullmatch(r"[A-Za-z0-9_-]{8,128}", topic):
            raise HTTPException(
                422,
                "Choose a hard-to-guess ntfy topic (8–128 letters, numbers, dashes, or underscores).",
            )
        payload["topic"] = topic
        payload["url"] = _validate_https(body.url) if body.url else "https://ntfy.sh"
        if body.token:
            payload["token"] = body.token.strip()
    elif body.provider == "pushover":
        if not (body.token and body.token.strip()) or not (body.user_key and body.user_key.strip()):
            raise HTTPException(422, "Enter both your Pushover application token and user key.")
        payload["token"] = body.token.strip()
        payload["user_key"] = body.user_key.strip()
    else:
        if not body.url:
            raise HTTPException(422, "Enter your HTTPS webhook URL.")
        url = _validate_https(body.url)
        host = (urlsplit(url).hostname or "").lower()
        if body.provider == "discord" and not (
            host == "discord.com" or host.endswith(".discord.com") or host == "discordapp.com"
        ):
            raise HTTPException(422, "Enter a Discord webhook URL on discord.com.")
        if body.provider == "slack" and host != "hooks.slack.com":
            raise HTTPException(422, "Enter a Slack incoming webhook URL on hooks.slack.com.")
        payload["url"] = url
        if body.token:
            payload["token"] = body.token.strip()
    existing = db.get(NotificationConfig, profile.id)
    if existing:
        db.delete(existing)
        db.flush()
    revision = uid()
    row = NotificationConfig(
        profile_id=profile.id,
        enabled=body.enabled,
        provider=body.provider,
        revision=revision,
        status="pending" if body.enabled else "idle",
        error=None,
        encrypted=seal(payload, f"notify:{profile.id}:{revision}"),
    )
    db.add(row)
    db.flush()
    audit(db, user.id, profile.id, "notifications.configured")
    return notification_state(db, profile)


@router.post("/remove")
def remove_config(
    body: Subject,
    user: User = Depends(current_user),
    db: Session = Depends(get_db, scope="function"),
):
    profile = _owner(db, user, body.profile_id)
    if row := db.get(NotificationConfig, profile.id):
        db.delete(row)
        db.flush()
    audit(db, user.id, profile.id, "notifications.removed")
    return notification_state(db, profile)


def after_restore(db: Session):
    """Disable external notifications until confirmed after a backup restore."""
    db.execute(
        update(NotificationConfig).values(
            enabled=False, status="idle", error="restored", owed=0, urgent=False
        )
    )
