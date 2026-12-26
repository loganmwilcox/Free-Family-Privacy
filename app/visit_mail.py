"""One-use verification links for a pending, approved removal. Never a login link."""

import re
from email import policy
from email.parser import BytesParser

from fastapi import HTTPException
from sqlalchemy import select

from app import autopilot, mail, visits
from app import db as database
from app.db import now
from app.models import WebVisit


def binding(db, pid, details):
    from app.courier import VERDICTS

    box = db.get(autopilot.Mailbox, pid)
    visits.require(box and box.status == "ok" and box.validity)
    config = autopilot.mailbox_settings(box)
    visits.require(not config.get("shared_login"))
    visits.require(config["address"] == details.get("email") and config["imap"] in VERDICTS)
    return dict(revision=box.revision, validity=box.validity, cursor=box.cursor)


def assess(raw, c, address, issuer, start, end, at):
    """Only the first trusted receiver verdict, with exact domain alignment."""
    from app.courier import _plain

    links = []
    try:
        if not issuer or not 0 < len(raw) <= mail.MAX_MAIL:
            return False, []
        msg = BytesParser(policy=policy.strict).parsebytes(raw)
        parts = [msg]
        if msg.is_multipart():
            parts = list(msg.iter_parts())
            if (
                msg.get_content_type() != "multipart/alternative"
                or len(parts) != 2
                or {p.get_content_type() for p in parts} != {"text/plain", "text/html"}
            ):
                return False, []
        for part in parts:
            if (
                part.get_content_type() not in {"text/plain", "text/html"}
                or part.get_filename()
                or part.get_content_disposition() == "attachment"
                or len(part.get_content()) > 16000
            ):
                return False, []
            found = []
            if c.code_field:
                # A reviewed, single-part message only. Reject appended instructions,
                # links, quoted threads and generic login or MFA notices.
                if msg.is_multipart() or part.get_content_type() != "text/plain":
                    return False, []
                match = re.fullmatch(
                    re.escape(c.instruction) + r" ([0-9]{6})", part.get_content().rstrip("\r\n")
                )
                if not match:
                    return False, []
                links.append(match[1])
                continue
            text = " ".join(_plain(part, found).split())
            if len(found) != 1 or not c.accepts(found[0]):
                return False, []
            instruction = text.replace(found[0], "").strip()
            if (c.instruction and instruction != c.instruction) or re.search(
                r"\b(?:sign[ -]?in|log[ -]?in|password|recovery|MFA|SMS|one.time code|verification code)\b",
                instruction,
                re.I,
            ):
                return False, []
            links.extend(found)
        links = list(dict.fromkeys(links))
        if len(links) != 1:
            return False, links
        sender = mail._address(msg, "from")
        if (
            mail._address(msg, "to") != address.lower()
            or sender.rpartition("@")[2] != c.sender
            or (c.sender_address and sender != c.sender_address)
            or len(msg.get_all("Subject", [])) != 1
            or str(msg["Subject"]).casefold() != c.subject.casefold()
            or len(msg.get_all("Date", [])) != 1
            or any(
                k.lower() in {"cc", "bcc", "reply-to", "in-reply-to"}
                or k.lower().startswith(("resent-", "x-forwarded"))
                for k in msg.keys()
            )
        ):
            return False, links
        sent = msg["Date"].datetime
        if (
            not sent.tzinfo
            or not start <= sent.timestamp() < end
            or sent.timestamp() > at + 300
            or not start <= at < end
        ):
            return False, links
        verdicts = msg.get_all("Authentication-Results", [])
        if len(verdicts) != 1:
            return False, links
        value = re.sub(r"\([^()]*\)", " ", str(verdicts[0]).lower())
        provider, *clauses = value.split(";")
        if not re.fullmatch(r"(?:[a-z0-9-]+\.)*" + re.escape(issuer), provider.strip()):
            return False, links
        for clause in clauses:
            if re.match(r"\s*dmarc=pass\b", clause):
                if re.findall(r"\bheader\.from=([^\s;]+)", clause) == [c.sender]:
                    return True, links
            if re.match(r"\s*dkim=pass\b", clause):
                if re.findall(r"\bheader\.d=([^\s;]+)", clause) == [c.sender]:
                    return True, links
        return False, links
    except Exception:
        return False, []


def review(db, row, d, links):
    row.storage = None
    row.state = "mail_review"
    # A rejected token must never be retrievable, even by the renderer.
    row.transient = None
    visits.attention(db, row, d, "confirm")
    visits.save(row, d)


def receive(db, row, batch, issuer, at):
    d = visits.read(row)
    rule = visits.check(db, row, d)
    c = rule.confirmation
    queued = row.state == "queued" and d["phase"] == "confirm"
    visits.require((row.state == "pending_mail" or queued) and c)
    # poll holds the work lock. Compare the message against every overlapping
    # attempt, including those already moved to review by an earlier poll.
    results = [
        assess(raw, c, d["values"]["email"], issuer, d["admitted"], d["deadline"], at)
        for raw in batch
    ]
    if len(results) != 1 or not results[0][0]:
        review(db, row, d, [url for _, links in results for url in links][:8])
        return
    link = results[0][1][0]
    fingerprint = visits.fingerprint(c, link)
    if queued:
        if link != visits.transient(row).get("link"):
            review(db, row, d, [])
        return
    for other in db.scalars(select(WebVisit).where(WebVisit.profile_id == row.profile_id)):
        prior = visits.read(other)
        if fingerprint in prior.get("used_links", []):
            review(db, row, d, [])
            return
        if other.site == row.site or (
            other.state not in ("pending_mail", "mail_review") and prior["phase"] != "confirm"
        ):
            continue
        rule = visits.PROGRAMS.get(other.product)
        if not rule or not rule.confirmation or rule.confirmation.sender != c.sender:
            continue
        if (
            rule.digest != prior["digest"]
            or assess(
                batch[0],
                rule.confirmation,
                prior["values"]["email"],
                issuer,
                prior["admitted"],
                prior["deadline"],
                # A delivery after the older deadline may still have been
                # written in both windows. Compare the Date to both attempts.
                min(at, prior["deadline"] - 1),
            )[0]
        ):
            review(db, row, d, [link])
            return
    # Persist with the state transition, so a redelivery with a new IMAP UID
    # cannot re-arm this link after the one-use transient has been cleared.
    d["used_links"] = [*d.get("used_links", [])[-63:], fingerprint]
    visits.live(row, {"link": link})
    visits.event(db, row, d, "confirmation_received")
    row.state = "queued"
    row.until = at
    d.update(phase="confirm", step=-1)
    visits.save(row, d)


def poll(pid):
    from app import courier

    jobs = []
    at = now()
    with database.Sessions.begin() as db:
        visits.ops.lock_work(db)
        for row in db.scalars(
            select(WebVisit).where(
                WebVisit.profile_id == pid,
                WebVisit.state.in_(("pending_mail", "queued")),
                WebVisit.until <= at,
            )
        ):
            d = visits.read(row)
            if row.state == "queued" and d["phase"] != "confirm":
                continue
            try:
                rule = visits.check(db, row, d)
                visits.require(rule.confirmation and at < d["deadline"])
                current = binding(db, pid, d["values"])
                visits.require(all(current[k] == d["box"][k] for k in ("revision", "validity")))
            except HTTPException:
                review(db, row, d, [])
                continue
            row.until = at + 90
            jobs.append((row.site, row.state, d, rule.confirmation))
    for site, state, d, c in sorted(jobs, key=lambda job: job[2]["deadline"]):
        box = courier._box(pid)
        if not box or box[0].revision != d["box"]["revision"]:
            continue
        try:
            client = courier._imap(box[1])
            try:
                validity, cursor, batch = courier._collect(
                    client,
                    d["box"]["validity"],
                    d["box"]["cursor"],
                    lambda header, rule=c: (
                        courier._sender_domain(header) == rule.sender
                        or courier._subject_text(header).casefold() == rule.subject.casefold()
                    ),
                    0,
                    8,
                )
            finally:
                client.logout()
        except Exception:
            # Keep the prior cursor and bounded poll lease. The next site may
            # have an earlier one-use deadline than the next courier cycle.
            continue
        with database.Sessions.begin() as db:
            visits.ops.lock_work(db)
            row = db.get(WebVisit, (pid, site))
            if not row or row.state != state or visits.read(row) != d or row.until != at + 90:
                continue
            try:
                visits.check(db, row, d)
                current = binding(db, pid, d["values"])
                visits.require(
                    validity == current["validity"] == d["box"]["validity"]
                    and current["revision"] == d["box"]["revision"]
                    and now() < d["deadline"]
                )
            except HTTPException:
                review(db, row, d, [])
                continue
            if state == "queued":
                row.until = now()
            d["box"]["cursor"] = cursor
            visits.save(row, d)
            if batch:
                receive(db, row, batch, courier.VERDICTS[box[1]["imap"]], now())
    return len(jobs)
