"""Autopilot delivery. The only process that needs an internet route.

It talks to one IMAP and one SMTP host per adult and to nothing else. Recipients
come from the shipped route book. Replies are untrusted text: they are reduced to
a category in memory and can never add a recipient, a field or a request.
"""

import re
import secrets
import smtplib
import socket
import ssl
import time
from datetime import UTC, datetime
from email import policy
from email.message import EmailMessage
from email.parser import BytesParser
from email.utils import format_datetime, formataddr
from html.parser import HTMLParser
from pathlib import Path

from fastapi import HTTPException
from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import aliased

from app import ai, autopilot, jurisdictions, mail, notify, routes
from app import db as database
from app import operations as ops
from app.ai import AIConfig
from app.autopilot import Grant, Mailbox, Outreach
from app.config import settings
from app.db import audit, now
from app.identity import Profile, identifiers
from app.notify import NotificationConfig
from app.operations import DAY

ALIVE = Path("/tmp/courier.alive")
POLL_EVERY = 15 * 60
SUMMARY_EVERY = 30 * DAY
STUCK_AFTER = 15 * 60
MAX_ATTEMPTS = 5
MAX_HEADERS = 400
MAX_BODIES = 40
PORTS = {465, 587}
REFERENCE = re.compile(r"(?:\[FP-|<fp\.)(" + mail.THREAD_ID + r")(?:\]|@)")
PRIVACY_SUBJECT = re.compile(
    r"\b(?:privacy|data|opt[ -]?out|delet|remov|suppress|ccpa|cpra|gdpr|dsar|request|ticket|"
    r"case|verif|confirm|unsubscribe|personal information)\b",
    re.I,
)
EXPIRY_PATTERN = re.compile(
    r"\b(?:within|expires?\s+in|valid\s+for)\s+(\d{1,3})\s*(hours?|days?)\b", re.I
)
URL_PATTERN = re.compile(r"https://[A-Za-z0-9._~:/?#\[\]@!$&'()*+,;=%-]{8,400}")
SPAM_FOLDERS = ("[Gmail]/Spam", "Spam", "Junk", "Junk Email", "Bulk Mail")


class Withdrawn(Exception):
    """Intent is durable, but policy changed before disclosure."""


class Rejected(Exception):
    """The provider refused this recipient. Nothing was delivered."""


class NotSent(Exception):
    """Failed before message data was transferred. Safe to try again."""


class Offline(NotSent):
    """The mail server could not be used at all. No broker is to blame."""


class Limited(Exception):
    """The provider is throttling this account. The recipient is fine."""


class SignInFailed(Exception):
    """The mailbox refused the stored credential."""


# --- Delivery -----------------------------------------------------------------


def _dial(host: str, port: int, timeout: float):
    """Resolve once, refuse anything but public addresses, then dial that address."""
    if port not in PORTS:
        raise NotSent("port")
    options = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    if not options or not all(mail._public_address(o[4][0]) for o in options):
        raise NotSent("route")
    return socket.create_connection((options[0][4][0], port), timeout=timeout)


class _TLS(smtplib.SMTP_SSL):
    def _get_socket(self, host, port, timeout):
        raw = _dial(host, port, timeout)
        try:
            return self.context.wrap_socket(raw, server_hostname=host)
        except Exception:
            raw.close()
            raise


class _StartTLS(smtplib.SMTP):
    def _get_socket(self, host, port, timeout):
        return _dial(host, port, timeout)


BUSY = re.compile(r"unavailable|temporar|try again|too many|\[(?:LIMIT|INUSE|UNAVAILABLE)\]", re.I)


def _session(box: dict):
    context = ssl.create_default_context()
    if box["port"] == 465:
        client = _TLS(box["smtp"], 465, timeout=30, context=context, local_hostname="localhost")
    else:
        client = _StartTLS(box["smtp"], 587, timeout=30, local_hostname="localhost")
    try:
        if box["port"] != 465:
            client.starttls(context=context)
        client.login(box["address"], box["password"])
    except smtplib.SMTPAuthenticationError as exc:
        client.close()
        # 4xx is the provider having a bad moment, not a wrong password.
        if exc.smtp_code < 500 or BUSY.search(str(exc.smtp_error)):
            raise Offline from exc
        raise SignInFailed from exc
    except Exception:
        client.close()
        raise
    return client


THROTTLED = re.compile(
    rb"5\.4\.5|5\.7\.|\b(?:limits?|quota|rate|spam|unsolicited|suspicious|blocked)\b", re.I
)


def _refusal(text) -> Exception:
    """Separate "this address is dead" from "slow down". Only the first ends a request."""
    return Limited() if THROTTLED.search(text or b"") else Rejected()


def deliver(box: dict, message: EmailMessage, *, authorize=None):
    """Return on acceptance. Any other exception means the outcome is unknown."""
    try:
        client = _session(box)
    except SignInFailed:
        raise
    except Exception as exc:
        raise Offline from exc
    try:
        try:
            if authorize:
                authorize()
            code, text = client.mail(box["address"])
            if code == 250:
                code, text = client.rcpt(str(message["To"]))
            elif code >= 500:
                raise Limited
        except (smtplib.SMTPException, OSError) as exc:
            raise NotSent from exc
        if code >= 500:
            raise _refusal(text)
        if code not in (250, 251):
            raise NotSent
        if authorize:
            authorize()
        # From here a lost connection may hide a successful delivery.
        code, text = client.data(message.as_bytes(policy=policy.SMTP))
        if 400 <= code < 500:
            raise NotSent
        if 500 <= code < 600:
            raise _refusal(text)
        if code != 250:
            raise RuntimeError("Unexpected SMTP acknowledgement")
    finally:
        try:
            client.quit()
        except (smtplib.SMTPException, OSError):
            client.close()


def compose(
    recipient: str, sender: str, person: str, subject: str, body: str, reference: str | None = None
) -> EmailMessage:
    message = EmailMessage(policy=policy.SMTP)
    message["From"] = formataddr((person, sender))
    message["To"] = recipient
    message["Subject"] = subject
    message["Date"] = format_datetime(datetime.now(UTC))
    host = sender.rpartition("@")[2]
    message["Message-ID"] = (
        f"<fp.{reference}@{host}>" if reference else f"<{secrets.token_hex(16)}@{host}>"
    )
    message.set_content(body)
    return message


# --- Reading replies ----------------------------------------------------------


class _Text(HTMLParser):
    """Visible text only. No rendering, links, images or styles."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts, self.hidden = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in ("style", "script", "head", "blockquote", "title"):
            self.hidden += 1
        elif tag in ("br", "p", "div", "tr", "li"):
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in ("style", "script", "head", "blockquote", "title") and self.hidden:
            self.hidden -= 1

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


QUOTE = re.compile(
    r"^\s*(?:On .{5,200}wrote:|-{2,}\s*Original Message|_{10,}|From:\s.+|"
    r"#+-? ?Please type your reply above)",
    re.I | re.M,
)


def visible(text: str) -> str:
    """What the broker wrote, without our quoted letter."""
    text = text[:20000]
    if match := QUOTE.search(text):
        # A helpdesk marker comes first and the answer follows it.
        text = text[match.end() :] if "above" in match[0].lower() else text[: match.start()]
    lines = [line for line in text.splitlines() if not line.lstrip().startswith(">")]
    return " ".join(" ".join(lines).split())[:6000]


_PENDING = r"(?:once|when|until|after|if|before|unless|whether|not|yet to be|will)\b[^.!?]{0,80}$"
_DONE = re.compile(
    r"\b(?:has|have|had|was|were|been)\s+(?:now\s+|been\s+|successfully\s+|already\s+|"
    r"permanently\s+)*(?:deleted|removed|suppressed|erased|purged|opted[ -]out)\b"
    r"|\bwe(?:'ve| have)?\s+(?:now\s+|successfully\s+)*(?:deleted|removed|suppressed|erased)\b"
    r"|\b(?:deletion|removal|opt[ -]?out|suppression)(?: request)? (?:is|has been|was) "
    r"(?:now )?(?:complete|completed|fulfilled|processed|successful)\b"
    r"|\brequest has been (?:completed|fulfilled)\b",
    re.I,
)
_NO_RECORD = re.compile(
    r"\bno\s+(?:matching\s+|personal\s+)*(?:record|records|data|information|match|matches|"
    r"results?)\b[^.]{0,60}\b(?:found|located|on file|associated|matching|about you|for you|"
    r"in our)\b"
    r"|\b(?:unable to|could not|couldn't|did not|didn't|cannot|can't)\s+(?:find|locate|identify|"
    r"match)\b"
    r"|\b(?:do not|don't)\s+(?:currently\s+)?(?:have|hold|maintain|store|possess)\s+(?:any\s+)?"
    r"(?:record|personal|data|information)",
    re.I,
)
_NEEDS = re.compile(
    r"\b(?:confirm|verify|validate)\s+(?:your|the|this)\s+(?:identity|email|request|residency|"
    r"address|account)"
    r"|\bclick\s+(?:here|the|on|below|this)\b[^.]{0,60}\b(?:confirm|verify|complete|submit)"
    r"|\b(?:please|must|need to|kindly)\s+(?:\w+\s+){0,4}(?:provide|supply|complete|fill|submit|"
    r"use our|send us|visit\b(?![^.]{0,80}\b(?:more|further) information))\b"
    r"|\b(?:need|require|provide|send)\w*\s+(?:\w+\s+){0,3}(?:additional|more|further)\s+"
    r"(?:information|details)\b"
    r"|\b(?:driver.s licen[cs]e|passport|government[- ]issued|photo id)\b",
    re.I,
)
_DENIED = re.compile(
    r"\b(?:cannot|can not|unable to|will not|won't|not able to)\s+(?:comply|process|honou?r|"
    r"fulfill?|delete|remove)\b"
    r"|\brequest (?:has been|is|was) (?:denied|rejected|declined)\b"
    r"|\bnot (?:eligible|entitled)\b|\bwe are not required to\b",
    re.I,
)


def _affirmed(pattern, text: str) -> bool:
    return any(
        not re.search(_PENDING, text[max(0, m.start() - 90) : m.start()], re.I)
        for m in pattern.finditer(text)
    )


def triage(text: str) -> str:
    """Cautious order: ask the adult before believing an outcome."""
    finished = _affirmed(_DONE, text)
    if _affirmed(_DENIED, text):
        return "denied"
    if question := _NEEDS.search(text):
        # A finished request with a polite footer is not a question.
        proof = re.search(r"confirm|verify|validate|licen|passport|photo id|gov", question[0], re.I)
        return "done" if finished and not proof else "needs_you"
    if _affirmed(_NO_RECORD, text):
        return "no_record"
    return "done" if finished else "acknowledged"


def _bounce(msg) -> bool:
    sender = mail._address(msg, "from").partition("@")[0]
    return msg.get_content_type() == "multipart/report" or sender in ("mailer-daemon", "postmaster")


def _plain(msg) -> str:
    plain, markup, stack, parts = [], [], [msg], 0
    while stack and parts < 25:
        part = stack.pop()
        parts += 1
        if part.get_content_disposition() == "attachment" or part.get_filename():
            continue
        if part.is_multipart() and part.get_content_maintype() == "multipart":
            stack.extend(reversed(list(part.iter_parts())))
        elif part.get_content_maintype() == "text":
            try:
                content = part.get_content()[:60000]
            except (LookupError, UnicodeError):
                continue
            (plain if part.get_content_subtype() == "plain" else markup).append(content)
    if any(p.strip() for p in plain):
        return "\n".join(plain)
    reader = _Text()
    reader.feed("\n".join(markup))
    return "".join(reader.parts)


def reference(raw: bytes) -> str | None:
    """Exactly one of our random references, or nothing."""
    try:
        head = BytesParser(policy=policy.default).parsebytes(raw, headersonly=True)
        fields = [
            str(v) for n in ("subject", "in-reply-to", "references") for v in head.get_all(n, [])
        ]
    except Exception:
        return None
    found = set(REFERENCE.findall(" ".join(fields)[:8000]))
    return found.pop() if len(found) == 1 else None


def _sender_domain(raw: bytes) -> str:
    try:
        head = BytesParser(policy=policy.default).parsebytes(raw, headersonly=True)
        return mail._address(head, "from").rpartition("@")[2].lower()[:253]
    except Exception:
        return ""


def _subject_text(raw: bytes) -> str:
    try:
        head = BytesParser(policy=policy.default).parsebytes(raw, headersonly=True)
        return str(head.get("subject", ""))[:400]
    except Exception:
        return ""


def _domain_match(host: str, active_domains: dict[str, str] | None) -> str | None:
    if not host or not active_domains:
        return None
    if host in active_domains:
        return active_domains[host]
    parts = host.split(".")
    for i in range(1, len(parts) - 1):
        parent = ".".join(parts[i:])
        if parent in active_domains:
            return active_domains[parent]
    return None


def _extract_expiry_hours(text: str) -> int | None:
    match = EXPIRY_PATTERN.search(text)
    if not match:
        return None
    amount = int(match.group(1))
    hours = amount * 24 if match.group(2).lower().startswith("day") else amount
    return hours if 1 <= hours <= 720 else None


def _extract_portal_url(text: str, sender_host: str) -> str | None:
    for match in URL_PATTERN.finditer(text):
        candidate = match.group(0).rstrip(".,);]>'\"")
        safe = ai._safe_https_url(candidate)
        if not safe:
            continue
        low = safe.lower()
        if any(
            kw in low
            for kw in (
                "privacy",
                "optout",
                "opt-out",
                "dsar",
                "request",
                "confirm",
                "verify",
                "portal",
                "onetrust",
                "datagrail",
                "trustarc",
                "transcend",
                "ketch",
                "remove",
                "suppress",
            )
        ) or (sender_host and sender_host in low):
            return safe
    return None


def _summarize_visible(text: str) -> str:
    cleaned = ai._clean_text(text, 220)
    if len(cleaned) <= 200:
        return cleaned
    cut = cleaned[:200].rsplit(" ", 1)[0]
    return (cut or cleaned[:197]) + "…"


def _infer_action_type(category: str, text: str, portal_url: str | None) -> str:
    if category == "denied":
        return "appeal"
    if category != "needs_you":
        return "none"
    low = text.lower()
    if re.search(r"driver.s licen[cs]e|passport|government[- ]issued|photo id", low):
        return "id_requested"
    if re.search(r"click|confirm|verify|validate", low):
        return "confirm_email"
    if portal_url or re.search(r"web form|portal|online form|website", low):
        return "web_form"
    return "more_info"


def read_reply(raw: bytes) -> tuple[str | None, str, str]:
    """Return our reference, a category and the sending domain."""
    result = inspect_reply(raw)
    return result["ref"], result["category"], result["host"]


def inspect_reply(
    raw: bytes,
    *,
    active_domains: dict[str, str] | None = None,
    ai_config: dict | None = None,
    vault_fields: list[dict] | None = None,
    sender: str | None = None,
    ai_invoker=ai.call_provider,
) -> dict:
    """Parse, correlate, and classify a broker reply with optional PII-scrubbed AI."""
    if raw.lower().count(b"\ncontent-type:") > 25:
        raise ValueError("Too many parts")
    msg = BytesParser(policy=policy.default).parsebytes(raw)
    host = mail._address(msg, "from").rpartition("@")[2].lower()[:253]
    ref = reference(raw)
    if _bounce(msg):
        if not ref:
            found = set(REFERENCE.findall(raw[:200000].decode("ascii", "replace")))
            ref = found.pop() if len(found) == 1 else None
        # A delay notice is not a failure.
        delayed = re.search(rb"^action:\s*delayed", raw, re.I | re.M)
        category = "acknowledged" if delayed else "bounced"
        return {
            "ref": ref,
            "category": category,
            "host": host,
            "summary": "Delivery delayed; mail server will retry."
            if delayed
            else "The broker's email address bounced and could not be delivered.",
            "action_type": "none",
            "portal_url": None,
            "expires_hours": None,
            "ai_used": False,
        }
    plain = _plain(msg)
    clean_body = visible(plain)
    if not ref and active_domains:
        subj = _subject_text(raw)
        if PRIVACY_SUBJECT.search(subj) or PRIVACY_SUBJECT.search(clean_body[:400]):
            ref = _domain_match(host, active_domains)
    if ai_config:
        analyzed = ai.analyze_reply(ai_config, clean_body, vault_fields, sender, invoker=ai_invoker)
        if analyzed:
            return {
                "ref": ref,
                "category": analyzed.category,
                "host": host,
                "summary": analyzed.summary,
                "action_type": analyzed.action_type,
                "portal_url": analyzed.portal_url,
                "expires_hours": analyzed.expires_hours,
                "ai_used": True,
            }
    category = triage(clean_body)
    portal_url = _extract_portal_url(plain, host) if category == "needs_you" else None
    return {
        "ref": ref,
        "category": category,
        "host": host,
        "summary": _summarize_visible(clean_body),
        "action_type": _infer_action_type(category, clean_body, portal_url),
        "portal_url": portal_url,
        "expires_hours": _extract_expiry_hours(clean_body),
        "ai_used": False,
    }


def _imap(box: dict):
    client = mail.PublicIMAP(box["imap"], 993, ssl_context=ssl.create_default_context(), timeout=20)
    try:
        client.login(box["address"], box["password"])
    except client.error as exc:
        client.shutdown()
        if BUSY.search(str(exc)):
            raise OSError("Mailbox busy") from exc
        raise SignInFailed from exc
    if client.select("INBOX", readonly=True)[0] != "OK":
        raise OSError("Inbox unavailable")
    return client


def _status(client) -> tuple[int, int]:
    values = []
    for code in ("UIDVALIDITY", "UIDNEXT"):
        _, data = client.response(code)
        values.append(int(data[0]) if data and data[0] else 0)
    return values[0], values[1]


def verify(box: dict) -> tuple[int, int]:
    """Check both servers. Start reading only from mail that arrives after today."""
    _session(box).quit()
    client = _imap(box)
    try:
        validity, following = _status(client)
        return validity, max(0, following - 1)
    finally:
        client.logout()


def _header_matches(header: bytes, known: set[str], active_domains: dict[str, str] | None) -> bool:
    if re.search(rb"^from:.*(?:mailer-daemon|postmaster)@", header, re.I | re.M):
        return True
    padded = header + b"\r\n\r\n"
    if reference(padded) in known:
        return True
    if active_domains:
        host = _sender_domain(padded)
        if _domain_match(host, active_domains) and PRIVACY_SUBJECT.search(_subject_text(padded)):
            return True
    return False


def _spam_mailbox(client) -> str | None:
    """Discover a server-advertised Spam/Junk mailbox via LIST (never guess blindly)."""
    try:
        status, rows = client.list()
    except Exception:
        return None
    if status != "OK" or not rows:
        return None
    for row in rows:
        if not isinstance(row, bytes):
            continue
        line = row.decode("utf-8", "ignore")
        # Parse: (<flags>) "<delim>" <mailbox>
        m = re.match(r"^\(([^)]*)\)\s+(?:\"[^\"]*\"|NIL)\s+(.+)$", line.strip())
        if not m:
            continue
        flags, name = m.group(1).lower(), m.group(2).strip().strip('"')
        if name.upper() == "INBOX":
            continue
        if "\\junk" in flags or name.lower() in {f.lower() for f in SPAM_FOLDERS}:
            return name
    return None


def _scan_spam(
    client, known: set[str], active_domains: dict[str, str] | None, limit: int = 10
) -> list[bytes]:
    """Best-effort read-only check of an advertised Spam/Junk folder for missed broker replies."""
    folder = _spam_mailbox(client)
    if not folder:
        return []
    found: list[bytes] = []
    try:
        status, _ = client.select(f'"{folder}"', readonly=True)
        if status != "OK":
            return []
        _, following = _status(client)
        if following <= 1:
            return []
        start = max(1, following - 60)
        st, rows = client.uid(
            "fetch",
            f"{start}:{following - 1}",
            "(UID BODY.PEEK[HEADER.FIELDS (FROM SUBJECT IN-REPLY-TO REFERENCES)])",
        )
        if st != "OK":
            return []
        keys = []
        for row in rows or []:
            if not isinstance(row, tuple) or not (uid_m := re.search(rb"UID (\d+)", row[0])):
                continue
            if _header_matches(row[1][: mail.MAX_HEADER], known, active_domains):
                keys.append(int(uid_m[1]))
        for key in sorted(keys)[-limit:]:
            raw = _body(client, key)
            if raw:
                found.append(raw)
    except Exception:
        return []
    return found


def fetch(
    box: dict,
    validity: int | None,
    cursor: int,
    known: set[str],
    active_domains: dict[str, str] | None = None,
):
    """Header-first. Bodies for known references, bounces, or uniquely matched broker domains."""
    client = _imap(box)
    try:
        current, following = _status(client)
        if validity != current:
            # The provider renumbered the mailbox. Look back over recent mail once.
            validity, cursor = current, max(0, following - 1 - MAX_HEADERS)
        reached = cursor
        inbox_bodies: list[bytes] = []
        if not (following and following <= cursor + 1):
            end = cursor + MAX_HEADERS
            if following:
                end = min(end, following - 1)
            status, rows = client.uid(
                "fetch",
                f"{cursor + 1}:{end}",
                "(UID BODY.PEEK[HEADER.FIELDS (FROM SUBJECT IN-REPLY-TO REFERENCES)])",
            )
            if status != "OK":
                raise OSError("Inbox read failed")
            seen, wanted = cursor, []
            for row in rows or []:
                if not isinstance(row, tuple) or not (uid_m := re.search(rb"UID (\d+)", row[0])):
                    continue
                key, header = int(uid_m[1]), row[1][: mail.MAX_HEADER]
                if not cursor < key <= end:
                    continue
                seen = max(seen, key)
                if _header_matches(header, known, active_domains):
                    wanted.append(key)
            wanted.sort()
            # UIDs have gaps, so an empty range still moves forward. Resume after a full batch.
            reached = end if following else seen
            if len(wanted) > MAX_BODIES:
                reached = wanted[MAX_BODIES] - 1
            inbox_bodies = [raw for key in wanted[:MAX_BODIES] if (raw := _body(client, key))]
        spam_bodies = (
            _scan_spam(client, known, active_domains) if len(inbox_bodies) < MAX_BODIES else []
        )
        return validity, reached, inbox_bodies + spam_bodies
    finally:
        client.logout()


def _body(client, key: int) -> bytes:
    """The first 512 KiB. Text comes first, so a large attachment is simply cut off."""
    status, parts = client.uid("fetch", str(key), f"(BODY.PEEK[]<0.{mail.MAX_MAIL}>)")
    if status != "OK":
        raise OSError("Inbox read failed")
    found = [p[1] for p in parts or [] if isinstance(p, tuple)]
    return found[0] if found and isinstance(found[0], bytes) else b""


# --- Transactions -------------------------------------------------------------


def _daily_cap(plan: dict, granted_at: int, at: int) -> int:
    """Optional sender warm-up protects fresh free mailboxes from spam throttling."""
    target = plan["daily"]
    if not plan.get("warmup", True):
        return target
    elapsed = max(0, at - granted_at)
    if elapsed < 2 * DAY:
        return min(target, 10)
    if elapsed < 4 * DAY:
        return min(target, 20)
    return target


def claim(profile_id: str, at: int) -> dict | None:
    """Check every permission, commit the intent, then let the caller connect."""
    with database.Sessions.begin() as db:
        profile = db.get(Profile, profile_id)
        if not profile:
            return None
        try:
            profile = ops.guard(db, profile)
            plan, fields, sender = autopilot.standing(db, profile)
        except HTTPException:
            return None
        grant, box = db.get(Grant, profile_id), db.get(Mailbox, profile_id)
        if box.status != "ok" or box.retry_at > at or grant.next_send_at > at:
            return None
        day = at - DAY
        used = db.scalar(
            select(func.count())
            .select_from(Outreach)
            .where(
                Outreach.profile_id == profile_id,
                or_(Outreach.claimed_at > day, Outreach.reminded_at > day),
            )
        )
        if used >= _daily_cap(plan, grant.granted_at, at):
            return None
        jurisdiction = plan.get("jurisdiction", "voluntary")
        remind_after = jurisdictions.get(jurisdiction).response_days * DAY
        held = autopilot.held_brokers(db, profile_id)
        reachable = {
            key: candidate
            for key, candidate in autopilot.allowed_routes(plan).items()
            if not held.intersection(candidate.brokers)
        }
        newer = aliased(Outreach)
        late = select(Outreach).where(
            ~select(newer.id)
            .where(
                newer.profile_id == Outreach.profile_id,
                newer.route_id == Outreach.route_id,
                newer.cycle > Outreach.cycle,
            )
            .exists(),
            Outreach.profile_id == profile_id,
            Outreach.state.in_(autopilot.WAITING),
            Outreach.reminded_at.is_(None),
            Outreach.sent_at <= at - remind_after,
            Outreach.due_at <= at,
        )
        fresh = select(Outreach).where(
            Outreach.profile_id == profile_id, Outreach.state == "queued", Outreach.due_at <= at
        )
        for reminder, query in ((True, late.order_by(Outreach.sent_at)), (False, fresh)):
            if not reminder:
                query = query.order_by(Outreach.due_at, Outreach.id)
            query = query.where(Outreach.route_id.in_(reachable))
            for row in db.scalars(query.with_for_update(skip_locked=True)):
                route = reachable.get(row.route_id)
                if not route or autopilot.paused(db, route):
                    continue
                if not autopilot.matches_scope(row, route):
                    continue
                person = autopilot.full_name(fields)
                since = (
                    datetime.fromtimestamp(row.sent_at, UTC).strftime("%B %-d, %Y")
                    if reminder
                    else None
                )
                message = compose(
                    route.mailbox,
                    sender,
                    person,
                    ("Reminder: " if reminder else "") + autopilot.subject_line(row.id),
                    autopilot.letter(
                        route.names,
                        fields,
                        sender,
                        reminder=since,
                        jurisdiction=jurisdiction,
                    ),
                    None if reminder else row.id,
                )
                if reminder:
                    parent = f"<fp.{row.id}@{sender.rpartition('@')[2]}>"
                    message["In-Reply-To"] = message["References"] = parent
                    row.reminded_at = at
                row.state = "sending"
                row.claimed_at = at
                grant.next_send_at = at + 45 + secrets.randbelow(180)
                return {
                    "id": row.id,
                    "reminder": reminder,
                    "route": route,
                    "claim": at,
                    "approval": plan["digest"],
                    "message": message,
                    "box": autopilot.mailbox_settings(box),
                    "revision": box.revision,
                }
    return None


def settle(profile_id: str, job: dict, outcome: str, at: int):
    notify_sign_in = False
    with database.Sessions.begin() as db:
        row = db.get(Outreach, job["id"], with_for_update=True)
        if not row or row.state != "sending" or row.profile_id != profile_id:
            return
        if outcome in ("accepted", "uncertain"):
            row.state = "sent" if outcome == "accepted" else "uncertain"
            row.sent_at = row.sent_at or at
        elif outcome == "rejected":
            row.state = "bounced"
        elif outcome in ("offline", "sign_in", "withdrawn"):
            # Nothing is wrong with the broker. Put it back untouched.
            row.state = "sent" if job["reminder"] else "queued"
            row.reminded_at = None
            row.claimed_at = row.sent_at
        else:
            # Includes a throttled message, so one refused broker cannot block the queue.
            row.attempts += 1
            row.claimed_at = row.sent_at
            if job["reminder"]:
                row.state, row.reminded_at = "sent", None if row.attempts < MAX_ATTEMPTS else at
            else:
                row.state = "queued" if row.attempts < MAX_ATTEMPTS else "bounced"
            row.due_at = at + (DAY if outcome == "limited" else min(DAY, 900 * 4**row.attempts))
        audit(db, None, profile_id, "autopilot.delivery." + outcome, row.id)
        if outcome != "withdrawn":
            notify_sign_in = _mailbox_result(db, profile_id, job["revision"], outcome, at)
    if notify_sign_in:
        send_notification(
            profile_id,
            "Family Privacy: Mailbox needs reconnecting",
            "Your email provider rejected the saved app password. Open Family Privacy to reconnect.",
            kind="error",
        )


def _mailbox_result(db, profile_id, revision, outcome, at) -> bool:
    box = db.get(Mailbox, profile_id, with_for_update=True)
    if not box or box.revision != revision:
        return False
    if outcome == "sign_in":
        was_failed = box.status == "failed" and box.error == "sign_in"
        box.status, box.error = "failed", "sign_in"
        ops.task(db, profile_id, "mailbox")
        return not was_failed
    if outcome == "limited":
        box.error, box.retry_at = "limited", at + DAY
    elif outcome in ("retry", "offline"):
        box.error, box.retry_at = "unavailable", at + POLL_EVERY
    else:
        box.error = None
    return False


def _authorize_delivery(profile_id, job):
    # The intent transaction is over. Refresh credentials and scope from a new snapshot,
    # including after a potentially slow SMTP handshake. Never hold DB locks over I/O.
    with database.Sessions.begin() as db:
        profile = db.get(Profile, profile_id)
        if not settings.email or settings.demo or not profile:
            raise Withdrawn
        try:
            profile = ops.guard(db, profile)
            plan, _, _ = autopilot.standing(db, profile)
        except HTTPException:
            raise Withdrawn from None
        row = db.get(Outreach, job["id"], with_for_update=True)
        box = db.get(Mailbox, profile_id)
        route = job["route"]
        if (
            not row
            or row.profile_id != profile_id
            or row.state != "sending"
            or row.claimed_at != job["claim"]
            or not autopilot.matches_scope(row, route)
            or autopilot.held_brokers(db, profile_id, exclude=row.id).intersection(route.brokers)
            or not box
            or box.status != "ok"
            or box.revision != job["revision"]
            or plan["digest"] != job["approval"]
            or autopilot.allowed_routes(plan).get(route.id) != route
            or autopilot.paused(db, route)
        ):
            raise Withdrawn


def send_one(profile_id: str, *, transport=deliver, at: int | None = None) -> bool:
    job = claim(profile_id, at or now())
    if not job:
        return False
    try:

        def authorize():
            _authorize_delivery(profile_id, job)

        authorize()
        if transport is deliver:
            transport(job["box"], job["message"], authorize=authorize)
        else:
            transport(job["box"], job["message"])
        outcome = "accepted"
    except Withdrawn:
        settle(profile_id, job, "withdrawn", at or now())
        return False
    except Rejected:
        outcome = "rejected"
    except SignInFailed:
        outcome = "sign_in"
    except Limited:
        outcome = "limited"
    except Offline:
        outcome = "offline"
    except NotSent:
        outcome = "retry"
    except Exception:
        # The connection died after data started. Never repeat an uncertain send.
        outcome = "uncertain"
    settle(profile_id, job, outcome, at or now())
    return True


def _active_domains(db, profile_id: str) -> dict[str, str]:
    """Map uniquely active broker domains -> outreach ID for stripped-subject fallback."""
    book = routes.book()
    catalog_by_id = ops.inventory()[0]
    counts_by_host: dict[str, list[str]] = {}
    cutoff = now() - 180 * DAY
    for row in db.scalars(
        select(Outreach).where(
            Outreach.profile_id == profile_id,
            Outreach.state.in_(("sent", "acknowledged", "uncertain")),
            Outreach.sent_at >= cutoff,
        )
    ):
        route = book.get(row.route_id)
        if not route:
            continue
        hosts = {route.mailbox.rpartition("@")[2].lower()}
        for bid in route.brokers:
            if rec := catalog_by_id.get(bid):
                hosts.update(d.lower() for d in rec.get("domains") or () if d)
        for host in hosts:
            counts_by_host.setdefault(host, []).append(row.id)
    # Only correlate when a domain maps unambiguously to a single active request.
    return {host: ids[0] for host, ids in counts_by_host.items() if len(set(ids)) == 1}


def _box(profile_id: str):
    """Mailbox access also needs consent, no pause and no emergency stop."""
    with database.Sessions() as db:
        profile, row = db.get(Profile, profile_id), db.get(Mailbox, profile_id)
        if not profile or not row:
            return None
        try:
            ops.guard(db, profile, lock=False)
        except HTTPException:
            return None
        known = set(
            db.scalars(
                select(Outreach.id).where(
                    Outreach.profile_id == profile_id, Outreach.claimed_at.is_not(None)
                )
            )
        )
        domains = _active_domains(db, profile_id) if known else {}
        ai_row = db.get(AIConfig, profile_id)
        ai_cfg = (
            ai.runtime_config(ai_row)
            if ai_row and ai_row.enabled and ai_row.status == "ok"
            else None
        )
        vault_fields = identifiers(profile) if ai_cfg else None
        return row, autopilot.mailbox_settings(row), known, domains, ai_cfg, vault_fields


def check_mailbox(profile_id: str, *, verifier=verify) -> bool:
    found = _box(profile_id)
    if not found or found[0].status != "pending" or found[0].retry_at > now():
        return False
    row, box, known, _, _, _ = found
    try:
        validity, cursor = verifier(box)
        if known:
            # Reconnected. Replies may have arrived in between, so look back once.
            cursor = max(0, cursor - MAX_HEADERS)
        status, error = "ok", None
    except SignInFailed:
        status, error, validity, cursor = "failed", "sign_in", None, 0
    except Exception:
        status, error, validity, cursor = "failed", "unavailable", None, 0
    with database.Sessions.begin() as db:
        current = db.get(Mailbox, profile_id, with_for_update=True)
        if current and current.revision == row.revision:
            current.status, current.error = status, error
            current.validity, current.cursor, current.checked_at = validity, cursor, now()
            audit(db, None, profile_id, "mailbox." + status)
    return True


def check_ai(profile_id: str, *, invoker=ai.call_provider) -> bool:
    """Verify pending AI provider credentials inside courier (never in API)."""
    with database.Sessions() as db:
        profile, row = db.get(Profile, profile_id), db.get(AIConfig, profile_id)
        if not profile or not row or not row.enabled or row.status != "pending":
            return False
        try:
            ops.guard(db, profile, lock=False)
        except HTTPException:
            return False
        cfg, revision = ai.runtime_config(row), row.revision
    try:
        ai.verify_connection(cfg, invoker=invoker)
        status, err = "ok", None
    except PermissionError:
        status, err = "failed", "auth"
    except RuntimeError:
        status, err = "failed", "rate_limit"
    except Exception:
        status, err = "failed", "unavailable"
    with database.Sessions.begin() as db:
        current = db.get(AIConfig, profile_id, with_for_update=True)
        if current and current.revision == revision:
            current.status, current.error, current.checked_at = status, err, now()
            audit(db, None, profile_id, "ai." + status)
    return True


def check_notifications(profile_id: str, *, poster=notify._post_public) -> bool:
    """Send a zero-PII test alert for newly configured push notifications."""
    with database.Sessions() as db:
        profile, row = db.get(Profile, profile_id), db.get(NotificationConfig, profile_id)
        if not profile or not row or not row.enabled or row.status != "pending":
            return False
        try:
            ops.guard(db, profile, lock=False)
        except HTTPException:
            return False
        cfg, revision = notify.read_config(row), row.revision
    try:
        notify.send_alert(
            cfg,
            "Family Privacy",
            "Notifications are connected. You will be alerted when a broker reply needs you.",
            poster=poster,
        )
        status, err = "ok", None
    except Exception:
        status, err = "failed", "unavailable"
    with database.Sessions.begin() as db:
        current = db.get(NotificationConfig, profile_id, with_for_update=True)
        if current and current.revision == revision:
            current.status, current.error = status, err
            if status == "ok":
                current.last_sent_at = now()
            audit(db, None, profile_id, "notifications." + status)
    return True


def send_notification(
    profile_id: str,
    title: str,
    message: str,
    *,
    kind: str = "attention",
    urgent: bool = False,
    poster=notify._post_public,
) -> bool:
    """Deliver a privacy-safe aggregate alert if enabled for this profile."""
    at = now()
    with database.Sessions() as db:
        profile, row = db.get(Profile, profile_id), db.get(NotificationConfig, profile_id)
        if not profile or not row or not row.enabled or row.status != "ok":
            return False
        try:
            ops.guard(db, profile, lock=False)
        except HTTPException:
            return False
        cfg = notify.read_config(row)
        if kind == "attention" and not cfg.get("on_attention", True):
            return False
        if kind == "error" and not cfg.get("on_error", True):
            return False
        if not urgent and row.last_sent_at and at - row.last_sent_at < POLL_EVERY:
            return False
        revision = row.revision
    try:
        notify.send_alert(cfg, title, message, urgent=urgent, poster=poster)
    except Exception:
        return False
    with database.Sessions.begin() as db:
        current = db.get(NotificationConfig, profile_id, with_for_update=True)
        if current and current.revision == revision:
            current.last_sent_at = at
    return True


def poll(
    profile_id: str,
    *,
    reader=fetch,
    ai_invoker=ai.call_provider,
    poster=notify._post_public,
) -> int:
    found = _box(profile_id)
    if not found or found[0].status != "ok" or not found[2]:
        return 0
    row, box, known, active_domains, ai_cfg, vault_fields = found
    at = now()
    if (row.retry_at > at and row.error != "limited") or (row.checked_at or 0) > at - POLL_EVERY:
        return 0
    try:
        if reader is fetch:
            validity, cursor, batch = reader(box, row.validity, row.cursor, known, active_domains)
        else:
            validity, cursor, batch = reader(box, row.validity, row.cursor, known)
    except Exception as exc:
        with database.Sessions.begin() as db:
            outcome = "sign_in" if isinstance(exc, SignInFailed) else "retry"
            _mailbox_result(db, profile_id, row.revision, outcome, at)
        return 0
    results = []
    for raw in batch:
        try:
            results.append(
                inspect_reply(
                    raw,
                    active_domains=active_domains,
                    ai_config=ai_cfg,
                    vault_fields=vault_fields,
                    sender=box["address"],
                    ai_invoker=ai_invoker,
                )
            )
        except Exception:
            # One malformed message must not block the rest. Still tell the adult.
            results.append(
                {
                    "ref": reference(raw),
                    "category": "needs_you",
                    "host": "",
                    "summary": "A broker replied in a format that needs manual review.",
                    "action_type": "more_info",
                    "portal_url": None,
                    "expires_hours": None,
                    "ai_used": False,
                }
            )
    count = 0
    new_attention = 0
    urgent_expiry = False
    with database.Sessions.begin() as db:
        profile = db.get(Profile, profile_id)
        try:
            ops.guard(db, profile)
        except (HTTPException, AttributeError):
            return 0
        current = db.get(Mailbox, profile_id, with_for_update=True)
        if not current or current.revision != row.revision:
            return 0
        for item in results:
            ref = item["ref"]
            entry = db.get(Outreach, ref, with_for_update=True) if ref else None
            if entry and entry.profile_id == profile_id and entry.claimed_at:
                expires_at = (
                    at + item["expires_hours"] * 3600 if item.get("expires_hours") else None
                )
                newly = autopilot.note_reply(
                    db,
                    entry,
                    item["category"],
                    item["host"],
                    at,
                    summary=item.get("summary"),
                    action_type=item.get("action_type"),
                    portal_url=item.get("portal_url"),
                    expires_at=expires_at,
                    ai_used=bool(item.get("ai_used")),
                )
                if newly:
                    new_attention += 1
                    if expires_at:
                        urgent_expiry = True
                count += 1
        current.validity, current.cursor = validity, cursor
        current.checked_at = at
        if current.retry_at <= at:
            current.error = None
    if new_attention:
        plural = "reply needs" if new_attention == 1 else "replies need"
        extra = " One includes an expiring confirmation window." if urgent_expiry else ""
        send_notification(
            profile_id,
            "Family Privacy: Action needed",
            f"{new_attention} broker {plural} your attention.{extra} Open Family Privacy to review.",
            kind="attention",
            urgent=urgent_expiry,
            poster=poster,
        )
    return count


def recover(at: int):
    """A process that died mid-send leaves an unknown outcome, not a retry."""
    with database.Sessions.begin() as db:
        db.execute(
            update(Outreach)
            .where(Outreach.state == "sending", Outreach.claimed_at < at - STUCK_AFTER)
            .values(state="uncertain", sent_at=func.coalesce(Outreach.sent_at, Outreach.claimed_at))
        )


def replenish(profile_id: str):
    with database.Sessions.begin() as db:
        profile = db.get(Profile, profile_id)
        try:
            profile = ops.guard(db, profile)
            plan, _, _ = autopilot.standing(db, profile)
        except (HTTPException, AttributeError):
            return
        autopilot.enqueue(db, profile, plan, now())


def summarize(profile_id: str, *, transport=deliver) -> bool:
    """Monthly counts to the adult's own address. No broker names or details."""
    at = now()
    with database.Sessions.begin() as db:
        profile = db.get(Profile, profile_id)
        try:
            profile = ops.guard(db, profile)
            plan, _, sender = autopilot.standing(db, profile)
        except (HTTPException, AttributeError):
            return False
        grant, box = db.get(Grant, profile_id), db.get(Mailbox, profile_id)
        if not plan["summary"] or grant.summary_at > at - SUMMARY_EVERY or box.status != "ok":
            return False
        # Move the date first. A lost summary is better than a repeated one.
        grant.summary_at = at
        state = autopilot.overview(db, profile)
        config = autopilot.mailbox_settings(box)
    c = state["counts"]
    body = "\n".join(
        [
            "Here is where your privacy requests stand.",
            "",
            f"  {c['sent_ever']:>5}  requests with delivery attempts",
            f"  {c['settled']:>5}  requests closed or reported settled",
            f"  {c['waiting']:>5}  waiting for an answer",
            f"  {c['queued']:>5}  queued",
            f"  {c['review']:>5}  need review, including delivery problems",
            "",
            f"Quick opt-outs finished: {state['guided_done']} of {state['guided_total']}",
            "",
            "Open Family Privacy to review delivery status and any remaining tasks.",
            "",
        ]
    )

    def authorize():
        with database.Sessions.begin() as db:
            profile = db.get(Profile, profile_id)
            if not profile or not settings.email or settings.demo:
                raise Withdrawn
            current = ops.guard(db, profile)
            approval, _, address = autopilot.standing(db, current)
            mailbox = db.get(Mailbox, profile_id)
            if (
                not approval["summary"]
                or approval["digest"] != plan["digest"]
                or address != sender
                or not mailbox
                or mailbox.status != "ok"
                or mailbox.revision != box.revision
            ):
                raise Withdrawn

    try:
        message = compose(sender, sender, "Family Privacy", "Your privacy summary", body)
        authorize()
        if transport is deliver:
            transport(config, message, authorize=authorize)
        else:
            transport(config, message)
    except Exception:
        return False
    return True


def cycle(*, replenishing=False) -> int:
    with database.Sessions() as db:
        if ops.installation(db).stopped:
            return 0
        profiles = sorted(
            set(db.scalars(select(Mailbox.profile_id)))
            | set(db.scalars(select(AIConfig.profile_id)))
            | set(db.scalars(select(NotificationConfig.profile_id)))
        )
    recover(now())
    work = 0
    for pid in profiles:
        try:
            work += check_mailbox(pid)
            work += check_ai(pid)
            work += check_notifications(pid)
            if replenishing:
                replenish(pid)
                summarize(pid)
            work += send_one(pid) + poll(pid)
        except Exception:
            # One adult's outage must not stop another's requests. No details logged.
            print('{"event":"courier.profile_failed"}', flush=True)
    return work


def run():
    settings.validate()
    if not settings.email:
        print('{"event":"courier.disabled"}', flush=True)
    next_plan = 0
    while True:
        try:
            if settings.email:
                due = now() >= next_plan
                cycle(replenishing=due)
                if due:
                    next_plan = now() + 3600
            ALIVE.touch()
        except Exception:
            print('{"event":"courier.unavailable","retry_seconds":30}', flush=True)
            time.sleep(20)
        time.sleep(10)


if __name__ == "__main__":
    run()
