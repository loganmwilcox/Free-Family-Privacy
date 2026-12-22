"""One-use verification links for a pending, approved removal. Never a login link."""

import hashlib
import re
from email import policy
from email.parser import BytesParser
from urllib.parse import urlsplit

from fastapi import HTTPException
from sqlalchemy import select

from app import autopilot, mail, visits
from app import db as database
from app.db import now
from app.models import WebVisit
from app.workflows.web import allowed


def binding(db, pid, details):
    from app.courier import VERDICTS

    box = db.get(autopilot.Mailbox, pid)
    visits.require(box and box.status == "ok" and box.validity)
    config = autopilot.mailbox_settings(box)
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
        _plain(msg, links)
        links = list(
            dict.fromkeys(link for link in links if allowed(link, [urlsplit(link).hostname]))
        )[:8]
        if len(links) != 1 or not c.accepts(links[0]):
            return False, links
        if (
            mail._address(msg, "to") != address.lower()
            or mail._address(msg, "from").rpartition("@")[2] != c.sender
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
        if not sent.tzinfo or not start <= sent.timestamp() <= at + 300 or not start <= at < end:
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
    visits.live(row, {"links": links})
    visits.attention(db, row, d, "confirm")
    visits.save(row, d)


def receive(db, row, batch, issuer, at):
    d = visits.read(row)
    rule = visits.check(db, row, d)
    c = rule.confirmation
    visits.require(row.state == "pending_mail" and c)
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
    fingerprint = hashlib.sha256(link.encode()).hexdigest()
    for other in db.scalars(select(WebVisit).where(WebVisit.profile_id == row.profile_id)):
        prior = visits.read(other)
        if fingerprint in prior.get("used_links", []):
            review(db, row, d, [])
            return
        if other.site == row.site or other.state not in ("pending_mail", "mail_review"):
            continue
        rule = visits.PROGRAMS.get(other.site)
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
                at,
            )[0]
        ):
            review(db, row, d, [link])
            return
    # Persist with the state transition, so a redelivery with a new IMAP UID
    # cannot re-arm this link after the one-use transient has been cleared.
    d["used_links"] = [*d.get("used_links", [])[-63:], fingerprint]
    visits.live(row, {"link": link})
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
                WebVisit.profile_id == pid, WebVisit.state == "pending_mail", WebVisit.until <= at
            )
        ):
            d = visits.read(row)
            try:
                rule = visits.check(db, row, d)
                visits.require(rule.confirmation and at < d["deadline"])
                current = binding(db, pid, d["values"])
                visits.require(current["revision"] == d["box"]["revision"])
            except HTTPException:
                review(db, row, d, [])
                continue
            row.until = at + 90
            jobs.append((row.site, d, rule.confirmation))
    for site, d, c in jobs:
        box = courier._box(pid)
        if not box or box[0].revision != d["box"]["revision"]:
            continue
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
        with database.Sessions.begin() as db:
            visits.ops.lock_work(db)
            row = db.get(WebVisit, (pid, site))
            if not row or row.state != "pending_mail" or visits.read(row) != d:
                continue
            if validity != d["box"]["validity"]:
                review(db, row, d, [])
                continue
            d["box"]["cursor"] = cursor
            visits.save(row, d)
            if batch:
                receive(db, row, batch, courier.VERDICTS[box[1]["imap"]], now())
    return len(jobs)
