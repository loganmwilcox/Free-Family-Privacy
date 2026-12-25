"""Autopilot delivery. The only process that needs an internet route.

It talks to one IMAP and one SMTP host per adult, plus an AI or alert service if
that adult turned one on. Broker recipients come from the shipped route book. Replies
are untrusted text: they become a category and a short sealed summary, and can never
add a recipient, a field or a request.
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
from email.utils import format_datetime, formataddr, parsedate_to_datetime
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import HTTPException
from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import aliased

from app import ai, autopilot, mail, notify, routes
from app import db as database
from app import operations as ops
from app.ai import AIConfig
from app.autopilot import Grant, Mailbox, Outreach
from app.config import settings
from app.crypto import seal, unseal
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
    r"\b(?:privacy (?:request|rights|team|office|inquiry|center|ticket)|(?:your|data) request|"
    r"opt(?:ing|ed)?[ -]?out|delet\w+|remov\w+|suppress\w+|ccpa|cpra|gdpr|dsar|"
    r"verif\w+|confirm\w* your|data subject|personal (?:information|data))\b",
    re.I,
)
EXPIRY_PATTERN = re.compile(
    r"\b(?:within|expires?\s+in|valid\s+for)\s+(\d{1,3})\s*(hours?|days?)\b", re.I
)
URL_PATTERN = re.compile(r"https://[A-Za-z0-9._~:/?#\[\]@!$&'()*+,;=%-]{8,400}")
# A link in a reply is offered to the adult only on the broker's own domains or here.
PORTAL_HOSTS = (
    "onetrust.com",
    "datagrail.io",
    "trustarc.com",
    "transcend.io",
    "ketch.com",
    "securiti.ai",
    "osano.com",
)
# Whose Authentication-Results header to believe, by IMAP host.
VERDICTS = {
    "imap.gmail.com": "google.com",
    "imap.mail.me.com": "icloud.com",
    "imap.mail.yahoo.com": "yahoo.com",
    "imap.aol.com": "yahoo.com",
    "imap.fastmail.com": "messagingengine.com",
    "imap.zoho.com": "zohomail.com",
}
AI_BUDGET = 4 * 60  # Seconds per check. The rest of the batch uses the local rules.
SPAM_LOOKBACK = 60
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
        if box.get("client"):
            from app import outlook

            sasl = outlook.sasl(box)
            client.ehlo()
            client.auth("XOAUTH2", lambda challenge=None: sasl if challenge is None else "")
        else:
            client.login(box.get("shared_login", box["address"]), box["password"])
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
        content = message.as_bytes(policy=policy.SMTP)
        try:
            code, text = client.data(content)
        except smtplib.SMTPDataError as exc:
            # The server declined the DATA command itself. No content was transferred.
            code, text = exc.smtp_code, exc.smtp_error
            if not 400 <= code < 600:
                raise NotSent from exc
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
    """Visible text and raw link targets. Nothing is rendered or fetched."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts, self.hidden, self.links = [], 0, []

    def handle_starttag(self, tag, attrs):
        if tag == "a" and not self.hidden and len(self.links) < 100:
            self.links += [v for k, v in attrs if k == "href" and v and len(v) <= 512]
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
_PARTIAL = re.compile(
    r"\b(?:partial(?:ly)?|in part|only (?:one|some|the first)|except for|but not)\b"
    r"|\b(?:different|wrong|unrelated) (?:product|brand|person|profile|record|listing)\b"
    r"|\b(?:still (?:need|require)|not all|remaining (?:products|listings|profiles))\b"
    r"|\b(?:other|remaining|additional|another|second|some)\b[^.!?]{0,60}"
    r"\b(?:remain|still|separate|pending|unaffected|cannot|not)\w*\b"
    r"|\b(?:still visible|not removed|not deleted|not suppressed)\b",
    re.I,
)


def _affirmed(pattern, text: str) -> bool:
    return any(
        not re.search(_PENDING, text[max(0, m.start() - 90) : m.start()], re.I)
        for m in pattern.finditer(text)
    )


def _partial(text: str) -> bool:
    if re.search(r"\bpartially (?:removed|deleted|suppressed|fulfilled)\b", text, re.I):
        return True
    return _affirmed(_DONE, text) and bool(_PARTIAL.search(text) or _affirmed(_DENIED, text))


def triage(text: str) -> str:
    """Cautious order: ask the adult before believing an outcome."""
    finished = _affirmed(_DONE, text)
    if _partial(text):
        return "needs_you"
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


def _plain(msg, links: list | None = None) -> str:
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
    reader = _Text()
    reader.feed("\n".join(markup))
    if links is not None:
        links += URL_PATTERN.findall("\n".join(plain))[:100] + reader.links
    if any(p.strip() for p in plain):
        return "\n".join(plain)
    return "".join(reader.parts)


def _references(msg):
    fields = []
    for name in ("subject", "in-reply-to", "references"):
        values = msg.get_all(name, [])
        if len(values) > 1 or any(getattr(v, "defects", ()) for v in values):
            return None
        fields.extend(map(str, values))
    text = " ".join(fields)
    if len(text) > 8000 or re.search(r"\[FP-|<fp\.", REFERENCE.sub("", text), re.I):
        return None
    return set(REFERENCE.findall(text))


def reference(raw: bytes) -> str | None:
    """Exactly one of our random references, or nothing."""
    try:
        found = _references(BytesParser(policy=policy.default).parsebytes(raw, headersonly=True))
        return next(iter(found)) if found and len(found) == 1 else None
    except Exception:
        return None


# Explicitly reviewed (provider verdict, sender, reporting MTA) identities.
# No live DSN issuer has yet been qualified. A matching domain alone is insufficient.
DELIVERY_SERVICES: set[tuple[str, str, str]] = set()


def failed_recipient(msg, host, verdict):
    """RFC 3464. Only the receiving provider can release a delivery hold."""
    if (
        not verdict
        or not _under(host, verdict)
        or not authenticated(msg, host, verdict)
        or msg.get_content_type() != "multipart/report"
        or msg.get_param("report-type") != "delivery-status"
        or msg.defects
    ):
        return
    reports = [
        part for part in msg.iter_parts() if part.get_content_type() == "message/delivery-status"
    ]
    if len(reports) != 1 or reports[0].defects:
        return
    parts = reports[0].get_payload()
    if not isinstance(parts, list) or len(parts) != 2:
        return
    header, recipient = parts
    if (
        header.defects
        or recipient.defects
        or len(header.get_all("Reporting-MTA", [])) != 1
        or any(
            header.get(name)
            for name in ("Final-Recipient", "Original-Recipient", "Action", "Status")
        )
        or recipient.get_all("Action") != ["failed"]
        or len(recipient.get_all("Status", [])) != 1
        or not re.fullmatch(r"5\.[0-9]{1,3}\.[0-9]{1,3}", str(recipient["Status"]))
    ):
        return
    final = recipient.get_all("Final-Recipient", [])
    if len(final) != 1 or recipient.get_all("Original-Recipient", final) != final:
        return
    match = re.fullmatch(r"rfc822;[ \t]*([^;\s]+@[^;\s]+)", str(final[0]), re.I)
    if match:
        service = (verdict, mail._address(msg, "from"), str(header["Reporting-MTA"]).lower())
        return match[1].lower(), service in DELIVERY_SERVICES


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


def _under(host: str, domain: str) -> bool:
    return bool(domain) and (host == domain or host.endswith("." + domain))


def _domain_match(host: str, active_domains: dict[str, str] | None) -> str | None:
    found = {ref for domain, ref in (active_domains or {}).items() if _under(host, domain)}
    return found.pop() if len(found) == 1 else None


def authenticated(msg, host: str, verdict: str | None) -> bool:
    """Did the adult's own provider confirm the sending domain? Anyone can type a From line."""
    if not host or not verdict:
        return False
    verdicts = msg.get_all("Authentication-Results", [])
    if len(verdicts) != 1:
        return False
    text = re.sub(r"\([^()]*\)", " ", str(verdicts[0])).lower()
    issuer, _, results = text.partition(";")
    if not re.fullmatch(r"(?:[a-z0-9-]+\.)*" + re.escape(verdict), issuer.strip()):
        return False
    for result in results.split(";"):
        if re.match(r"\s*dmarc=pass\b", result):
            if re.findall(r"\bheader\.from=([^\s;]+)", result) == [host]:
                return True
        if re.match(r"\s*dkim=pass\b", result):
            domains = re.findall(r"\bheader\.d=([^\s;]+)", result)
            identities = re.findall(r"\bheader\.i=[^\s;@]*@([^\s;@]+)", result)
            if (domains or identities) == [host]:
                return True
    return False


def _extract_expiry_hours(text: str) -> int | None:
    """Only a deadline for the adult. "We will respond within 45 days" is not one."""
    for sentence in re.split(r"(?<=[.!?])\s+", text):
        match = EXPIRY_PATTERN.search(sentence)
        if not match or not re.search(
            r"\b(?:link|confirm|verif|click|expire|code)", sentence, re.I
        ):
            continue
        if re.search(r"\bwe(?:'ll| will| aim| have| must)\b", sentence, re.I):
            continue
        hours = int(match[1]) * (24 if match[2].lower().startswith("day") else 1)
        if 1 <= hours <= 720:
            return hours
    return None


def _trusted_link(links: list[str], domains: set[str]) -> str | None:
    """The likeliest confirmation or request link on a host we can vouch for."""
    ranked = []
    for position, link in enumerate(links):
        safe = ai._safe_https_url(link.rstrip(".,);]>'\""))
        if not safe:
            continue
        parts = urlsplit(safe)
        host = parts.hostname or ""
        if not any(_under(host, d) for d in (*domains, *PORTAL_HOSTS)):
            continue
        rest = (host + parts.path + "?" + parts.query).lower()
        if re.search(r"unsubscribe|polic(?:y|ies)|/terms|notice|preferences", rest):
            continue
        if re.search(r"confirm|verif|validat", rest):
            ranked.append((0, position, safe))
        elif re.search(r"opt-?out|dsar|request|remov|delet|suppress|webform|privacy", rest):
            ranked.append((1, position, safe))
    return min(ranked)[2] if ranked else None


def _sent_at(msg, at: int) -> int:
    """A deadline runs from when the broker wrote, not from when we happened to look."""
    try:
        written = int(parsedate_to_datetime(str(msg["date"])).timestamp())
    except (TypeError, ValueError, OverflowError):
        return at
    return written if at - 30 * DAY <= written <= at else at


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
    known: set[str] | None = None,
    broker_domains: dict[str, set[str]] | None = None,
    verdict: str | None = None,
    ai_config: dict | None = None,
    vault_fields: list[dict] | None = None,
    sender: str | None = None,
    ai_invoker=ai.call_provider,
) -> dict:
    """Correlate and classify one reply. A model sees text only after correlation."""
    if raw.lower().count(b"\ncontent-type:") > 25:
        raise ValueError("Too many parts")
    msg = BytesParser(policy=policy.default).parsebytes(raw)
    host = mail._address(msg, "from").rpartition("@")[2].lower()[:253]
    ref = reference(raw)
    result = {
        "ref": ref,
        "category": "acknowledged",
        "host": host,
        "summary": "",
        "action_type": "none",
        "portal_url": None,
        "expires_at": None,
        "ai_used": False,
    }
    if sender and not sole_recipient(msg, sender):
        return result | {"ref": None}
    refs = _references(msg)
    if refs is None or len(refs) > 1:
        return result | {"ref": None}
    if _bounce(msg):
        found = refs | set(REFERENCE.findall(raw.decode("ascii", "replace")))
        destination = failed_recipient(msg, host, verdict)
        if not destination or len(found) != 1 or (known is not None and not found <= known):
            return result | {"ref": None}
        return result | {
            "ref": found.pop(),
            "category": "bounced",
            "failed_recipient": destination[0],
            "reviewed_service": destination[1],
            "summary": "The broker's address did not accept the message.",
        }
    if (
        not ref
        and active_domains
        and PRIVACY_SUBJECT.search(_subject_text(raw))
        and authenticated(msg, host, verdict)
    ):
        ref = _domain_match(host, active_domains)
    if known is not None and ref not in known:
        # Not about a request. Read no further and share nothing.
        return result | {"ref": None}
    links: list[str] = []
    clean_body = visible(_plain(msg, links))
    ticket_pattern = re.compile(
        r"\b(?:ticket|case|request)\s*(?:id|number|no\.?)?\s*[#:]\s*([A-Z0-9][A-Z0-9-]{2,39})\b",
        re.I | re.ASCII,
    )
    tickets = {
        item.upper()
        for item in ticket_pattern.findall(_subject_text(raw) + "\n" + clean_body[:4096])
        if any(ch.isdigit() for ch in item)
    }
    if len(tickets) == 1:
        result["ticket"] = tickets.pop()
    # Never pass a support identifier to a model. Ticket text cannot authorize
    # a different recipient, select a case or close a dispute.
    clean_body = ticket_pattern.sub("ticket [redacted]", clean_body)
    category = triage(clean_body)
    summary = _summarize_visible(clean_body)
    hours = _extract_expiry_hours(clean_body)
    action, used = None, False
    if len(tickets) > 1:
        category, action = "needs_you", "scope_review"
    elif _partial(clean_body):
        action = "partial"
    elif ai_config:
        analyzed = ai.analyze_reply(ai_config, clean_body, vault_fields, sender, invoker=ai_invoker)
        if analyzed:
            used, summary = True, analyzed.summary or summary
            # Text in a reply can steer a model. It may raise a question, never dismiss one.
            asks = category in autopilot.ATTENTION
            if analyzed.category in autopilot.ATTENTION or (
                not asks and analyzed.category == category
            ):
                category = analyzed.category
                action = analyzed.action_type
            hours = hours or analyzed.expires_hours
    link = None
    if category in autopilot.ATTENTION:
        link = _trusted_link(links, (broker_domains or {}).get(ref, set()))
    if category != "needs_you":
        hours = None
    if not action or action == "none":
        action = _infer_action_type(category, clean_body, link)
    return result | {
        "ref": ref,
        "category": category,
        "summary": summary,
        "action_type": action,
        "portal_url": link,
        "expires_at": _sent_at(msg, now()) + hours * 3600 if hours else None,
        "ai_used": used,
    }


def _imap(box: dict):
    client = mail.PublicIMAP(box["imap"], 993, ssl_context=ssl.create_default_context(), timeout=20)
    try:
        if box.get("client"):
            from app import outlook

            sasl = outlook.sasl(box).encode()
            client.authenticate("XOAUTH2", lambda challenge: b"" if challenge else sasl)
        else:
            client.login(box.get("shared_login", box["address"]), box["password"])
    except client.error as exc:
        client.shutdown()
        if BUSY.search(str(exc)):
            raise OSError("Mailbox busy") from exc
        raise SignInFailed from exc
    except Exception:
        client.shutdown()
        raise
    if client.select("INBOX", readonly=True)[0] != "OK":
        client.shutdown()
        raise OSError("Inbox unavailable")
    return client


def _status(client) -> tuple[int, int]:
    values = []
    for code in ("UIDVALIDITY", "UIDNEXT"):
        _, data = client.response(code)
        values.append(int(data[0]) if data and data[0] else 0)
    return values[0], values[1]


class ConnectionCheckFailed(Exception):
    """Local stage only. Provider errors may contain private details."""


def verify(box: dict) -> tuple[int, int]:
    """Check both servers. Start reading only from mail that arrives after today."""
    stage = "smtp"
    try:
        _session(box).quit()
        stage = "imap"
        client = _imap(box)
        try:
            validity, following = _status(client)
            if validity <= 0 or following <= 0:
                raise ConnectionCheckFailed("cursor")
            return validity, max(0, following - 1)
        finally:
            client.logout()
    except (SignInFailed, ConnectionCheckFailed):
        raise
    except Exception:
        raise ConnectionCheckFailed(stage) from None


def _header_matches(header: bytes, known: set[str], active_domains: dict[str, str] | None) -> bool:
    if re.search(rb"^from:.*(?:mailer-daemon|postmaster)@", header, re.I | re.M):
        return True
    padded = header + b"\r\n\r\n"
    if reference(padded) in known:
        return True
    return bool(
        _domain_match(_sender_domain(padded), active_domains)
        and PRIVACY_SUBJECT.search(_subject_text(padded))
    )


def sole_recipient(msg, address):
    return mail._address(msg, "to") == address.lower() and not any(
        k.lower() in ("cc", "bcc") or k.lower().startswith(("resent-", "x-forwarded"))
        for k in msg.keys()
    )


def _alias_matches(raw, box, known):
    try:
        msg = BytesParser(policy=policy.default).parsebytes(raw, headersonly=True)
        return sole_recipient(msg, box["address"]) and reference(raw) in known
    except Exception:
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
        if name.upper() == "INBOX" or re.search(r'["\\\r\n]', name):
            continue
        if "\\junk" in flags or name.lower() in {f.lower() for f in SPAM_FOLDERS}:
            return name
    return None


def _collect(client, validity, cursor: int, matches, lookback: int, limit: int):
    """New messages in the selected folder: headers first, then matching bodies."""
    current, following = _status(client)
    if validity != current:
        # First look, or the provider renumbered the folder. Look back once.
        validity, cursor = current, max(0, following - 1 - lookback)
    if following and following <= cursor + 1:
        return validity, cursor, []
    end = cursor + MAX_HEADERS
    if following:
        end = min(end, following - 1)
    status, rows = client.uid(
        "fetch",
        f"{cursor + 1}:{end}",
        "(UID BODY.PEEK[HEADER.FIELDS (FROM TO CC SUBJECT IN-REPLY-TO REFERENCES)])",
    )
    if status != "OK":
        raise OSError("Mailbox read failed")
    seen, wanted = cursor, []
    for row in rows or []:
        if not isinstance(row, tuple) or not (uid_m := re.search(rb"UID (\d+)", row[0])):
            continue
        key, header = int(uid_m[1]), row[1][: mail.MAX_HEADER]
        if not cursor < key <= end:
            continue
        seen = max(seen, key)
        if matches(header):
            wanted.append(key)
    wanted.sort()
    # UIDs have gaps, so an empty range still moves forward. Resume after a full batch.
    reached = end if following else seen
    if len(wanted) > limit:
        reached = wanted[limit] - 1
    return validity, reached, [raw for key in wanted[:limit] if (raw := _body(client, key))]


def _scan_spam(client, known: set[str], spam: dict, shared=None) -> list[bytes]:
    """Best effort, and by exact reference only: forged senders live in this folder."""
    try:
        folder = _spam_mailbox(client)
        if not folder or client.select(f'"{folder}"', readonly=True)[0] != "OK":
            return []
        spam["validity"], spam["cursor"], found = _collect(
            client,
            spam["validity"],
            spam["cursor"],
            lambda header: (
                _alias_matches(header, shared, known)
                if shared
                else reference(header + b"\r\n\r\n") in known
            ),
            SPAM_LOOKBACK,
            10,
        )
        return found
    except (OSError, ValueError, client.error):
        return []


def fetch(
    box: dict,
    validity: int | None,
    cursor: int,
    known: set[str],
    active_domains: dict[str, str] | None = None,
    spam: dict | None = None,
):
    """Bodies for known references, bounces, or uniquely matched broker domains.

    `spam` holds that folder's own position and is updated in place.
    """
    client = _imap(box)
    try:
        validity, reached, found = _collect(
            client,
            validity,
            cursor,
            lambda header: (
                _alias_matches(header, box, known)
                if box.get("shared_login")
                else _header_matches(header, known, active_domains)
            ),
            MAX_HEADERS,
            MAX_BODIES,
        )
        if spam is not None:
            found += _scan_spam(client, known, spam, box if box.get("shared_login") else None)
        return validity, reached, found
    finally:
        try:
            client.logout()
        except (OSError, client.error):
            pass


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
        ops.lock_work(db)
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
        if used >= autopilot.daily_cap(plan, autopilot.warm_from(grant, plan), at):
            return None
        jurisdiction = plan.get("jurisdiction", "voluntary")
        remind_after = autopilot.jurisdictions.get(jurisdiction).response_days * DAY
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
            if reminder and plan.get("pilot"):
                continue
            if not reminder:
                query = query.order_by(Outreach.due_at, Outreach.id)
            query = query.where(Outreach.route_id.in_(reachable))
            for row in db.scalars(query.with_for_update(skip_locked=True)):
                if plan.get("pilot") and (row.sent_at or row.cycle != 1):
                    continue
                route = reachable.get(row.route_id)
                if not route or autopilot.paused(db, route):
                    continue
                if not autopilot.matches_scope(row, route):
                    continue
                # Never carry an old sender's request forward under a different agent.
                original = unseal(row.encrypted, row.context)
                if reminder and original.get("mandate_id") != plan.get("mandate_id"):
                    continue
                if not reminder and ("mandate_id" in plan or "mandate_id" in original):
                    original["mandate_id"] = plan.get("mandate_id")
                    # Kept with the request, so late replies stay redacted after revocation.
                    original["agent_name"] = plan["agent"]["name"] if plan.get("agent") else None
                    row.encrypted = seal(original, row.context)
                agent = plan.get("agent")
                person = agent["name"] if agent else autopilot.full_name(fields)
                since = (
                    datetime.fromtimestamp(row.sent_at, UTC).strftime("%B %-d, %Y")
                    if reminder
                    else None
                )
                message = compose(
                    route.mailbox,
                    sender,
                    person,
                    ("Reminder: " if reminder else "") + autopilot.subject_line(row.id, agent),
                    autopilot.letter(
                        route.names,
                        fields,
                        sender,
                        reminder=since,
                        agent=agent,
                        jurisdiction=jurisdiction,
                    ),
                    None if reminder else row.id,
                )
                if autopilot.mailbox_settings(box).get("shared_login"):
                    # A provider may rewrite From to the login. Replies still need the alias.
                    message["Reply-To"] = sender
                if reminder:
                    parent = f"<fp.{row.id}@{sender.rpartition('@')[2]}>"
                    message["In-Reply-To"] = message["References"] = parent
                    row.reminded_at = at
                previous = row.state
                row.state = "sending"
                row.claimed_at = at
                grant.next_send_at = at + 45 + secrets.randbelow(180)
                return {
                    "id": row.id,
                    "reminder": reminder,
                    "previous": previous,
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
        prior = job["previous"] if job["reminder"] else "sent"
        if outcome in ("accepted", "uncertain"):
            row.state = prior if outcome == "accepted" else "uncertain"
            row.sent_at = row.sent_at or at
        elif outcome == "rejected":
            row.state = job["previous"] if job["reminder"] else "bounced"
        elif outcome in ("offline", "sign_in", "withdrawn"):
            # Nothing is wrong with the broker. Put it back untouched.
            row.state = prior if job["reminder"] else "queued"
            row.reminded_at = None
            row.claimed_at = row.sent_at
        else:
            # Includes a throttled message, so one refused broker cannot block the queue.
            row.attempts += 1
            row.claimed_at = row.sent_at
            if job["reminder"]:
                row.state, row.reminded_at = prior, None if row.attempts < MAX_ATTEMPTS else at
            else:
                row.state = "queued" if row.attempts < MAX_ATTEMPTS else "bounced"
            row.due_at = at + (DAY if outcome == "limited" else min(DAY, 900 * 4**row.attempts))
        audit(db, None, profile_id, "autopilot.delivery." + outcome, row.id)
        if outcome != "withdrawn":
            notify_sign_in = _mailbox_result(db, profile_id, job["revision"], outcome, at)
    if notify_sign_in:
        _alert_sign_in(profile_id)


def _forget_oauth(row):
    config = autopilot.mailbox_settings(row)
    if config.get("client"):
        row.encrypted = seal(
            {"address": config["address"]}, f"mailbox:{row.profile_id}:{row.revision}"
        )


def _mailbox_result(db, profile_id, revision, outcome, at) -> bool:
    box = db.get(Mailbox, profile_id, with_for_update=True)
    if not box or box.revision != revision:
        return False
    if outcome == "sign_in":
        was_failed = box.status == "failed" and box.error == "sign_in"
        box.status, box.error = "failed", "sign_in"
        _forget_oauth(box)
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
        ops.lock_work(db)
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
            or (plan.get("pilot") and (job["reminder"] or row.sent_at or row.cycle != 1))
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
            # Runs only before message data, so any failure here means nothing was sent.
            try:
                _authorize_delivery(profile_id, job)
            except Withdrawn:
                raise
            except Exception as exc:
                raise Offline from exc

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


def _broker_domains(db, profile_id: str) -> tuple[dict[str, set[str]], dict[str, str]]:
    """Hosts per request sent in the last 180 days, and hosts that point to one open request."""
    book, catalog = routes.book(), ops.inventory()[0]
    latest: dict[str, Outreach] = {}
    for row in db.scalars(
        select(Outreach)
        .where(
            Outreach.profile_id == profile_id,
            Outreach.sent_at >= now() - 180 * DAY,
        )
        .order_by(Outreach.cycle)
    ):
        latest[row.route_id] = row
    hosts: dict[str, set[str]] = {}
    owners: dict[str, set[str]] = {}
    for row in latest.values():
        if not (route := book.get(row.route_id)):
            continue
        hosts[row.id] = {route.mailbox.rpartition("@")[2].lower()} | {
            d.lower() for bid in route.brokers for d in catalog.get(bid, {}).get("domains") or ()
        }
        for host in hosts[row.id]:
            owners.setdefault(host, set()).add(row.id)
    # Settled requests count too. A late answer must not land on a sibling brand.
    waiting = {r.id for r in latest.values() if r.state in (*autopilot.WAITING, "uncertain")}
    unique = {host: next(iter(ids)) for host, ids in owners.items() if len(ids) == 1}
    return hosts, {host: ref for host, ref in unique.items() if ref in waiting}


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
        hosts, domains = _broker_domains(db, profile_id) if known else ({}, {})
        ai_row = db.get(AIConfig, profile_id)
        ai_cfg = (
            ai.runtime_config(ai_row) | {"revision": ai_row.revision}
            if ai_row and ai_row.enabled and ai_row.status == "ok"
            else None
        )
        vault_fields = identifiers(profile) if ai_cfg else None
        if ai_cfg:
            # Replies greet the agent, another adult who never opted in to a model.
            sent = [
                unseal(r.encrypted, r.context)
                for r in db.scalars(
                    select(Outreach).where(
                        Outreach.profile_id == profile_id, Outreach.claimed_at.is_not(None)
                    )
                )
            ]
            if any(r.get("mandate_id") and not r.get("agent_name") for r in sent):
                ai_cfg = None
            names = {r.get("agent_name") for r in sent}
            vault_fields += [{"kind": "agent_name", "value": n} for n in sorted(names - {None})]
        return (
            row,
            autopilot.mailbox_settings(row),
            known,
            domains,
            hosts,
            ai_cfg,
            vault_fields,
            profile.policy_version,
        )


def check_mailbox(profile_id: str, *, verifier=verify) -> bool:
    found = _box(profile_id)
    if not found or found[0].status != "pending" or found[0].retry_at > now():
        return False
    row, box, known = found[:3]
    if box.get("client") and not box.get("access"):
        return False
    try:
        validity, cursor = verifier(box)
        if known:
            # Reconnected. Replies may have arrived in between, so look back once.
            cursor = max(0, cursor - MAX_HEADERS)
        status, error = "ok", None
    except SignInFailed:
        status, error, validity, cursor = "failed", "sign_in", None, 0
    except Exception as exc:
        error = str(exc) if isinstance(exc, ConnectionCheckFailed) else "unavailable"
        if error not in ("smtp", "imap", "cursor"):
            error = "unavailable"
        # One automatic retry after a transient connection failure. Never retry credentials.
        status = "failed" if row.checked_at or error == "cursor" else "pending"
        validity, cursor = None, 0
    with database.Sessions.begin() as db:
        current = db.get(Mailbox, profile_id, with_for_update=True)
        if (
            current
            and current.revision == row.revision
            and current.status == "pending"
            and current.checked_at == row.checked_at
        ):
            current.status, current.error = status, error
            current.retry_at = now() + 120 if status == "pending" else 0
            current.validity, current.cursor, current.checked_at = validity, cursor, now()
            if status == "failed":
                _forget_oauth(current)
                ops.task(db, profile_id, "mailbox")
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
    except ai.ModelMissing:
        status, err = "failed", "model"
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


def _channel(db, profile, row: NotificationConfig) -> dict | None:
    """Everything needed to deliver, resolved now. None if it cannot work at the moment."""
    cfg = notify.read_config(row)
    if cfg["provider"] == "email":
        box = db.get(Mailbox, profile.id)
        to = notify.approved_email(profile, cfg)
        if not box or box.status != "ok" or box.retry_at > now() or not to:
            return None
        cfg |= {"to": to, "box": autopilot.mailbox_settings(box), "mailbox_revision": box.revision}
    return cfg


def _push(
    profile_id, revision, cfg, title, message, *, urgent=False, test=False, poster, transport
) -> bool:
    def authorize():
        # Refresh authorization after slow handshakes, including before SMTP DATA.
        with database.Sessions() as db:
            profile, row = db.get(Profile, profile_id), db.get(NotificationConfig, profile_id)
            if (
                not settings.email
                or settings.demo
                or not profile
                or not row
                or not row.enabled
                or row.revision != revision
                or row.status != ("pending" if test else "ok")
                or (not test and not urgent and notify.quiet(cfg, now()))
            ):
                raise Withdrawn
            ops.guard(db, profile, lock=False)
            if cfg["provider"] == "email":
                current = _channel(db, profile, row)
                if (
                    not current
                    or current["to"] != cfg["to"]
                    or current["mailbox_revision"] != cfg["mailbox_revision"]
                ):
                    raise Withdrawn

    try:
        authorize()
        if cfg["provider"] == "email":
            sender = cfg["box"]["address"]
            message = compose(cfg["to"], sender, "Family Privacy", title, message)
            if transport is deliver:
                transport(cfg["box"], message, authorize=authorize)
            else:
                transport(cfg["box"], message)
        else:

            def post(url, data, headers):
                if poster is notify._post_public:
                    poster(url, data, headers, authorize=authorize)
                else:
                    poster(url, data, headers)

            notify.send_alert(cfg, title, message, urgent=urgent, poster=post)
        return True
    except Exception:
        return False


def check_notifications(profile_id: str, *, poster=notify._post_public, transport=deliver) -> bool:
    """Send a zero-PII test alert for newly configured alerts."""
    with database.Sessions() as db:
        profile, row = db.get(Profile, profile_id), db.get(NotificationConfig, profile_id)
        if not profile or not row or not row.enabled or row.status != "pending":
            return False
        try:
            ops.guard(db, profile, lock=False)
        except HTTPException:
            return False
        cfg, revision = _channel(db, profile, row), row.revision
    if not cfg:
        return False
    sent = _push(
        profile_id,
        revision,
        cfg,
        "Family Privacy: Alerts are on",
        "Your test alert arrived. Open Family Privacy to review your preferences.",
        test=True,
        poster=poster,
        transport=transport,
    )
    with database.Sessions.begin() as db:
        current = db.get(NotificationConfig, profile_id, with_for_update=True)
        if current and current.revision == revision:
            current.status, current.error = ("ok", None) if sent else ("failed", "unavailable")
            audit(db, None, profile_id, "notifications." + current.status)
    return True


def _alert_sign_in(profile_id: str, *, poster=notify._post_public) -> bool:
    """Remember the failed connection if quiet hours or rate limiting defer the alert."""
    with database.Sessions.begin() as db:
        row = db.get(NotificationConfig, profile_id, with_for_update=True)
        box = db.get(Mailbox, profile_id)
        if (
            not box
            or box.error != "sign_in"
            or not row
            or not row.enabled
            or row.status != "ok"
            or row.provider == "email"
            or not notify.read_config(row).get("on_error", True)
        ):
            return False
        notify.checkpoint(row, failed_connection=box.revision)
    return alert(profile_id, poster=poster)


def alert(profile_id: str, *, poster=notify._post_public, transport=deliver) -> bool:
    """One bounded delivery attempt. No network I/O under the database lock."""
    at = now()
    with database.Sessions.begin() as db:
        profile = db.get(Profile, profile_id)
        row = db.get(NotificationConfig, profile_id, with_for_update=True)
        if not profile or not row or not row.enabled or row.status != "ok":
            return False
        if (row.last_sent_at or 0) > at - POLL_EVERY:
            return False
        try:
            ops.guard(db, profile, lock=False)
        except HTTPException:
            return False
        settings_now = notify.read_config(row)
        urgent = bool(row.owed and row.urgent and settings_now.get("urgent_alerts"))
        if notify.quiet(settings_now, at) and not urgent:
            return False
        failed = settings_now.get("failed_connection")
        if failed:
            box = db.get(Mailbox, profile_id)
            if not box or box.revision != failed or box.error != "sign_in":
                notify.checkpoint(row, failed_connection=None)
                row.error = None
                failed = None

        interval = notify.DIGEST_INTERVAL.get(settings_now.get("digest"))
        digest_due = interval and settings_now.get("next_digest_at", at + interval) <= at
        revision = row.revision
        if row.owed:
            kind = "replies"
            count = row.owed
            subject = "1 broker reply needs" if count == 1 else f"{count} broker replies need"
            extra = " At least one has an expiring confirmation." if row.urgent else ""
            title = "Family Privacy: Action needed"
            message = f"{subject} your attention.{extra} Open Family Privacy to review."
        elif failed:
            kind = "mailbox"
            title = "Family Privacy: Mailbox needs reconnecting"
            message = "Your email provider rejected the saved app password. Open Family Privacy to reconnect."
        elif digest_due:
            kind = "digest"
            count = notify.due_count(db, profile_id, at)
            if not count:
                notify.checkpoint(row, next_digest_at=at + interval)
                row.error = None
                return False
            subject = "1 item needs" if count == 1 else f"{count} items need"
            title = "Family Privacy: " + settings_now["digest"].title() + " digest"
            message = f"{subject} your attention. Open Family Privacy to review."
        else:
            return False
        if not (cfg := _channel(db, profile, row)):
            return False
        # Also fence two SQLite workers where SELECT FOR UPDATE is a no-op.
        claimed = db.execute(
            update(NotificationConfig)
            .where(
                NotificationConfig.profile_id == profile_id,
                NotificationConfig.revision == revision,
                NotificationConfig.last_sent_at == row.last_sent_at,
            )
            .values(last_sent_at=at)
        )
        if not claimed.rowcount:
            return False
    sent = _push(
        profile_id, revision, cfg, title, message, urgent=urgent, poster=poster, transport=transport
    )
    with database.Sessions.begin() as db:
        row = db.get(NotificationConfig, profile_id, with_for_update=True)
        if row and row.revision == revision and row.last_sent_at == at:
            row.error = None if sent else "unavailable"
            if sent:
                if kind == "replies":
                    row.owed = max(0, row.owed - count)
                    if not row.owed:
                        row.urgent = False
                elif (
                    kind == "mailbox" and notify.read_config(row).get("failed_connection") == failed
                ):
                    notify.checkpoint(row, failed_connection=None)
                elif kind == "digest":
                    notify.checkpoint(row, next_digest_at=at + interval)
            if sent or kind == "digest":
                audit(
                    db,
                    None,
                    profile_id,
                    "notifications." + kind + (".sent" if sent else ".deferred"),
                )
    return sent


def _ai_allowed(profile_id: str, revision: str, mailbox_revision: str, policy_version: int) -> bool:
    """Consent, stops and the AI switch, checked again before each message leaves."""
    with database.Sessions() as db:
        profile, row = db.get(Profile, profile_id), db.get(AIConfig, profile_id)
        mailbox = db.get(Mailbox, profile_id)
        if (
            not profile
            or not row
            or not row.enabled
            or row.revision != revision
            or row.status != "ok"
            or profile.policy_version != policy_version
            or not mailbox
            or mailbox.status != "ok"
            or mailbox.revision != mailbox_revision
        ):
            return False
        try:
            ops.guard(db, profile, lock=False)
        except HTTPException:
            return False
        return True


def poll(
    profile_id: str,
    *,
    reader=fetch,
    ai_invoker=ai.call_provider,
    poster=notify._post_public,
    transport=deliver,
) -> int:
    found = _box(profile_id)
    if not found or found[0].status != "ok" or not found[2]:
        return 0
    row, box, known, active_domains, broker_domains, ai_cfg, vault_fields, policy_version = found
    spam = {"validity": row.spam_validity, "cursor": row.spam_cursor}
    at = now()
    if (row.retry_at > at and row.error != "limited") or (row.checked_at or 0) > at - POLL_EVERY:
        return 0
    try:
        validity, cursor, batch = reader(box, row.validity, row.cursor, known, active_domains, spam)
    except Exception as exc:
        with database.Sessions.begin() as db:
            outcome = "sign_in" if isinstance(exc, SignInFailed) else "retry"
            broken = _mailbox_result(db, profile_id, row.revision, outcome, at)
        if broken:
            _alert_sign_in(profile_id, poster=poster)
        return 0

    def authorized_model(*args, **kwargs):
        if not _ai_allowed(profile_id, ai_cfg["revision"], row.revision, policy_version):
            raise Withdrawn
        return ai_invoker(*args, **kwargs)

    results = []
    verdict = VERDICTS.get(box["imap"])
    deadline = time.monotonic() + AI_BUDGET
    for raw in batch:
        if box.get("shared_login") and not _alias_matches(raw, box, known):
            continue
        ALIVE.touch()  # A slow local model is not a hung courier.
        use_ai = ai_cfg and time.monotonic() < deadline
        try:
            results.append(
                inspect_reply(
                    raw,
                    active_domains=active_domains,
                    known=known,
                    broker_domains=broker_domains,
                    verdict=verdict,
                    ai_config=ai_cfg if use_ai else None,
                    vault_fields=vault_fields,
                    sender=box["address"],
                    ai_invoker=authorized_model,
                )
            )
            if results[-1]["ai_used"]:
                results[-1]["local"] = inspect_reply(
                    raw,
                    active_domains=active_domains,
                    known=known,
                    broker_domains=broker_domains,
                    verdict=verdict,
                    sender=box["address"],
                )
        except Exception:
            # Even a parse exception must not grant access by reference alone.
            if not _alias_matches(raw, box, known):
                continue
            results.append(
                {
                    "ref": reference(raw),
                    "category": "needs_you",
                    "host": "",
                    "summary": "A broker replied in a format that needs manual review.",
                    "action_type": "more_info",
                    "portal_url": None,
                    "expires_at": None,
                    "ai_used": False,
                }
            )
    count = 0
    new_attention = 0
    urgent_expiry = 0
    with database.Sessions.begin() as db:
        profile = db.get(Profile, profile_id)
        try:
            ops.guard(db, profile)
        except (HTTPException, AttributeError):
            return 0
        current = db.get(Mailbox, profile_id, with_for_update=True)
        if (
            not current
            or current.revision != row.revision
            or current.status != "ok"
            or profile.policy_version != policy_version
        ):
            return 0
        model = db.get(AIConfig, profile_id, with_for_update=True) if ai_cfg else None
        for item in results:
            if item.get("ai_used") and (
                not model
                or not model.enabled
                or model.status != "ok"
                or model.revision != ai_cfg["revision"]
            ):
                item = item["local"]
            ref = item["ref"]
            entry = db.get(Outreach, ref, with_for_update=True) if ref else None
            if entry and entry.profile_id == profile_id and entry.claimed_at:
                if item["category"] == "bounced":
                    route = routes.book().get(entry.route_id)
                    if (
                        entry.state != "sent"
                        or entry.reminded_at is not None
                        or unseal(entry.encrypted, entry.context).get("reference_reused")
                        or not route
                        or not autopilot.matches_scope(entry, route)
                        or item.get("failed_recipient") != route.mailbox.lower()
                    ):
                        continue
                    if not item.get("reviewed_service"):
                        item.update(
                            category="needs_you",
                            action_type="scope_review",
                            summary="A delivery notice reported a failure. Check your sent mail before retrying.",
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
                    expires_at=item.get("expires_at"),
                    ai_used=bool(item.get("ai_used")),
                    ticket=item.get("ticket"),
                )
                if newly:
                    new_attention += 1
                    urgent_expiry += int((item.get("expires_at") or 0) > at)
                count += 1
        current.validity, current.cursor = validity, cursor
        current.spam_validity, current.spam_cursor = spam["validity"], spam["cursor"]
        current.checked_at = at
        if current.retry_at <= at:
            current.error = None
        alerts = db.get(NotificationConfig, profile_id, with_for_update=True)
        if new_attention and alerts and alerts.enabled:
            prefs = notify.read_config(alerts)
            if prefs.get("on_attention", True):
                alerts.owed += new_attention
            elif prefs.get("urgent_alerts"):
                alerts.owed += urgent_expiry
            if alerts.owed and urgent_expiry:
                alerts.urgent = True
    alert(profile_id, poster=poster, transport=transport)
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


def poll_removals(profile_id):
    """Independent read-only UID position for each one-use removal authorization."""
    from app import followups

    if not settings.builtin or not settings.email or settings.demo:
        return 0
    at = now()
    jobs = []
    with database.Sessions.begin() as db:
        ops.lock_work(db)
        for t, row in followups.rows(db, profile_id):
            d = followups._read(t, row)
            if d["confirmation"] != "pending" or d["deadline"] <= at or d["next_poll"] > at:
                continue
            try:
                followups.require(followups._mailbox(db, t, d))
                rule = followups._current(db, t, d, at)
            except HTTPException:
                continue
            d["next_poll"] = at + POLL_EVERY
            followups._save(db, t, row, d)
            jobs.append((t.id, d, rule.confirmation.sender))
    count = 0
    for tid, d, sender in jobs:
        found = _box(profile_id)
        if not found or found[0].revision != d["mailbox"] or found[0].status != "ok":
            continue
        client = _imap(found[1])
        try:
            validity, cursor, batch = _collect(
                client,
                d["validity"],
                d["cursor"],
                lambda header, expected=sender: (
                    _sender_domain(header + b"\r\n\r\n") == expected.split("@")[1]
                    and _subject_text(header + b"\r\n\r\n")
                    .casefold()
                    .startswith("confirm removal ")
                ),
                0,
                MAX_BODIES,
            )
        finally:
            client.logout()
        with database.Sessions.begin() as db:
            ops.lock_work(db)
            from app.models import BrowserFollowup, Task

            t, row = db.get(Task, tid), db.get(BrowserFollowup, tid)
            if not row or not row.active or followups._read(t, row) != d:
                continue
            if validity != d["validity"]:
                followups.unlink(db, t, row, d, "mailbox_changed")
                continue
            d["cursor"] = cursor
            followups._save(db, t, row, d)
            for raw in batch:
                count += followups.ingest(db, profile_id, d["mailbox"], raw, now())
    return count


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
            from app import outlook

            outlook.advance(pid)
            work += check_mailbox(pid)
            work += check_ai(pid)
            work += check_notifications(pid)
            if replenishing:
                replenish(pid)
                summarize(pid)
            from app import visit_mail

            for operation in (visit_mail.poll, send_one, poll, poll_removals, alert):
                try:
                    count = operation(pid)
                    if operation != alert:
                        work += count
                except Exception:
                    print('{"event":"courier.operation_failed"}', flush=True)
        except Exception:
            # One adult's outage must not stop another's requests. No details logged.
            print('{"event":"courier.profile_failed"}', flush=True)
    return work


def run():
    import threading

    from app.challenge import process

    settings.validate()
    threading.Thread(target=process, daemon=True).start()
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
