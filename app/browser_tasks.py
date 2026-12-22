"""Owner-selected, session-bound browser work. No network, URL input or plugin execution."""

import hashlib
import hmac
import json
import secrets
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import auth, cases, identity, routes
from app import operations as ops
from app.config import settings
from app.crypto import seal, unseal
from app.db import audit, get_db, now, uid
from app.identity import Input, Profile
from app.models import BrowserGrant, BrowserWork, Task
from app.workflows import assisted, directory, recipes, removal, store

router = APIRouter(prefix="/api/browser")
ACTIVE = ("queued", "leased", "waiting", "admitted")
LEASE = 180
PURPOSES = {
    "research": "research",
    "discovery": "manual_discovery",
    "removal": "deletion",
    "confirmation": "confirm",
}
REQUIRED = {
    "research": {"navigate", "report"},
    "discovery": {"navigate", "report", "form", "evidence"},
    "removal": {"navigate", "report", "form", "submit", "takeover"},
    "confirmation": {"navigate", "report", "verification", "takeover"},
}
OUTCOMES = {
    "research": {"reviewed"},
    "discovery": {"listing_found", "possible_match", "not_observed"},
    "removal": {"submitted", "confirmation_pending", "reported_deletion", "reported_no_record"},
    "confirmation": {"confirmed", "reported_deletion", "reported_no_record"},
}
EXCEPTIONS = {
    "form_changed",
    "missing_information",
    "human_required",
    "blocked",
    "declined",
    "unsupported",
    "retry_later",
}
AGENT = {"local", "hosted"}


class Subject(Input):
    profile_id: str = Field(max_length=36)


class Reconnect(Subject):
    grant_id: str = Field(max_length=36)
    verification: auth.Credentials | None = None


class Target(Input):
    broker_id: identity.BrokerId
    purpose: Literal["research", "discovery", "removal", "confirmation"]


class Plan(Subject):
    targets: list[Target] = Field(min_length=1, max_length=8)
    method: Literal["helper", "handoff", "local", "hosted"]
    mode: Literal["review", "supervised", "bounded"]
    audience: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]{0,47}$")
    capabilities: list[
        Literal["navigate", "form", "submit", "verification", "report", "takeover", "evidence"]
    ] = Field(max_length=7)
    minutes: int = Field(ge=1, le=15)
    attempts: int = Field(ge=1, le=3)


class Start(Plan):
    token: str = Field(pattern="^[a-f0-9]{64}$")
    acknowledged: bool
    verification: auth.Credentials | None = None


class Step(Input):
    action: Literal["claim", "field", "admit", "result"]
    grant_id: str = Field(default="", max_length=36)
    task_id: str = Field(default="", max_length=36)
    proof: str = Field(default="", max_length=64)
    destination: str = Field(default="", max_length=256)
    field: Literal["email", "listing_url"] | None = None
    outcome: str | None = Field(default=None, max_length=32)


class Manual(Step, Subject):
    pass


class Decision(Subject):
    task_id: str = Field(max_length=36)
    decision: Literal["allow", "resume", "cancel", "reconciled", "submitted"]


def require(ok, message="This task is unavailable. Review the current scope and stops."):
    if not ok:
        raise HTTPException(409, message)


def destinations():
    """Only release-pinned routes. Household handoffs are entirely owner-operated."""
    if settings.demo:
        return [
            dict(
                broker_id=key,
                destination=r.destination
                if purpose in ("removal", "confirmation")
                else "https://" + r.host + "/search",
                purpose=purpose,
                version=recipes.revision(key),
                product="public_listing",
                scope=[key],
            )
            for key, r in recipes.SITES.items()
            if r.channel == "form"
            and len(recipes.scope(key)) == 1
            and recipes.REVIEWED[key] == recipes.revision(key)
            for purpose in PURPOSES
        ]
    rows = []
    for site in routes.guided():
        key = site["id"]
        if not site["priority"] or key not in assisted.ADAPTERS:
            continue
        spec = assisted.describe(ops.broker(key))
        if spec["stale"] or spec["health"] in ("restricted", "changed"):
            continue
        base = dict(
            broker_id=key,
            destination=site["url"],
            version="owner-v1/" + spec["reviewed_on"],
            product="public_listing",
            scope=[key, *site["covers"]],
        )
        rows.append(dict(base, purpose="research"))
        if (
            spec["health"] == "archived_form"
            and "email" in spec["fields"]
            and key != "spokeo"
            and not site["covers"]
        ):
            rows.append(dict(base, purpose="removal"))
    return rows


def _scope(db, p, target, method, mode, capabilities):
    bid, purpose = target.broker_id, target.purpose
    route = next(
        (r for r in destinations() if r["broker_id"] == bid and r["purpose"] == purpose), None
    )
    require(
        route and REQUIRED[purpose].issubset(capabilities),
        "Choose a supported task and the capabilities it requires.",
    )
    for brand in route["scope"]:
        ops.guard(db, p, brand, lock=False)
    if method in {"hosted", "handoff"}:
        require(
            mode == "review" and purpose == "research",
            "External review cannot receive identity details or act for you.",
        )
    if method == "helper":
        require(mode == "supervised" and purpose in ("research", "removal"))
    if method in AGENT or method == "handoff":
        require(settings.agents, "The operator has not enabled agent access.")
    sensitive = purpose in ("removal", "confirmation")
    require(not sensitive or mode != "review")
    require(
        settings.demo or purpose == "research" or method == "helper",
        "Real automated submissions are not commissioned.",
    )
    fields = {}
    record = {}
    if sensitive:
        row = db.scalar(select(store.Case).filter_by(profile_id=p.id, broker_id=bid))
        require(
            row and row.exposure in removal.EXPOSED and row.health == "healthy",
            "Confirm your listing in Exposures before requesting removal.",
        )
        file = store.File.load(row)
        record = dict(case_id=row.id, sequence=row.sequence)
        if settings.demo:
            review = removal.proposal(p, {bid: file}, bid, identity.identifiers(p))
            require(
                review and row.progress == ("prepared" if purpose == "removal" else "submitted")
            )
            record["proposal"] = review["token"]
            if purpose == "removal":
                fields = review["fields"]
        else:
            require(
                row.progress in ("manual", "drafted")
                and file.data.get("source") == "owner"
                and file.data.get("urls")
                and not file.data.get("cleared"),
                "Check the original listing and any prior request first.",
            )
            require(
                bid not in ops.delivery_holds(db, p.id, for_browser=True),
                "Reconcile overlapping mail before a web request.",
            )
            # An observation predating a policy revision cannot authorize disclosure.
            require(
                file.data.get("observation_policy") == p.policy_version,
                "Please corroborate this listing again with your current details.",
            )
    if purpose == "discovery" or (sensitive and not settings.demo):
        emails = [
            f
            for f in identity.identifiers(p)
            if f["kind"] == "email"
            and not f.get("to_year")
            and bid in f["brokers"]
            and f["discover"]
        ]
        require(
            len(emails) == 1, "Allow one current email for discovery and this broker in Family."
        )
        if settings.demo:
            require(directory.selected_subject(emails))
        fields = {"email": emails[0]["value"]}
    return route | record | dict(
        fields=list(fields),
        confidence="high" if sensitive else "unknown",
        priority=1 if sensitive else 2,
    ), fields


def _plan(db, p, body):
    require(
        len({t.broker_id for t in body.targets}) == len(body.targets),
        "Choose one operation per site.",
    )
    meta = body.model_dump(
        include={"method", "mode", "audience", "capabilities", "attempts", "minutes"}
    )
    specs = []
    meta["excluded"] = []
    for target in body.targets:
        if not REQUIRED[target.purpose].issubset(body.capabilities):
            meta["excluded"].append(target.model_dump())
            continue
        spec, fields = _scope(db, p, target, body.method, body.mode, body.capabilities)
        specs.append(spec | {"disclosure": fields})
    require(
        specs, "No task matches those capabilities. Check the client or choose another operation."
    )
    meta["purposes"] = sorted({spec["purpose"] for spec in specs})
    scope = meta | dict(owner=p.owner_id, policy=p.policy_version, profile=p.id, targets=specs)
    raw = json.dumps(scope, sort_keys=True, separators=(",", ":")).encode()
    return meta, specs, hmac.digest(settings.key, b"browser-preview-v1\0" + raw, "sha256").hex()


def _context(g):
    return f"browser:{g.profile_id}:{g.id}:{g.session_id}:{g.digest}:{g.expires}"


def _binding(t, w):
    return f"work:{t.profile_id}:{t.id}:{t.broker_id}:{t.case_id}:{t.kind}:{w.grant_id}:{w.state}:{w.lease_until}"


def _read(t, w):
    return unseal(w.encrypted, _binding(t, w))


def _save(db, t, w, d, state, until=0):
    if state not in ("leased", "admitted", "waiting"):
        d.pop("proof", None)
    w.state, w.lease_until = state, until
    if state in ("cancelled", "done"):
        t.completed_at = now()
        t.active_key = None
    w.encrypted = seal(d, _binding(t, w))
    audit(db, None, t.profile_id, "browser." + state, t.id)
    db.flush()


def managed(db, entry):
    return bool(db.get(BrowserWork, entry.id))


def work_summary(t, w):
    data = _read(t, w)
    return {
        k: data.get(k)
        for k in (
            "purpose",
            "product",
            "result",
            "attempts",
            "limit",
            "method",
            "evidence",
            "priority",
            "confidence",
        )
    } | {"state": w.state, "lease_until": w.lease_until}


def _rows(db, pid, gid=None):
    q = (
        select(Task, BrowserWork)
        .join(BrowserWork)
        .where(Task.profile_id == pid, Task.completed_at.is_(None))
    )
    if gid:
        q = q.where(BrowserWork.grant_id == gid)
    return db.execute(q.order_by(Task.due_at, Task.id)).all()


def _end(db, t, w, d, reason):
    if w.state == "admitted":
        d.update(result="delivery_uncertain", evidence="unresolved")
        _save(db, t, w, d, "uncertain")
    elif w.state in ACTIVE:
        d.update(result=reason)
        _save(db, t, w, d, "attention")


def recover(db, at):
    """No new side effects. An interrupted admission is never put back on the queue."""
    q = (
        select(Task, BrowserWork, BrowserGrant)
        .join(BrowserWork, Task.id == BrowserWork.task_id)
        .outerjoin(BrowserGrant, BrowserGrant.id == BrowserWork.grant_id)
        .where(Task.completed_at.is_(None), BrowserWork.state.in_(ACTIVE))
    )
    for t, w, g in db.execute(q):
        if not g or g.expires <= at:
            _end(db, t, w, _read(t, w), "expired")
        elif w.lease_until and w.lease_until <= at:
            _interrupt(db, t, w, at)


def _interrupt(db, t, w, at):
    d = _read(t, w)
    if w.state == "leased" and d["attempts"] < d["limit"] and not d["released"]:
        d.pop("allowed", None)
        t.due_at = at + 15 * d["attempts"]
        _save(db, t, w, d, "queued")
    else:
        _end(db, t, w, d, "interrupted")


def stop(db, bid=None, pid=None):
    q = select(BrowserGrant)
    if pid:
        q = q.where(BrowserGrant.profile_id == pid)
    for g in db.scalars(q):
        for t, w in _rows(db, g.profile_id, g.id):
            d = _read(t, w)
            if not bid or bid in d["scope"]:
                _end(db, t, w, d, "stopped")
        if not bid:
            db.delete(g)
    db.flush()


def _owner(db, user, pid):
    return identity.access(db, user, pid, owner_only=True)


@router.post("/preview")
def preview(
    body: Plan,
    user: auth.User = Depends(auth.current_user),
    db: Session = Depends(get_db, scope="function"),
):
    p = ops.guard(db, _owner(db, user, body.profile_id))
    meta, specs, token = _plan(db, p, body)
    return {"targets": specs, "token": token, "excluded": meta["excluded"]}


@router.post("/start")
def start(
    body: Start,
    request: Request,
    user: auth.User = Depends(auth.current_user),
    db: Session = Depends(get_db, scope="function"),
):
    p = _owner(db, user, body.profile_id)
    ops.lock_work(db)
    p = ops.guard(db, p)
    meta, specs, token = _plan(db, p, body)
    require(
        body.acknowledged and secrets.compare_digest(token, body.token),
        "Review the current destinations and scope first.",
    )
    if not settings.demo:
        require(
            user.mfa_enabled and body.verification,
            "Use your password and a fresh authenticator code.",
        )
        auth.reauthenticate(db, user, body.verification)
    at = now()
    recover(db, at)
    old = db.get(BrowserGrant, p.id)
    if old:
        require(
            not any(w.state in ACTIVE for _, w in _rows(db, p.id, old.id)),
            "Finish or revoke the current session.",
        )
        db.delete(old)
        db.flush()
    gid, secret = uid(), secrets.token_urlsafe(32)
    ids = []
    for spec in sorted(specs, key=lambda s: s["priority"]):
        spec.pop("disclosure")
        bid = spec["broker_id"]
        kind = PURPOSES[spec["purpose"]]
        # Reuse an existing manual task, including a scheduled case review.
        task = db.scalar(
            select(Task)
            .filter_by(profile_id=p.id, broker_id=bid, kind=kind, completed_at=None)
            .order_by(Task.created_at)
        )
        if not task:
            task = ops.task(db, p.id, kind, bid, spec.get("case_id"))
        work = db.get(BrowserWork, task.id)
        if work:
            prior = _read(task, work)
            require(
                work.state == "attention" and prior["result"] != "delivery_uncertain",
                "Reconcile the existing operation before another attempt.",
            )
        else:
            work = BrowserWork(task_id=task.id)
            db.add(work)
        task.reason = "browser"
        task.case_id = spec.get("case_id", task.case_id)
        task.due_at = at
        work.grant_id = gid
        ids.append(task.id)
        _save(
            db,
            task,
            work,
            spec | dict(method=body.method, attempts=0, limit=body.attempts, released=[]),
            "queued",
        )
    g = BrowserGrant(
        id=gid,
        profile_id=p.id,
        session_id=request.state.session.id,
        expires=min(request.state.session.expires, at + body.minutes * 60),
        digest=_digest(secret),
    )
    g.encrypted = seal(
        meta | dict(owner=user.id, policy=p.policy_version, tasks=ids, paired=False, claims=0),
        _context(g),
    )
    db.add(g)
    audit(db, user.id, p.id, "browser.granted", gid)
    return {
        "grant_id": gid,
        "expires": g.expires,
        "token": secret if body.method in AGENT else None,
    }


@router.post("/revoke")
def revoke(
    body: Subject,
    user: auth.User = Depends(auth.current_user),
    db: Session = Depends(get_db, scope="function"),
):
    p = _owner(db, user, body.profile_id)
    ops.lock_work(db)
    stop(db, pid=p.id)
    audit(db, user.id, p.id, "browser.revoked")
    return {"revoked": True}


def _digest(secret):
    require(isinstance(secret, str) and len(secret) == 43 and secret.isascii())
    return hashlib.sha256(secret.encode()).hexdigest()


def _authorize(db, *, key=None, owner=None, session_id=None, reconnect=False):
    ops.lock_work(db)
    at = now()
    q = (
        select(BrowserGrant, Profile, auth.User)
        .join(Profile, Profile.id == BrowserGrant.profile_id)
        .join(auth.User, auth.User.id == Profile.owner_id)
        .join(auth.WebSession, auth.WebSession.id == BrowserGrant.session_id)
        .where(
            auth.WebSession.user_id == Profile.owner_id,
            auth.WebSession.touched > at - auth.IDLE,
            auth.WebSession.expires > at,
            auth.User.blocked_until <= at,
            BrowserGrant.expires > at,
        )
    )
    if owner:
        q = q.where(BrowserGrant.profile_id == owner.id, BrowserGrant.session_id == session_id)
    else:
        require(settings.agents)
        q = q.where(BrowserGrant.digest == _digest(key))
    row = db.execute(q.execution_options(populate_existing=True)).one_or_none()
    require(row)
    g, p, user = row
    meta = unseal(g.encrypted, _context(g))
    p = ops.guard(db, p)
    require(
        (settings.demo or user.mfa_enabled)
        and meta["owner"] == p.owner_id
        and meta["policy"] == p.policy_version
    )
    require((meta["method"] in AGENT) == (owner is None or reconnect))
    require(meta["method"] == "helper" or settings.agents)
    return g, p, meta


@router.post("/reconnect")
def reconnect(
    body: Reconnect,
    request: Request,
    user: auth.User = Depends(auth.current_user),
    db: Session = Depends(get_db, scope="function"),
):
    p = _owner(db, user, body.profile_id)
    g, p, meta = _authorize(db, owner=p, session_id=request.state.session.id, reconnect=True)
    require(g.id == body.grant_id)
    if not settings.demo:
        require(body.verification, "Use your password and a fresh authenticator code.")
        auth.reauthenticate(db, user, body.verification)
    at = now()
    recover(db, at)
    for t, w in _rows(db, p.id, g.id):
        if w.state in ("leased", "waiting", "admitted"):
            _interrupt(db, t, w, at)
    secret = secrets.token_urlsafe(32)
    g.digest = _digest(secret)
    g.encrypted = seal(meta | {"paired": False}, _context(g))
    audit(db, user.id, p.id, "browser.reconnected", g.id)
    return {"grant_id": g.id, "expires": g.expires, "token": secret}


def pair(db, secret, audience, capabilities=None):
    g, p, meta = _authorize(db, key=secret)
    require(meta["audience"] == audience and not meta["paired"])
    if capabilities is not None:
        require(
            isinstance(capabilities, list)
            and len(capabilities) <= 7
            and all(isinstance(cap, str) for cap in capabilities)
        )
        # A client can reduce its own scope. Reconnection cannot restore removed permissions.
        meta["capabilities"] = sorted(set(capabilities).intersection(meta["capabilities"]))
        meta["purposes"] = [
            purpose
            for purpose in meta["purposes"]
            if REQUIRED[purpose].issubset(meta["capabilities"])
        ]
        for t, w in _rows(db, p.id, g.id):
            if w.state == "queued":
                data = _read(t, w)
                if data["purpose"] not in meta["purposes"]:
                    _end(db, t, w, data, "unsupported")
    # Consume the browser pairing code. The new key belongs only to this pipe.
    key = secrets.token_urlsafe(32)
    g.digest = _digest(key)
    g.encrypted = seal(meta | {"paired": True}, _context(g))
    audit(db, p.owner_id, p.id, "browser.paired", g.id)
    return key


def _current(db, p, meta, d):
    spec, fields = _scope(
        db,
        p,
        Target(broker_id=d["broker_id"], purpose=d["purpose"]),
        meta["method"],
        meta["mode"],
        meta["capabilities"],
    )
    require(
        all(d.get(k) == v for k, v in spec.items()),
        "The route, case or policy changed. Review again.",
    )
    return fields


def _packet(db, g, t, w, d, state, until, **result):
    proof = secrets.token_urlsafe(32)
    d["proof"] = _digest(proof)
    _save(db, t, w, d, state, until)
    return {
        "grant_id": g.id,
        "task_id": t.id,
        "proof": proof,
        "destination": d["destination"],
        "expires": until,
        **result,
    }


def _claim(db, g, p, meta, rows, at):
    if any(w.state in ("leased", "admitted", "waiting") for t, w in rows):
        return {"waiting": True}
    future = False
    for t, w in sorted(rows, key=lambda row: meta["tasks"].index(row[0].id)):
        if w.state != "queued":
            continue
        if t.due_at > at:
            future = True
            continue
        d = _read(t, w)
        try:
            require(
                d["attempts"] < d["limit"]
                and meta["claims"] < len(meta["tasks"]) * meta["attempts"]
            )
            _current(db, p, meta, d)
        except HTTPException:
            _end(db, t, w, d, "scope_changed")
            continue
        meta["claims"] += 1
        d["attempts"] += 1
        until = min(g.expires, at + LEASE)
        return _packet(
            db,
            g,
            t,
            w,
            d,
            "leased",
            until,
            broker_id=t.broker_id,
            purpose=d["purpose"],
            product=d["product"],
            mode=meta["mode"],
            fields=d["fields"],
            attempt=d["attempts"],
            allowed_outcomes=sorted(OUTCOMES[d["purpose"]] | EXCEPTIONS),
            synthetic=settings.demo,
            owner_only=meta["method"] == "helper",
        )
    return {"waiting": True} if future else {"finished": True}


def _admit(db, g, p, meta, t, w, d, fields, at):
    purpose = d["purpose"]
    require(purpose in ("removal", "confirmation") and meta["mode"] != "review")
    helper = meta["method"] == "helper"
    require(helper or set(d["released"]) == set(fields))
    if meta["mode"] == "supervised" and not helper and not d.get("allowed"):
        return _packet(db, g, t, w, d, "waiting", w.lease_until, waiting_for_owner=True)
    if settings.demo:
        # The trusted fixture adapter performs the operation. The client cannot
        # assert a receipt, change the form, or supply a confirmation URL.
        if purpose == "removal":
            cases.advance(db, p, t.case_id, "approve", {"token": d["proposal"]}, at)
            result = cases.advance(db, p, t.case_id, "submit", {}, at)
            require(result["progress"] == "submitted")
        else:
            result = cases.advance(db, p, t.case_id, "confirm", {}, at)
            require(result["progress"] == "verifying")
    else:
        require(helper and purpose == "removal" and list(fields) == ["email"])
    extra = {}
    if helper:
        d["released"] = list(fields)
        extra["kit"] = {
            "family_privacy_helper": 2,
            "expires": w.lease_until,
            "sites": [{"url": d["destination"], "name": ops.broker(t.broker_id)["name"]}],
            "fields": [{"kind": k, "value": v} for k, v in fields.items() if k == "email"],
        }
    return _packet(db, g, t, w, d, "admitted", w.lease_until, admitted=True, **extra)


def _record(db, p, t, w, d, outcome, at):
    purpose = d["purpose"]
    effect = purpose in ("removal", "confirmation")
    admitted = w.state == "admitted"
    require(
        outcome in EXCEPTIONS
        or (admitted and outcome == "delivery_uncertain")
        or (outcome in OUTCOMES[purpose] and admitted == effect)
    )
    if admitted and outcome in EXCEPTIONS | {"delivery_uncertain"}:
        _end(db, t, w, d, "delivery_uncertain")
        return {"recorded": "delivery_uncertain"}
    d["result"] = outcome
    d["evidence"] = "owner_report" if d["method"] == "helper" else "agent_report"
    if outcome == "retry_later" and d["attempts"] < d["limit"] and not d["released"]:
        t.due_at = at + 15 * 2 ** (d["attempts"] - 1)
        _save(db, t, w, d, "queued")
    elif outcome in EXCEPTIONS or outcome in ("listing_found", "possible_match"):
        _save(db, t, w, d, "attention")
    else:
        if admitted and not settings.demo:
            # This is the owner's assertion of a manual submission only.
            cases.advance(db, p, t.case_id, "marked_submitted", {}, at)
        _save(db, t, w, d, "done")
        if purpose == "discovery" or (admitted and not settings.demo):
            ops.task(db, p.id, "recheck", t.broker_id, t.case_id, due=at + 7 * ops.DAY)
    if t.case_id and outcome not in EXCEPTIONS:
        # Never turn untrusted negative results into observations or verification.
        row = store.find(db, p.id, t.case_id)
        store.File.load(row).save(db, "browser_report", at, method=d["evidence"], outcome=outcome)
    return {"recorded": outcome}


def run(db, key, step, *, owner=None, session_id=None):
    g, p, meta = _authorize(db, key=key, owner=owner, session_id=session_id)
    require(owner is not None or meta["paired"])
    at = now()
    recover(db, at)
    minute = at // 60
    meta["calls"] = meta.get("calls", 0) + 1 if meta.get("minute") == minute else 1
    meta["minute"] = minute
    require(meta["calls"] <= 60, "Wait a minute before continuing.")
    rows = _rows(db, p.id, g.id)
    require(all(t.id in meta["tasks"] for t, w in rows))
    if step.action == "claim":
        require(step.model_dump(exclude_unset=True, exclude={"profile_id"}) == {"action": "claim"})
        result = _claim(db, g, p, meta, rows, at)
    else:
        require(step.grant_id == g.id)
        found = next(((t, w) for t, w in rows if t.id == step.task_id), None)
        require(found)
        t, w = found
        d = _read(t, w)
        require(
            w.state in ("leased", "admitted")
            and w.lease_until > at
            and step.destination == d["destination"]
            and secrets.compare_digest(_digest(step.proof), d["proof"])
        )
        for bid in d["scope"]:
            ops.guard(db, p, bid, lock=False)
        require(
            (step.field is not None) == (step.action == "field")
            and (step.outcome is not None) == (step.action == "result")
        )
        if step.action == "result":
            result = _record(db, p, t, w, d, step.outcome, at)
        else:
            require(w.state == "leased")
            fields = _current(db, p, meta, d)
            require(g.expires > now() and w.lease_until > now())
            if step.action == "field":
                require(
                    settings.demo
                    and meta["method"] == "local"
                    and step.field in fields
                    and step.field not in d["released"]
                )
                d["released"].append(step.field)
                audit(db, p.owner_id, p.id, "browser.disclosed", t.id)
                result = _packet(db, g, t, w, d, "leased", w.lease_until, value=fields[step.field])
            else:
                result = _admit(db, g, p, meta, t, w, d, fields, at)
    g.encrypted = seal(meta, _context(g))
    return result


@router.post("/step")
def manual(
    body: Manual,
    request: Request,
    user: auth.User = Depends(auth.current_user),
    db: Session = Depends(get_db, scope="function"),
):
    p = _owner(db, user, body.profile_id)
    return run(db, None, body, owner=p, session_id=request.state.session.id)


@router.get("")
def status(
    profile_id: str,
    request: Request,
    user: auth.User = Depends(auth.current_user),
    db: Session = Depends(get_db, scope="function"),
):
    p = _owner(db, user, profile_id)
    g = db.get(BrowserGrant, p.id)
    session = None
    if g:
        meta = unseal(g.encrypted, _context(g))
        session = {k: meta[k] for k in ("mode", "method", "audience", "paired", "claims")} | dict(
            expires=g.expires,
            id=g.id,
            current=g.session_id == request.state.session.id
            and meta["policy"] == p.policy_version
            and g.expires > now(),
        )
    return dict(
        agents=settings.agents,
        destinations=destinations(),
        session=session,
        tasks=[
            dict(id=t.id, broker_id=t.broker_id, grant_id=w.grant_id, **work_summary(t, w))
            for t, w in _rows(db, p.id)
        ],
    )


@router.post("/decision")
def decide(
    body: Decision,
    request: Request,
    user: auth.User = Depends(auth.current_user),
    db: Session = Depends(get_db, scope="function"),
):
    p = _owner(db, user, body.profile_id)
    ops.lock_work(db)
    recover(db, now())
    found = next(((t, w) for t, w in _rows(db, p.id) if t.id == body.task_id), None)
    require(found)
    t, w = found
    d = _read(t, w)
    choice = body.decision
    if choice == "cancel":
        require(w.state != "uncertain", "Reconcile this delivery before closing it.")
        if w.state == "admitted":
            _end(db, t, w, d, "cancelled")
        else:
            _save(db, t, w, d, "cancelled")
    elif choice in {"reconciled", "submitted"}:
        require(w.state in {"uncertain", "attention"})
        if choice == "submitted":
            require(w.state == "uncertain" and d["purpose"] == "removal")
            if not settings.demo:
                ops.guard(db, p, t.broker_id)
                cases.advance(db, p, t.case_id, "marked_submitted", {}, now())
            ops.task(db, p.id, "recheck", t.broker_id, t.case_id, due=now() + 7 * ops.DAY)
        d.update(result=choice, evidence="owner_report")
        _save(db, t, w, d, "done")
    else:
        g = db.get(BrowserGrant, p.id)
        require(
            g
            and g.id == w.grant_id
            and g.session_id == request.state.session.id
            and g.expires > now()
        )
        meta = unseal(g.encrypted, _context(g))
        p = ops.guard(db, p, t.broker_id)
        require(meta["policy"] == p.policy_version)
        _current(db, p, meta, d)
        if choice == "allow":
            require(w.state == "waiting")
            d["allowed"] = True
            _save(db, t, w, d, "leased", w.lease_until)
        else:
            require(
                w.state == "attention"
                and d["attempts"] < d["limit"]
                and d["result"] in {"human_required", "retry_later", "blocked"}
            )
            d.update(released=[], allowed=False, result=None)
            t.due_at = now()
            _save(db, t, w, d, "queued")
    audit(db, user.id, p.id, "browser.owner_" + choice, t.id)
    return {"state": w.state}
