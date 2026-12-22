"""Bounded continuations of a receipted removal. No network or transferable session."""

import hmac
import re
import secrets
from email import policy
from email.parser import BytesParser

from fastapi import HTTPException
from sqlalchemy import select

from app import autopilot, identity
from app import operations as ops
from app.config import settings
from app.crypto import seal, unseal
from app.db import audit, now
from app.models import BrowserFollowup, Task
from app.workflows import reviewed, store

REFERENCE = r"[A-Za-z0-9_-]{16,64}"
SKEW = 300  # Seconds a sending clock may differ. The exact reference still binds the message.
MAIL = ("pending", "ready", "dispatched")


def require(ok):
    if not ok:
        raise HTTPException(409, "Check the listing, mailbox and reviewed follow-up permissions.")


def review(db, p, rule, fields, target):
    data = dict(requires_link=bool(rule.confirmation), checks=[], mailbox_revision=None)
    if target.follow_link:
        from app.courier import VERDICTS

        box = db.get(autopilot.Mailbox, p.id)
        require(
            rule.confirmation and settings.email and box and box.status == "ok" and box.validity
        )
        config = autopilot.mailbox_settings(box)
        require(config["address"] == fields.get("email") and config["imap"] in VERDICTS)
        data.update(
            mailbox_revision=box.revision,
            sender=rule.confirmation.sender,
            confirm=rule.origin + rule.confirmation.path,
            hours=rule.confirmation.hours,
        )
    if target.monitor:
        require(rule.checks and rule.checks[-1] < p.retention_days)
        data["checks"] = list(rule.checks)
    return data


def _context(t):
    return f"continuation:{t.profile_id}:{t.case_id}:{t.broker_id}:{t.id}"


def _read(t, row):
    return unseal(row.encrypted, _context(t))


def _save(db, t, row, d):
    row.active = bool(d["due"] or d["confirmation"] in MAIL or d.get("inflight"))
    row.encrypted = seal(d, _context(t))
    db.flush()


def create(db, p, t, w, scope, receipt, at):
    require(re.fullmatch(REFERENCE, receipt))
    file = store.File.load(store.find(db, p.id, t.case_id))
    row = BrowserFollowup(task_id=t.id)
    d = dict(
        parent=w.grant_id,
        owner=p.owner_id,
        policy=p.policy_version,
        workflow=scope["workflow"],
        route_version=scope["version"],
        listing=file.data["urls"][0],
        accepted=at,
        receipt=receipt,
        mailbox=scope["mailbox_revision"],
        confirmation="manual" if scope["requires_link"] else "not_required",
        deadline=0,
        due=[at + day * ops.DAY for day in scope["checks"]],
        observations=[],
        events=[["sent", at]],
    )
    if scope["follow_link"]:
        box = db.get(autopilot.Mailbox, p.id)
        d.update(confirmation="pending", deadline=at + scope["hours"] * 3600)
        if box and box.revision == d["mailbox"]:
            # A quick site can send, and the courier can pass, this message before its receipt.
            validity, cursor, admitted = scope["mail_position"]
            d.update(cursor=cursor, validity=validity, admitted=admitted, next_poll=at)
        else:
            d["confirmation"] = "stopped"
            ops.task(db, p.id, "confirm", t.broker_id, t.case_id, due=at)
    db.add(row)
    _save(db, t, row, d)


def rows(db, pid=None, active=True):
    q = select(Task, BrowserFollowup).join(BrowserFollowup)
    if pid is not None:
        q = q.where(Task.profile_id == pid)
    if active:
        q = q.where(BrowserFollowup.active)
    return db.execute(q.order_by(Task.completed_at.desc()))


def summary(db, pid):
    return [
        dict(
            task_id=t.id,
            broker_id=t.broker_id,
            active=row.active,
            **{
                k: d[k]
                for k in ("accepted", "confirmation", "deadline", "observations", "events", "due")
            },
        )
        for t, row in rows(db, pid, False)
        for d in [_read(t, row)]
    ]


def _halt(db, t, row, d, reason):
    row.handle = None
    if d["confirmation"] in MAIL:
        d["confirmation"] = "uncertain" if d["confirmation"] == "dispatched" else reason
    d.update(due=[], inflight=None)
    d["events"].append([reason, now()])
    _save(db, t, row, d)


def unlink(db, t, row, d, reason):
    """End the mail authority alone. Separately approved listing checks continue."""
    if d["confirmation"] not in MAIL:
        return
    row.handle = None
    d["confirmation"] = "uncertain" if d["confirmation"] == "dispatched" else reason
    if d.get("inflight") == "confirm":
        d.update(inflight=None, proof=None)
    at = now()
    d["events"].append([reason, at])
    ops.task(db, t.profile_id, "confirm", t.broker_id, t.case_id, due=at)
    _save(db, t, row, d)


def stop(db, bid=None, pid=None, *, mail_only=False):
    for t, row in rows(db, pid):
        d = _read(t, row)
        if bid is not None and t.broker_id != bid:
            continue
        if mail_only:
            unlink(db, t, row, d, "mailbox_changed")
        else:
            _halt(db, t, row, d, "stopped")


def _lapse(db, t, row, d, at):
    """Authority ended without an explicit stop. Say so, unless consent itself is gone."""
    kinds = ["confirm"] if d["confirmation"] in MAIL else []
    kinds += ["recheck"] if d["due"] else []
    _halt(db, t, row, d, "stopped")
    try:
        ops.guard(db, db.get(identity.Profile, t.profile_id), t.broker_id, lock=False)
    except HTTPException:
        return
    for kind in kinds:
        ops.task(db, t.profile_id, kind, t.broker_id, t.case_id, due=at)


def _mailbox(db, t, d):
    box = db.get(autopilot.Mailbox, t.profile_id)
    return bool(settings.email and box and box.status == "ok" and box.revision == d["mailbox"])


def _current(db, t, d, at):
    p = ops.guard(db, db.get(identity.Profile, t.profile_id), t.broker_id, lock=False)
    require(
        settings.builtin
        and not settings.demo
        and p.owner_id == d["owner"]
        and p.policy_version == d["policy"]
    )
    identity.require_adult(identity.identifiers(p))
    rule = reviewed.current(t.broker_id, at)
    require(isinstance(rule, reviewed.Workflow) and rule.digest == d["workflow"])
    from app.browser_tasks import executor_destinations

    require(
        any(
            s["broker_id"] == t.broker_id
            and s["purpose"] == "removal"
            and s["scope"] == [t.broker_id]
            and s["version"] == d["route_version"]
            and s["destination"] == rule.origin + rule.open
            for s in executor_destinations()
        )
    )
    file = store.File.load(store.find(db, t.profile_id, t.case_id))
    require(
        file.case.broker_id == t.broker_id
        and file.data["urls"] == [d["listing"]]
        and not file.data.get("cleared")
        and file.case.progress not in ("manual", "dismissed", "drafted", "review")
    )
    return rule


def expire(db, at):
    for t, row in rows(db):
        d = _read(t, row)
        try:
            _current(db, t, d, at)
        except HTTPException:
            _lapse(db, t, row, d, at)
            continue
        if d["confirmation"] in MAIL and not _mailbox(db, t, d):
            unlink(db, t, row, d, "mailbox_changed")
        if d.get("inflight") and d["lease"] <= at:
            _finish(db, t, row, d, "unknown", at)
        if d["confirmation"] in ("pending", "ready") and d["deadline"] <= at:
            row.handle = None
            d["confirmation"] = "expired"
            d["events"].append(["expired", at])
            ops.task(db, t.profile_id, "confirm", t.broker_id, t.case_id, due=at)
            _save(db, t, row, d)


def _parse(raw, rule, d, address, issuer, at):
    # Only the exact reviewed plain-text message shape. No MIME traversal.
    if not issuer or len(raw) > 8192:
        return None
    try:
        msg = BytesParser(policy=policy.strict).parsebytes(raw)
        c = rule.confirmation
        expected = {"from": c.sender, "to": address, "subject": "Confirm removal " + d["receipt"]}
        if any(len(msg.get_all(k, [])) != 1 or str(msg[k]) != v for k, v in expected.items()):
            return None
        if any(
            k.lower().startswith(("resent-", "x-forwarded"))
            or k.lower()
            in {"cc", "bcc", "reply-to", "in-reply-to", "references", "content-disposition"}
            for k in msg.keys()
        ):
            return None
        if (
            msg.get_content_type() != "text/plain"
            or msg.is_multipart()
            or len(msg.get_all("Date", [])) != 1
        ):
            return None
        sent = msg["Date"].datetime
        earliest = d.get("admitted", d["accepted"]) - SKEW
        if not sent.tzinfo or not earliest <= sent.timestamp() <= at + SKEW or at >= d["deadline"]:
            return None
        auth = msg.get_all("Authentication-Results", [])
        domain = c.sender.split("@")[1]
        if len(auth) != 1 or not re.fullmatch(
            re.escape(issuer) + r";\s*dmarc=pass\s+header\.from=" + re.escape(domain), str(auth[0])
        ):
            return None
        link = msg.get_content().strip()
        if re.fullmatch(
            re.escape(rule.origin + c.path + "?token=") + r"[A-Za-z0-9_-]{24,128}", link
        ):
            return link
    except Exception:
        return None


def ingest(db, pid, revision, raw, at):
    from app.courier import VERDICTS

    ops.lock_work(db)
    box = db.get(autopilot.Mailbox, pid)
    if not box or box.revision != revision:
        return False
    config = autopilot.mailbox_settings(box)
    matches = []
    fingerprints = set()
    for t, row in rows(db, pid, False):
        d = _read(t, row)
        fingerprints.add(d.get("fingerprint"))
        if (
            not row.active
            or d["mailbox"] != revision
            or d["confirmation"] not in ("pending", "ready")
        ):
            continue
        try:
            require(_mailbox(db, t, d))
            rule = _current(db, t, d, at)
        except HTTPException:
            continue
        link = _parse(raw, rule, d, config["address"], VERDICTS.get(config["imap"]), at)
        if link:
            matches.append((t, row, d, link))
    if len(matches) != 1:
        return False
    t, row, d, link = matches[0]
    fingerprint = hmac.digest(settings.key, b"removal-link\0" + link.encode(), "sha256").hex()
    if fingerprint in fingerprints:
        return False
    if d["confirmation"] == "ready":
        # Never choose between two different links. Preserve separately approved checks.
        row.handle = None
        d["confirmation"] = "ambiguous"
        d["events"].append(["ambiguous", at])
        ops.task(db, t.profile_id, "confirm", t.broker_id, t.case_id, due=at)
        _save(db, t, row, d)
        return False
    row.handle = seal(link, _context(t) + ":" + fingerprint)
    d.update(confirmation="ready", fingerprint=fingerprint)
    _save(db, t, row, d)
    audit(db, None, pid, "browser.link_matched", t.id)
    return True


def admit(db, *, parent=None):
    """Private worker only. No argument can supply a link or an observation URL."""
    ops.lock_work(db)
    at = now()
    expire(db, at)
    for t, row in rows(db):
        d = _read(t, row)
        if d.get("inflight") or (parent and d["parent"] != parent):
            continue
        if d["confirmation"] == "ready":
            action = "confirm"
            url = unseal(row.handle, _context(t) + ":" + d["fingerprint"])
            row.handle = None
            d["confirmation"] = "dispatched"
        elif d["due"] and d["due"][0] <= at:
            action = "observe"
            url = d["listing"]
            d["due"] = [v for v in d["due"] if v > at]
        else:
            continue
        rule = _current(db, t, d, at)
        proof = secrets.token_urlsafe(32)
        d.update(inflight=action, proof=proof, lease=at + 180)
        _save(db, t, row, d)
        audit(db, None, t.profile_id, "browser." + action + "_intent", t.id)
        return dict(
            action=action,
            url=url,
            reference=d["receipt"],
            proof=proof,
            task_id=t.id,
            workflow=rule.model_dump(mode="json"),
        )


def _finish(db, t, row, d, result, at):
    if d["inflight"] == "confirm":
        d["confirmation"] = "completed" if result == "confirmed" else "uncertain"
        event = "confirmation_" + d["confirmation"]
        if result != "confirmed":
            ops.task(db, t.profile_id, "confirm", t.broker_id, t.case_id, due=at)
    else:
        history = d["observations"]
        event = result
        if result == "absent":
            event = "absent_once"
            if history and history[-1][1] == "absent" and at - history[-1][0] >= 2 * ops.DAY:
                event = "sustained_absence"
        elif (
            result == "visible"
            and next((r for _, r in reversed(history) if r in ("absent", "visible")), None)
            == "absent"
        ):
            event = "found_again"
            ops.task(db, t.profile_id, "recheck", t.broker_id, t.case_id, due=at)
        elif not d["due"] and result != "absent":
            # The last approved check settled nothing. No further visit is scheduled.
            ops.task(db, t.profile_id, "recheck", t.broker_id, t.case_id, due=at)
        history.append([at, result])
    d["events"].append([event, at])
    d.update(inflight=None, proof=None)
    audit(db, None, t.profile_id, "browser." + event, t.id)
    _save(db, t, row, d)


def recheck(db, job):
    """Recheck a committed visit just before releasing its one network request."""
    ops.lock_work(db)
    t, row = db.get(Task, job["task_id"]), db.get(BrowserFollowup, job["task_id"])
    require(t and row and row.active)
    at = now()
    d = _read(t, row)
    require(
        d.get("inflight") == job["action"]
        and d["lease"] > at
        and secrets.compare_digest(d["proof"], job["proof"])
    )
    _current(db, t, d, at)
    if job["action"] == "confirm":
        require(_mailbox(db, t, d) and d["deadline"] > at)


def record(db, task_id, proof, result):
    ops.lock_work(db)
    t, row = db.get(Task, task_id), db.get(BrowserFollowup, task_id)
    require(t and row and row.active)
    at = now()
    d = _read(t, row)
    require(d.get("inflight") and d["lease"] > at and secrets.compare_digest(d["proof"], proof))
    require(
        result
        in (
            {"confirmed", "unknown"}
            if d["inflight"] == "confirm"
            else {"visible", "absent", "blocked", "unknown"}
        )
    )
    _finish(db, t, row, d, result, at)
