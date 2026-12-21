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

from app import autopilot, mail
from app import db as database
from app import operations as ops
from app.autopilot import Grant, Mailbox, Outreach
from app.config import settings
from app.db import audit, now
from app.identity import Profile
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


def deliver(box: dict, message: EmailMessage):
    """Return on acceptance. Any other exception means the outcome is unknown."""
    try:
        client = _session(box)
    except SignInFailed:
        raise
    except Exception as exc:
        raise Offline from exc
    try:
        try:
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
        # From here a lost connection may hide a successful delivery.
        code, text = client.data(message.as_bytes(policy=policy.SMTP))
        if 400 <= code < 500:
            raise NotSent
        if code != 250:
            raise _refusal(text)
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


def read_reply(raw: bytes) -> tuple[str | None, str, str]:
    """Return our reference, a category and the sending domain."""
    if raw.lower().count(b"\ncontent-type:") > 25:
        raise ValueError("Too many parts")
    msg = BytesParser(policy=policy.default).parsebytes(raw)
    host = mail._address(msg, "from").rpartition("@")[2][:253]
    ref = reference(raw)
    if _bounce(msg):
        if not ref:
            found = set(REFERENCE.findall(raw[:200000].decode("ascii", "replace")))
            ref = found.pop() if len(found) == 1 else None
        # A delay notice is not a failure.
        delayed = re.search(rb"^action:\s*delayed", raw, re.I | re.M)
        return ref, "acknowledged" if delayed else "bounced", host
    return ref, triage(visible(_plain(msg))), host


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


def fetch(box: dict, validity: int | None, cursor: int, known: set[str]):
    """Header-first. Bodies only for a known reference or a bounce notice."""
    client = _imap(box)
    try:
        current, following = _status(client)
        if validity != current:
            # The provider renumbered the mailbox. Look back over recent mail once.
            validity, cursor = current, max(0, following - 1 - MAX_HEADERS)
        if following and following <= cursor + 1:
            return validity, cursor, []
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
            if not isinstance(row, tuple) or not (uid := re.search(rb"UID (\d+)", row[0])):
                continue
            key, header = int(uid[1]), row[1][: mail.MAX_HEADER]
            if not cursor < key <= end:
                continue
            seen = max(seen, key)
            daemon = re.search(rb"^from:.*(?:mailer-daemon|postmaster)@", header, re.I | re.M)
            if daemon or reference(header + b"\r\n\r\n") in known:
                wanted.append(key)
        wanted.sort()
        # UIDs have gaps, so an empty range still moves forward. Resume after a full batch.
        reached = end if following else seen
        if len(wanted) > MAX_BODIES:
            reached = wanted[MAX_BODIES] - 1
        bodies = (_body(client, key) for key in wanted[:MAX_BODIES])
        return validity, reached, [raw for raw in bodies if raw]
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
        if used >= plan["daily"]:
            return None
        reachable = autopilot.allowed_routes(plan)
        late = select(Outreach).where(
            Outreach.profile_id == profile_id,
            Outreach.state.in_(autopilot.WAITING),
            Outreach.reminded_at.is_(None),
            Outreach.sent_at <= at - autopilot.REMIND_AFTER,
        )
        fresh = select(Outreach).where(
            Outreach.profile_id == profile_id, Outreach.state == "queued", Outreach.due_at <= at
        )
        for reminder, query in ((True, late.order_by(Outreach.sent_at)), (False, fresh)):
            if not reminder:
                query = query.order_by(Outreach.due_at, Outreach.id)
            for row in db.scalars(query.limit(200).with_for_update(skip_locked=True)):
                route = reachable.get(row.route_id)
                if not route or autopilot.paused(db, route):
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
                    autopilot.letter(route.names, fields, sender, reminder=since),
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
                    "message": message,
                    "box": autopilot.mailbox_settings(box),
                    "revision": box.revision,
                }
    return None


def settle(profile_id: str, job: dict, outcome: str, at: int):
    with database.Sessions.begin() as db:
        row = db.get(Outreach, job["id"], with_for_update=True)
        if not row or row.state != "sending" or row.profile_id != profile_id:
            return
        if outcome in ("accepted", "uncertain"):
            row.state = "sent" if outcome == "accepted" or job["reminder"] else "uncertain"
            row.sent_at = row.sent_at or at
        elif outcome == "rejected":
            row.state = "bounced"
        elif outcome in ("offline", "sign_in"):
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
        _mailbox_result(db, profile_id, job["revision"], outcome, at)


def _mailbox_result(db, profile_id, revision, outcome, at):
    box = db.get(Mailbox, profile_id, with_for_update=True)
    if not box or box.revision != revision:
        return
    if outcome == "sign_in":
        box.status, box.error = "failed", "sign_in"
        ops.task(db, profile_id, "mailbox")
    elif outcome == "limited":
        box.error, box.retry_at = "limited", at + DAY
    elif outcome in ("retry", "offline"):
        box.error, box.retry_at = "unavailable", at + POLL_EVERY
    else:
        box.error = None


def send_one(profile_id: str, *, transport=deliver, at: int | None = None) -> bool:
    job = claim(profile_id, at or now())
    if not job:
        return False
    try:
        transport(job["box"], job["message"])
        outcome = "accepted"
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
        return row, autopilot.mailbox_settings(row), known


def check_mailbox(profile_id: str, *, verifier=verify) -> bool:
    found = _box(profile_id)
    if not found or found[0].status != "pending" or found[0].retry_at > now():
        return False
    row, box, known = found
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


def poll(profile_id: str, *, reader=fetch) -> int:
    found = _box(profile_id)
    if not found or found[0].status != "ok" or not found[2]:
        return 0
    row, box, known = found
    at = now()
    if (row.retry_at > at and row.error != "limited") or (row.checked_at or 0) > at - POLL_EVERY:
        return 0
    try:
        validity, cursor, batch = reader(box, row.validity, row.cursor, known)
    except Exception as exc:
        with database.Sessions.begin() as db:
            outcome = "sign_in" if isinstance(exc, SignInFailed) else "retry"
            _mailbox_result(db, profile_id, row.revision, outcome, at)
        return 0
    results = []
    for raw in batch:
        try:
            results.append(read_reply(raw))
        except Exception:
            # One malformed message must not block the rest. Still tell the adult.
            results.append((reference(raw), "needs_you", ""))
    count = 0
    with database.Sessions.begin() as db:
        profile = db.get(Profile, profile_id)
        try:
            ops.guard(db, profile)
        except (HTTPException, AttributeError):
            return 0
        current = db.get(Mailbox, profile_id, with_for_update=True)
        if not current or current.revision != row.revision:
            return 0
        for ref, category, host in results:
            entry = db.get(Outreach, ref, with_for_update=True) if ref else None
            if entry and entry.profile_id == profile_id and entry.claimed_at:
                autopilot.note_reply(db, entry, category, host, at)
                count += 1
        current.validity, current.cursor = validity, cursor
        current.checked_at = at
        if current.retry_at <= at:
            current.error = None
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
            f"  {c['sent_ever']:>5}  requests sent in total",
            f"  {c['settled']:>5}  brokers reported done or found nothing",
            f"  {c['waiting']:>5}  waiting for an answer",
            f"  {c['queued']:>5}  queued",
            f"  {c['attention']:>5}  need you",
            "",
            f"Quick opt-outs finished: {state['guided_done']} of {state['guided_total']}",
            "",
            "Open Family Privacy to see the details."
            if c["attention"] or state["guided_done"] < state["guided_total"]
            else "Nothing needs your attention.",
            "",
        ]
    )
    try:
        transport(config, compose(sender, sender, "Family Privacy", "Your privacy summary", body))
    except Exception:
        return False
    return True


def cycle(*, replenishing=False) -> int:
    with database.Sessions() as db:
        if ops.installation(db).stopped:
            return 0
        profiles = list(db.scalars(select(Mailbox.profile_id)))
    recover(now())
    work = 0
    for pid in profiles:
        try:
            work += check_mailbox(pid)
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
