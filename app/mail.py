"""Review-only correspondence. No HTML renderer, attachment handler or link follower."""

import hashlib
import imaplib
import ipaddress
import json
import re
import ssl
import time
from datetime import UTC, datetime
from email import policy
from email.parser import BytesParser
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Annotated

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from app import db as database
from app.config import settings
from app.crypto import seal, unseal
from app.db import audit, now, uid
from app.models import Message
from app.operations import guard, installation, task

MAX_MAIL = 512 * 1024
MAX_HEADER = 16 * 1024
MAX_BATCH = 25
POLL_SECONDS = 90
THREAD_ID = r"[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}"
ACTIVE = ("submitted", "verifying")

CATEGORIES = (
    (
        "sensitive_verification",
        r"pass(word|code)|passport|driver.s licen[cs]e|social security|government id|payment|credit card|one.time code|ignore (all|previous)",
    ),
    (
        "delivery_failure",
        r"undeliver|delivery (status notification|failed)|returned mail|mail delivery subsystem",
    ),
    ("expired", r"expired|no longer valid"),
    ("denial", r"cannot (comply|process|remove)|denied|unable to|reject"),
    (
        "additional_information",
        r"additional (information|details)|more information|provide (your|us)",
    ),
    (
        "confirmation_request",
        r"confirm (your|the|this)|verify (your|the|this)|click (here|to)|verification link",
    ),
    ("appeal", r"appeal"),
    ("claimed_deletion", r"has been (deleted|removed)|we (have )?(removed|deleted)"),
    ("claimed_suppression", r"has been suppressed|opt.out (complete|successful)"),
    ("acknowledgement", r"received|acknowledge|processing your"),
)


def classify(text):
    return next((kind for kind, pattern in CATEGORIES if re.search(pattern, text, re.I)), "review")


def draft(case):
    # The draft contains no vault fields. It is intentionally insufficient for dispatch.
    recipient = "privacy@beacon.test" if settings.demo and case.broker_id == "demo-beacon" else None
    return dict(
        subject=f"[FP-{case.id}] Voluntary privacy request",
        recipient=recipient,
        body="Please explain your free process for suppressing my listing and the minimum information required. Please confirm the outcome in writing.",
        message_id=f"<{case.id}@family-privacy.invalid>",
    )


def _address(msg, field):
    values = msg.get_all(field, [])
    if len(values) != 1 or values[0].defects or len(values[0].addresses) != 1:
        return ""
    return values[0].addresses[0].addr_spec.lower()


def _headers(raw):
    if not isinstance(raw, bytes) or not 0 < len(raw) <= MAX_MAIL:
        raise ValueError("Invalid message size")
    end = re.search(rb"\r?\n\r?\n", raw[:MAX_HEADER])
    if not end or any(len(line) > 998 for line in raw[: end.start()].splitlines()):
        raise ValueError("Unsupported headers")
    msg = BytesParser(policy=policy.default).parsebytes(raw[: end.end()], headersonly=True)
    if msg.defects or len(msg.get_all("subject", [])) > 1:
        raise ValueError("Invalid headers")
    return msg


def _thread(msg):
    """Only one recognized case reference can authorize local correlation."""
    subject = str(msg.get("subject", ""))
    refs = msg.get_all("in-reply-to", [])
    if len(subject) > 400 or len(refs) > 1:
        return None
    tags = re.findall(r"\[FP-(" + THREAD_ID + r")\]", subject)
    if subject.count("[FP-") != len(tags):
        return None
    if refs:
        ref = str(refs[0]).strip()
        match = re.fullmatch(r"<(" + THREAD_ID + r")@family-privacy\.invalid>", ref)
        if match:
            tags.append(match[1])
        elif "@family-privacy.invalid" in ref:
            return None
    return tags[0] if len(set(tags)) == 1 else None


def parse(data, case, alias=None, expected=None):
    """Headers can correlate a reply. They cannot prove sender authenticity."""
    headers = _headers(data)
    # Limit structural work before handing a potentially nested MIME tree
    # to the standard library. The parser never renders markup or opens files.
    if data.lower().count(b"\ncontent-type:") > 25:
        raise ValueError("Too many MIME parts")
    msg = BytesParser(policy=policy.default).parsebytes(data)
    if msg.defects:
        raise ValueError("Malformed MIME message")
    subject = str(headers.get("subject", ""))[:400]
    from_address = _address(headers, "from")
    to_address = _address(headers, "to")
    expected = expected or draft(case)["recipient"]
    alias = alias or ("avery@example.test" if settings.demo else None)
    valid = bool(
        expected
        and alias
        and expected.lower() == from_address
        and alias.lower() == to_address
        and ("Reply-To" not in headers or _address(headers, "reply-to") == from_address)
        and ("Sender" not in headers or _address(headers, "sender") == from_address)
        and _thread(headers) == case.id
        and case.progress in ACTIVE
    )
    text = subject
    attachment = False
    stack = [msg]
    parts = 0
    while stack:
        part = stack.pop()
        parts += 1
        if parts > 25:
            raise ValueError
        if (
            part.get_content_disposition() == "attachment"
            or part.get_filename()
            or part.get_content_maintype() not in {"text", "multipart"}
        ):
            attachment = True
            continue
        if part.is_multipart():
            stack.extend(part.iter_parts())
        elif part.get_content_type() == "text/plain" and len(text) < 10000:
            charset = part.get_content_charset("us-ascii")
            if charset in {"utf-8", "us-ascii", "windows-1252", "iso-8859-1"}:
                text += " " + part.get_content()[:10000]
    category = classify(text)
    expires = None
    if category == "confirmation_request" and msg.get("Date"):
        match = re.search(r"(?:within|expires? in) ([0-9]{1,3}) hours?", text, re.I)
        if match:
            date = parsedate_to_datetime(str(msg["Date"]))
            if date.tzinfo and date.timestamp() <= now() + 300:
                expires = int(date.timestamp()) + 3600 * int(match.group(1))
                if expires <= now():
                    category = "expired"
    # Deliberately omit free-form body and subject. Imported MIME can contain unrelated PII.
    return {
        "classification": category,
        "trust": "correlated_unverified" if valid and not attachment else "quarantined",
        "expires_at": expires,
        "subject": "Case " + case.id[:8] + " · " + category.replace("_", " "),
        "attachment": attachment,
    }


def ingest(db, profile, case, data, *, alias=None, expected=None):
    if case.profile_id != profile.id:
        raise HTTPException(404, "Unknown case")
    guard(db, profile, case.broker_id)
    # Manual uploads use the same operator mapping, if configured.
    if not settings.demo and alias is None and (box := inboxes().get(profile.id)):
        alias, expected = box.alias, box.senders.get(case.broker_id)
    digest = hashlib.sha256(data).hexdigest()
    if db.scalar(
        select(Message.id).where(
            Message.profile_id == profile.id, Message.case_id == case.id, Message.digest == digest
        )
    ):
        return {"duplicate": True}
    try:
        result = parse(data, case, alias, expected)
    except Exception:
        raise HTTPException(422, "Unsupported or malformed message") from None
    mid = uid()
    db.add(
        Message(
            id=mid,
            case_id=case.id,
            profile_id=profile.id,
            digest=digest,
            encrypted=seal(result, f"mail:{profile.id}:{case.id}:{mid}:{digest}"),
        )
    )
    confirm = (
        result["trust"] == "correlated_unverified"
        and result["classification"] == "confirmation_request"
    )
    task(
        db,
        profile.id,
        "confirm" if confirm else "email_review",
        case.broker_id,
        case.id,
        result["expires_at"] if confirm else None,
        mid,
    )
    audit(db, None, profile.id, "mail.review", mid)
    return result


def messages(db, pid):
    return [
        dict(
            id=m.id,
            case_id=m.case_id,
            at=m.at,
            **unseal(m.encrypted, f"mail:{pid}:{m.case_id}:{m.id}:{m.digest}"),
        )
        for m in db.scalars(
            select(Message).where(Message.profile_id == pid).order_by(Message.at.desc()).limit(100)
        )
    ]


HOST = r"(?:[a-zA-Z0-9][a-zA-Z0-9-]{0,62}\.)+[a-zA-Z]{2,63}"
Mailbox = Annotated[str, Field(max_length=254, pattern=r"^[a-zA-Z0-9_+.-]{1,64}@" + HOST + r"$")]
BrokerKey = Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9_.-]{0,127}$")]


class Inbox(BaseModel):
    """Operator-installed fields only. Keep protocol arguments free of quoting and controls."""

    model_config = ConfigDict(strict=True, extra="forbid", hide_input_in_errors=True)
    host: str = Field(pattern="^" + HOST + "$", max_length=253, repr=False)
    username: str = Field(pattern=r"^[a-zA-Z0-9_+.%@-]{1,256}$", repr=False)
    password: str = Field(pattern=r"^[ -~]{1,1024}$", repr=False)
    alias: Mailbox = Field(repr=False)
    senders: dict[BrokerKey, Mailbox] = Field(default_factory=dict, repr=False, max_length=2048)


def _unique(pairs):
    value = dict(pairs)
    if len(pairs) != len(value):
        raise ValueError("Duplicate mailbox setting")
    return value


def inboxes():
    """Profiles opt into separate addresses. Configuration is never broker-supplied."""
    if not settings.mail_file or settings.demo:
        return {}
    with Path(settings.mail_file).open("rb") as source:
        content = source.read(256 * 1024 + 1)
    if len(content) > 256 * 1024:
        raise ValueError("Mailbox configuration too large")
    raw = json.loads(content, object_pairs_hook=_unique)
    if not isinstance(raw, dict) or any(not re.fullmatch(THREAD_ID, pid) for pid in raw):
        raise ValueError("Use a profile ID per mailbox")
    configs = {pid: Inbox.model_validate(value) for pid, value in raw.items()}
    if len({c.alias.lower() for c in configs.values()}) != len(configs):
        raise ValueError("Use distinct household aliases")
    return configs


def _public_address(value):
    address = ipaddress.ip_address(value)
    return address.is_global and not (
        address.is_multicast
        or address.is_reserved
        or address.is_unspecified
        or address.is_link_local
        or address.is_loopback
        or address.is_private
        or (
            address.version == 6
            and (address.ipv4_mapped or address.sixtofour or address.teredo or address.scope_id)
        )
    )


class PublicIMAP(imaplib.IMAP4_SSL):
    """Resolve once, dial that public IP and authenticate the original hostname with TLS."""

    def read(self, size):
        # Refuse oversized IMAP literals even if the server ignores our partial fetch.
        if not 0 <= size <= MAX_MAIL + 1:
            raise OSError("Oversized IMAP literal")
        return super().read(size)

    def _create_socket(self, timeout):
        import socket

        candidates = socket.getaddrinfo(self.host, self.port, type=socket.SOCK_STREAM)
        if not candidates or not all(_public_address(a[4][0]) for a in candidates):
            raise ValueError("Invalid inbox route")
        raw = socket.create_connection((candidates[0][4][0], self.port), timeout=timeout)
        try:
            return self.ssl_context.wrap_socket(raw, server_hostname=self.host)
        except Exception:
            raw.close()
            raise


def _active(db, profile, box):
    """Only active, configured cases for this owner and currently allowed controllers."""
    from app.cases import Case, scope

    if not profile or profile.synthetic or settings.demo:
        return {}
    try:
        guard(db, profile, lock=False)
    except HTTPException:
        return {}
    paused = set(json.loads(installation(db).paused))
    return {
        case.id: case
        for case in db.scalars(
            select(Case).where(
                Case.profile_id == profile.id,
                Case.progress.in_(ACTIVE),
                Case.broker_id.in_(list(box.senders)),
            )
        )
        if not paused.intersection(scope(case.broker_id))
    }


def _preflight(profile_id, box):
    from app.identity import Profile

    # A short read transaction closes before any network IO.
    with database.Sessions() as db:
        profile = db.get(Profile, profile_id)
        allowed = set(_active(db, profile, box))
        return allowed, profile.retention_days if profile else 0


def _read(conn, key, part, limit):
    status, parts = conn.uid("fetch", key, f"(BODY.PEEK[{part}]<0.{limit + 1}>)")
    if status != "OK":
        raise OSError("IMAP retrieval failed")
    if not parts or not isinstance(parts[0], tuple) or len(parts[0]) != 2:
        return b""
    raw = parts[0][1]
    return raw if isinstance(raw, bytes) and len(raw) <= limit else b""


def _linked(raw, alias):
    """Verify exact alias even though IMAP TO performs substring matching."""
    try:
        header = _headers(raw)
        if _address(header, "to") == alias.lower():
            return _thread(header)
    except Exception:
        # A single malformed message must not poison the entire batch.
        return None
    return None


def fetch(profile_id):
    """Header-first poll. No write locks held while connecting to the configured mail provider."""
    box = inboxes().get(profile_id)
    if not box or settings.demo:
        return []
    active, days = _preflight(profile_id, box)
    if not active:
        return []
    batch = []
    deadline = time.monotonic() + POLL_SECONDS
    cutoff = datetime.fromtimestamp(now() - days * 86400, UTC)
    month = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()[cutoff.month - 1]
    since = f"{cutoff.day:02}-{month}-{cutoff.year}"
    with PublicIMAP(box.host, 993, ssl_context=ssl.create_default_context(), timeout=8) as conn:
        conn.login(box.username, box.password)
        if conn.select("INBOX", readonly=True)[0] != "OK":
            raise OSError("IMAP mailbox unavailable")
        status, items = conn.uid(
            "search",
            None,
            "TO",
            f'"{box.alias}"',
            "SINCE",
            since,
            "OR",
            "SUBJECT",
            '"[FP-"',
            "HEADER",
            "In-Reply-To",
            '"@family-privacy.invalid"',
        )
        if status != "OK" or not items or not isinstance(items[0], bytes):
            raise OSError("IMAP search failed")
        for key in reversed(items[0].split()[-MAX_BATCH:]):
            if time.monotonic() >= deadline:
                break
            if not re.fullmatch(rb"[1-9][0-9]{0,9}", key):
                continue
            remaining, _ = _preflight(profile_id, box)
            active.intersection_update(remaining)
            if not active:
                break
            header = _read(conn, key, "HEADER.FIELDS (TO SUBJECT IN-REPLY-TO)", MAX_HEADER)
            case_id = _linked(header, box.alias)
            if case_id not in active:
                continue
            # A grant or stop may change after search. Check before the larger
            # fetch and let the scheduler fence ingestion in a new transaction.
            allowed, _ = _preflight(profile_id, box)
            if case_id not in allowed or time.monotonic() >= deadline:
                continue
            raw = _read(conn, key, "", MAX_MAIL)
            if _linked(raw, box.alias) == case_id:
                batch.append(raw)
    return batch


def process(db, profile, batch):
    """Only a freshly authorized, profile-scoped thread can enter the local review queue."""
    box = inboxes().get(profile.id)
    if not box:
        return 0
    active = _active(db, profile, box)
    count = 0
    for raw in batch:
        case = active.get(_linked(raw, box.alias))
        if not case:
            continue
        try:
            result = ingest(
                db, profile, case, raw, alias=box.alias, expected=box.senders[case.broker_id]
            )
            count += int(not result.get("duplicate"))
        except HTTPException as exc:
            if exc.status_code not in (409, 422):
                raise
    return count
