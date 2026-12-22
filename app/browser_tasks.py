"""Owner-selected, session-bound browser work. No network, URL input or plugin execution."""

import base64
import hashlib
import hmac
import json
import re
import secrets
from collections import Counter
from functools import cache
from typing import Literal
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import auth, cases, followups, identity, routes
from app import operations as ops
from app.config import settings
from app.crypto import seal, unseal
from app.db import audit, get_db, now, uid
from app.identity import Input, Profile
from app.models import BrowserGrant, BrowserWork, Task
from app.workflows import assisted, directory, manual, recipes, removal, reviewed, store

router = APIRouter(prefix="/api/browser")
ACTIVE = ("queued", "leased", "waiting", "admitted", "handoff", "checking", "observing")
CHECK_INTERVAL = 30
CHECK_LIMIT = 6
SESSION_SIZE = 16
PLAN_SIZE = 2 * SESSION_SIZE
LEASE = 180
APPROVAL = 300  # How long one filled form may wait for the owner.
GRADUATE = 2  # Requests the owner must see arrive before approving a whole batch.
DENIALS = 40  # Refused steps before a grant ends itself.
CANDIDATES = 5
CALLS = 120  # Each minute. The confined browser paces itself below this.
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
EXECUTOR = {"builtin", "coordinated"}
# What a form may ask an agent to handle. Anything else goes to the owner.
FORM_FIELDS = {
    "email": "email",
    "listing URL": "listing_url",
    "name": "name",
    "address": "address",
    "phone": "phone",
    "city": "city",
    "state": "state",
    "birth year": "birth_year",
}


class Subject(Input):
    profile_id: str = Field(max_length=36)


class Reconnect(Subject):
    grant_id: str = Field(max_length=36)
    verification: auth.Credentials | None = None


class Target(Input):
    follow_link: bool = False
    monitor: bool = False
    broker_id: identity.BrokerId
    purpose: Literal["research", "discovery", "removal", "confirmation"]


class Plan(Subject):
    targets: list[Target] = Field(min_length=1, max_length=PLAN_SIZE)
    method: Literal["helper", "handoff", "local", "hosted", "builtin", "coordinated"]
    mode: Literal["review", "supervised", "bounded"]
    audience: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]{0,47}$")
    capabilities: list[
        Literal[
            "navigate",
            "form",
            "submit",
            "verification",
            "report",
            "takeover",
            "evidence",
            "confined",
        ]
    ] = Field(max_length=8)
    minutes: int = Field(ge=1, le=30)
    attempts: int = Field(ge=1, le=3)


class Start(Plan):
    token: str = Field(pattern="^[a-f0-9]{64}$")
    acknowledged: bool
    # A hosted model reads site names and form text. A separate, named decision.
    provider_acknowledged: bool = False
    verification: auth.Credentials | None = None


class Step(Input):
    action: Literal["claim", "field", "admit", "search", "candidate", "result"]
    grant_id: str = Field(default="", max_length=36)
    task_id: str = Field(default="", max_length=36)
    proof: str = Field(default="", max_length=64)
    destination: str = Field(default="", max_length=256)
    field: (
        Literal["email", "listing_url", "name", "city", "state", "phone", "address", "birth_year"]
        | None
    ) = None
    listing: str | None = Field(default=None, max_length=512, repr=False)
    outcome: str | None = Field(default=None, max_length=32)


class Manual(Step, Subject):
    pass


class Decision(Subject):
    task_id: str = Field(max_length=36)
    decision: Literal[
        "allow",
        "resume",
        "open_check",
        "cancel",
        "reconciled",
        "submitted",
        "arrived",
        "not_received",
        "stop_followup",
    ]


def require(ok, message="This task is unavailable. Review the current scope and stops."):
    if not ok:
        raise HTTPException(409, message)


def needed(purpose, method):
    """Identity may reach an agent's task only inside the confined browser."""
    confined = (
        method in AGENT and purpose != "research" and (not settings.demo or method == "hosted")
    )
    return REQUIRED[purpose] | ({"confined"} if confined else set())


def destinations(*, inventory=False):
    """Only release-pinned routes. Household handoffs are entirely owner-operated."""
    if settings.demo and not inventory:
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
        if spec["stale"] or spec["health"] == "changed":
            continue
        base = dict(
            broker_id=key,
            destination=site["url"],
            version="owner-v1/" + spec["reviewed_on"],
            product="public_listing",
            scope=[key, *site["covers"]],
        )
        rows.append(dict(base, purpose="research"))
        # An archived challenge is a checkpoint, not a standing exclusion.
        # The actual page still has to pass the confined browser's checks.
        if (inventory or settings.agent_forms) and (
            ops.broker(key).get("local_discovery")
            or (spec["health"] == "restricted" and len(ops.broker(key)["domains"]) == 1)
        ):
            host = ops.broker(key)["domains"][0]
            rows.append(dict(base, purpose="discovery", destination=f"https://{host}/"))
        if spec["health"] == "archived_form" and "email" in spec["fields"] and not site["covers"]:
            needs = [FORM_FIELDS.get(f) for f in spec["fields"]]
            rows.append(dict(base, purpose="removal", needs=needs))
    return rows


@cache
def _single_domains():
    from app.registry import bundled_catalog

    return {
        row["id"]: row["domains"][0]
        for row in bundled_catalog()
        if len(row["domains"]) == 1 and "shared_domain" not in row["conflicts"]
    }


def executor_destinations():
    """Extra compiled rules do not widen the legacy helper or agent inventories."""
    rows = [r for r in destinations() if r["purpose"] == "removal"]
    if not settings.builtin or settings.demo or not reviewed.REVIEWED:
        return rows
    known = {row["broker_id"] for row in rows}
    guided = routes.guided()
    counts = Counter(row["url"] for row in guided)
    domains = _single_domains()
    at = now()
    for site in guided:
        bid = site["id"]
        if (
            bid in known
            or site["covers"]
            or counts[site["url"]] != 1
            or bid not in domains
            or bid not in reviewed.REVIEWED
        ):
            continue
        rule = reviewed.current(bid, at)
        if (
            not isinstance(rule, reviewed.Workflow)
            or rule.controller != bid
            or rule.origin + rule.open != site["url"]
            or rule.origin not in {"https://" + domains[bid], "https://www." + domains[bid]}
            or rule.listing_origin != "https://" + domains[bid]
        ):
            continue
        if bid in assisted.ADAPTERS:
            evidence = assisted.describe(ops.broker(bid))
            if evidence["stale"] or evidence["health"] == "changed":
                continue
        rows.append(
            dict(
                broker_id=bid,
                purpose="removal",
                destination=site["url"],
                scope=[bid],
                version="reviewed-v1/" + rule.digest,
                product="public_listing",
            )
        )
    return rows


def _current_fields(p, *kinds):
    """One current, discovery-authorized value per kind. Ambiguity is never resolved here."""
    found = {}
    for f in identity.identifiers(p):
        if f["kind"] in kinds and f["discover"] and not f.get("to_year"):
            require(f["kind"] not in found, "Keep one current " + f["kind"] + " for discovery.")
            found[f["kind"]] = f["value"]
    return found


def _name(p):
    from app.autopilot import full_name

    found = _current_fields(p, "name", "first_name", "middle_name", "last_name")
    return full_name([{"kind": k, "value": v} for k, v in found.items()])


def accepted(db, pid):
    """Agent requests this owner has since confirmed with the site or their inbox."""
    q = (
        select(Task, BrowserWork)
        .join(BrowserWork)
        .where(Task.profile_id == pid, Task.completed_at.is_not(None), BrowserWork.state == "done")
    )
    return sum(bool(_read(t, w).get("arrived")) for t, w in db.execute(q))


def _scope(db, p, target, method, mode, capabilities, *, admitted_task=None):
    bid, purpose = target.broker_id, target.purpose
    candidates = executor_destinations() if method in EXECUTOR else destinations()
    route = next((r for r in candidates if r["broker_id"] == bid and r["purpose"] == purpose), None)
    require(
        route and needed(purpose, method).issubset(capabilities),
        "Choose a supported task and the capabilities it requires.",
    )
    if method in EXECUTOR:
        require(
            settings.builtin and not settings.demo and purpose == "removal" and mode != "review"
        )
        require(method == "builtin" or (settings.agents and settings.agent_forms))
        require(
            mode == "supervised" or accepted(db, p.id) >= GRADUATE,
            "Approve requests one at a time until two have arrived.",
        )
        rule = reviewed.current(bid, now())
        require(
            rule and rule.origin + rule.open == route["destination"] and route["scope"] == [bid],
            "No current reviewed workflow for this product.",
        )
        inspection = isinstance(rule, reviewed.Inspection)
        if inspection:
            require(not target.follow_link and not target.monitor)
        route = route | dict(
            needs=[] if inspection else [c.field for c in rule.controls],
            workflow=rule.digest,
            controller=rule.controller,
            submit=None if inspection else rule.origin + rule.submit,
            follow_link=target.follow_link,
            monitor=target.monitor,
        )
        if inspection:
            route["inspection"] = True
        elif method == "builtin" and mode == "bounded" and rule.human_check:
            route.update(
                verify=rule.origin + rule.human_check.verify,
                status_url=rule.origin + rule.human_check.status,
                status_limit=CHECK_LIMIT,
                status_interval=CHECK_INTERVAL,
            )
    else:
        require(not target.follow_link and not target.monitor)
    for brand in route["scope"]:
        ops.guard(db, p, brand, lock=False)
    if purpose != "research":
        identity.require_adult(identity.identifiers(p))
    confined = method in AGENT and "confined" in capabilities
    if method == "handoff" or (method == "hosted" and not confined):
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
        settings.demo
        or purpose == "research"
        or method == "helper"
        or method in EXECUTOR
        or (confined and settings.agent_forms),
        "Agent work on real forms is off. The operator can start an owner trial.",
    )
    if not settings.demo and method in AGENT and purpose != "research":
        require(mode != "review", "Looking for a listing shares your name with the site.")
        require(
            mode == "supervised" or purpose != "removal" or accepted(db, p.id) >= GRADUATE,
            "Approve requests one at a time until two have arrived.",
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
                bid
                not in ops.delivery_holds(db, p.id, for_browser=True, admitted_task=admitted_task),
                "Reconcile overlapping mail before a web request.",
            )
            # An observation predating a policy revision cannot authorize disclosure.
            require(
                file.data.get("observation_policy") == p.policy_version,
                "Please corroborate this listing again with your current details.",
            )
    if purpose == "discovery" and not settings.demo:
        fields = {"name": _name(p), **_current_fields(p, "city", "state")}
    elif (
        sensitive
        and not settings.demo
        and method in AGENT | EXECUTOR
        and "email" not in route["needs"]
    ):
        fields = {}
    elif purpose == "discovery" or (sensitive and not settings.demo):
        current = [
            f
            for f in identity.identifiers(p)
            if f["kind"] == "email" and not f.get("to_year") and f["discover"]
        ]
        emails = [f for f in current if bid in f["brokers"]]
        if settings.demo:
            require(len(emails) == 1 and directory.selected_subject(emails))
        # The signed review shows this exact value beside this exact site. Asking for the
        # same choice in Family first would only reset the adult's confirmed listings.
        emails = emails or current
        require(len(emails) == 1, "Choose one current email for this site in Family.")
        fields = {"email": emails[0]["value"]}
    if sensitive and not settings.demo and method in AGENT | EXECUTOR:
        require(None not in route["needs"], "This form asks for details only you should enter.")
        if "listing_url" in route["needs"]:
            require(len(file.data["urls"]) == 1, "Request each listing on this site yourself.")
            fields["listing_url"] = file.data["urls"][0]
        extra = set(route["needs"]).intersection(
            {"address", "phone", "city", "state", "birth_year"}
        )
        if extra:
            fields.update(_current_fields(p, *extra))
            require(extra.issubset(fields))
        if "name" in route["needs"]:
            fields["name"] = _name(p)
    if route.get("inspection"):
        require(not fields)
        return route | record | dict(fields=[], confidence="unknown", priority=2), {}
    if method in EXECUTOR:
        require(rule.accepts(fields["listing_url"]), "Review the exact listing address.")
        route.update(followups.review(db, p, rule, fields, target))
        record["listing_binding"] = hmac.digest(
            settings.key, b"listing-v1\0" + fields["listing_url"].encode(), "sha256"
        ).hex()
    return route | record | dict(
        fields=list(fields),
        confidence="high" if sensitive else "unknown",
        priority=1 if sensitive else 2,
    ), fields


def _plan(db, p, body):
    grouped = len(body.targets) > SESSION_SIZE
    if grouped:
        require(
            body.method == "builtin"
            and body.mode == "bounded"
            and all(t.purpose == "removal" for t in body.targets),
            "Only a bounded built-in removal plan can span sessions.",
        )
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
        if not needed(target.purpose, body.method).issubset(body.capabilities):
            meta["excluded"].append(target.model_dump(exclude_defaults=True))
            continue
        spec, fields = _scope(db, p, target, body.method, body.mode, body.capabilities)
        if spec.get("verify"):
            require(body.attempts >= 2, "Reserve an attempt for resuming after a human check.")
        specs.append(spec | {"disclosure": fields})
    require(
        specs, "No task matches those capabilities. Check the client or choose another operation."
    )
    if grouped:
        require(not meta["excluded"], "Review every target in this plan.")
        # These boundaries, ordering, scopes and attempt ceilings are part of the signed preview.
        meta["sizes"] = [
            len(specs[i : i + SESSION_SIZE]) for i in range(0, len(specs), SESSION_SIZE)
        ]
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
    if state not in ("leased", "admitted", "waiting", "observing"):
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
            "destination",
            "released",
            "arrived",
            "fields",
            "verify",
            "polls",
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
    followups.expire(db, at)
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
    # The reviewed worker closes its network before the first value and opens it only
    # after admission. Losing it in between sent nothing, so the approved attempt can rerun.
    unsent = not d["released"] or d["method"] in EXECUTOR
    if w.state == "leased" and d["attempts"] < d["limit"] and unsent:
        d.pop("allowed", None)
        d["released"] = []
        t.due_at = at + 15 * d["attempts"]
        _save(db, t, w, d, "queued")
    else:
        _end(db, t, w, d, "interrupted")


def stop(db, bid=None, pid=None):
    followups.stop(db, bid, pid)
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
    return {
        "targets": specs,
        "token": token,
        "excluded": meta["excluded"],
        "sessions": meta.get("sizes", [len(specs)]),
    }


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
    require(
        body.method != "hosted" or meta["purposes"] == ["research"] or body.provider_acknowledged,
        "Confirm what the model provider can read first.",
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
    if "sizes" in meta:
        meta["children"] = {}
        for offset in range(0, len(ids), SESSION_SIZE):
            members = ids[offset : offset + SESSION_SIZE]
            meta["children"][uid()] = dict(
                tasks=members, claims=0, budget=len(members) * body.attempts, expires=g.expires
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
        "sessions": meta.get("sizes", [len(ids)]),
        "token": secret if body.method in AGENT | {"coordinated"} else None,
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


def resume_code(key):
    """The next single-use code. Only the pipe that holds the key can learn it."""
    raw = hmac.digest(settings.key, b"browser-resume-v1\0" + key.encode(), "sha256")
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def _authorize(
    db, *, code=None, key=None, owner=None, session_id=None, reconnect=False, builtin=None
):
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
    if builtin:
        require(settings.builtin)
        q = q.where(BrowserGrant.id == builtin)
    elif owner:
        q = q.where(BrowserGrant.profile_id == owner.id, BrowserGrant.session_id == session_id)
    else:
        require(settings.agents)
        gid, _, secret = (key or "").partition("~")
        q = q.where(
            BrowserGrant.id == gid if code is None else BrowserGrant.digest == _digest(code)
        )
    row = db.execute(q.execution_options(populate_existing=True)).one_or_none()
    require(row)
    g, p, user = row
    meta = unseal(g.encrypted, _context(g))
    if not owner and not builtin and code is None:
        require(secrets.compare_digest(_digest(secret), meta.get("key") or ""))
    p = ops.guard(db, p)
    require(
        (settings.demo or user.mfa_enabled)
        and meta["owner"] == p.owner_id
        and meta["policy"] == p.policy_version
    )
    if builtin:
        require(meta["method"] == "builtin")
    else:
        require(meta["method"] != "builtin")
        require((meta["method"] in AGENT | {"coordinated"}) == (owner is None or reconnect))
        require(meta["method"] == "helper" or settings.agents)
        if meta["method"] == "coordinated":
            require(settings.builtin and settings.agent_forms)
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
    g.encrypted = seal(meta | {"paired": False, "key": None}, _context(g))
    audit(db, user.id, p.id, "browser.reconnected", g.id)
    return {"grant_id": g.id, "expires": g.expires, "token": secret}


def _narrow(meta, declared):
    """A client can reduce its scope. It can never add to it, and silence is not confinement."""
    caps = set(meta["capabilities"])
    if declared is None:
        caps.discard("confined")
    else:
        require(
            isinstance(declared, list)
            and len(declared) <= 8
            and all(isinstance(cap, str) for cap in declared)
        )
        caps &= set(declared)
    purposes = [p for p in meta["purposes"] if needed(p, meta["method"]).issubset(caps)]
    return meta | {"capabilities": sorted(caps), "purposes": purposes}


def peek(db, code, audience, declared=None):
    """What a code would allow. Clients often connect just to list tools, so consume nothing."""
    _, _, meta = _authorize(db, code=code)
    require(meta["audience"] == audience)
    return _narrow(meta, declared)


def pair(db, code, audience, capabilities=None, *, resume=False):
    g, p, meta = _authorize(db, code=code)
    require(meta["audience"] == audience)
    resumed = meta["paired"]
    meta = _narrow(meta, capabilities)
    for t, w in _rows(db, p.id, g.id):
        if resumed and w.state in ("leased", "waiting", "admitted"):
            _interrupt(db, t, w, now())
        if w.state == "queued":
            data = _read(t, w)
            if data["purpose"] not in meta["purposes"]:
                _end(db, t, w, data, "unsupported")
    # Consume the code. The new key belongs only to this pipe.
    secret = secrets.token_urlsafe(32)
    key = g.id + "~" + secret
    g.digest = _digest(resume_code(key) if resume else secrets.token_urlsafe(32))
    g.encrypted = seal(meta | {"paired": True, "key": _digest(secret)}, _context(g))
    audit(db, p.owner_id, p.id, "browser.resumed" if resumed else "browser.paired", g.id)
    return key


def denied(db, key):
    """Refused steps roll back, so count them separately. A probing client ends its own grant."""
    try:
        g, p, meta = _authorize(db, key=key)
    except HTTPException:
        return
    meta["denied"] = meta.get("denied", 0) + 1
    audit(db, None, p.id, "browser.denied", g.id)
    g.encrypted = seal(meta, _context(g))
    if meta["denied"] >= DENIALS:
        stop(db, pid=p.id)


def _current(db, p, meta, d, *, admitted_task=None):
    spec, fields = _scope(
        db,
        p,
        Target(
            broker_id=d["broker_id"],
            purpose=d["purpose"],
            follow_link=d.get("follow_link", False),
            monitor=d.get("monitor", False),
        ),
        meta["method"],
        meta["mode"],
        meta["capabilities"],
        admitted_task=admitted_task,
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


def _claim(db, g, p, meta, rows, at, session):
    if any(w.state in ("leased", "admitted", "waiting", "observing") for t, w in rows):
        return {"waiting": True}
    future = False
    for t, w in sorted(rows, key=lambda row: meta["tasks"].index(row[0].id)):
        if w.state not in ("queued", "checking"):
            continue
        if t.due_at > at:
            future = True
            continue
        d = _read(t, w)
        try:
            require(
                d["attempts"] < d["limit"]
                and session["claims"] < len(session["tasks"]) * meta["attempts"]
            )
            _current(db, p, meta, d)
        except HTTPException:
            _end(db, t, w, d, "scope_changed")
            continue
        if w.state == "checking":
            ref = meta["checks"][t.id]
            require(d["polls"] < CHECK_LIMIT and d.get("verify") and not d["released"])
            d["polls"] += 1
            return _packet(
                db,
                g,
                t,
                w,
                d,
                "observing",
                min(g.expires, at + LEASE),
                check_url=d["status_url"] + "/" + ref,
                reference=ref,
                workflow=reviewed.current(t.broker_id, at).model_dump(mode="json"),
            )
        if session is not meta:
            require(session["claims"] < session["budget"])
            session["claims"] += 1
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
            **({"check_reference": meta["checks"][t.id]} if d.get("passed_check") else {}),
            **(
                {"workflow": reviewed.current(t.broker_id, at).model_dump(mode="json")}
                if meta["method"] in EXECUTOR
                else {}
            ),
        )
    return {"waiting": True} if future else {"finished": True}


def _admit(db, g, p, meta, t, w, d, fields, at):
    purpose = d["purpose"]
    require(purpose in ("removal", "confirmation") and meta["mode"] != "review")
    helper = meta["method"] == "helper"
    require(helper or set(d["released"]) == set(fields))
    if meta["mode"] == "supervised" and not helper and not d.get("allowed"):
        until = w.lease_until if w.state == "waiting" else min(g.expires, at + APPROVAL)
        return _packet(db, g, t, w, d, "waiting", until, waiting_for_owner=True)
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
        require(purpose == "removal" and (not helper or list(fields) == ["email"]))
    extra = {}
    if d.get("follow_link"):
        box = db.get(followups.autopilot.Mailbox, p.id)
        d["mail_position"] = [box.validity, box.cursor, at]
    if helper:
        d["released"] = list(fields)
        extra["kit"] = {
            "family_privacy_helper": 2,
            "expires": w.lease_until,
            "sites": [{"url": d["destination"], "name": ops.broker(t.broker_id)["name"]}],
            "fields": [{"kind": k, "value": v} for k, v in fields.items() if k == "email"],
        }
    return _packet(db, g, t, w, d, "admitted", w.lease_until, admitted=True, **extra)


def _submitted(db, p, t, d, at):
    """A reported submission. Many sites drop it unless the owner opens an emailed link."""
    method = (
        "executor"
        if d["method"] in EXECUTOR
        else "agent_report"
        if d["method"] in AGENT
        else "manual"
    )
    cases.advance(db, p, t.case_id, "marked_submitted", {}, at, method=method)
    if (
        "email" in d["fields"]
        and not d.get("follow_link")
        and (d["method"] not in EXECUTOR or d["requires_link"])
    ):
        ops.task(db, p.id, "confirm", t.broker_id, t.case_id, due=at)


def _candidate(db, p, t, d, url, at):
    """An untrusted lead on the cataloged site. The owner decides whether it is them."""
    from app.discovery import queue_review
    from app.workflows.exports import _PRIVATE_PATHS

    require(d.get("search_started"))
    found = d.setdefault("found", [])
    require(d["purpose"] == "discovery" and set(d["released"]) == set(d["fields"]))
    require(len(found) < CANDIDATES, "Enough candidates. Record the result.")
    url = manual._source(url, ops.broker(t.broker_id)["domains"])
    path = urlsplit(url).path
    require(len(path) > 1 and not _PRIVATE_PATHS.search(path) and url != d["destination"])
    if url in found:
        return
    found.append(url)
    file = store.by_broker(db, p.id, t.broker_id, at)
    c, data = file.case, file.data
    require(c.progress != "dismissed", "The owner dismissed this site.")
    if url in data["urls"]:
        return
    if not c.sequence:
        c.progress, c.verification = "review", "limited"
        data.update(source="agent", limitation="Found by an agent. Check the listing yourself.")
    if c.exposure in ("unknown", "no_match"):
        c.exposure = "possible"
    data.pop("checks", None)
    old = data.get("assessment") or {}
    leads = old.get("candidates", []) if old.get("method") == "agent_search" else []
    leads = [lead for lead in leads if lead["url"] != url][-(CANDIDATES - 1) :]
    data["assessment"] = dict(
        outcome="candidate",
        confidence="low",
        health="healthy",
        method="agent_search",
        at=at,
        candidates=[*leads, {"url": url, "signals": []}],
    )
    file.save(db, "agent_lead", at, method="agent_report")
    queue_review(db, p, c, at, inconclusive=True)


def _record(db, p, t, w, d, outcome, at, receipt=None):
    purpose = d["purpose"]
    effect = purpose in ("removal", "confirmation")
    admitted = w.state == "admitted"
    require(
        outcome in EXCEPTIONS
        or (admitted and outcome == "delivery_uncertain")
        or (outcome in OUTCOMES[purpose] and admitted == effect)
    )
    agent = d["method"] in AGENT
    if d["method"] in EXECUTOR:
        require(outcome in EXCEPTIONS | {"submitted", "delivery_uncertain"})
        if outcome == "submitted":
            require(receipt and admitted)
            # A second observation could have arrived after admission. Do not
            # bind the receipt or its one-use follow-up to a different listing.
            file = store.File.load(store.find(db, p.id, t.case_id))
            if (
                file.case.sequence != d["sequence"]
                or len(file.data["urls"]) != 1
                or hmac.digest(
                    settings.key, b"listing-v1\0" + file.data["urls"][0].encode(), "sha256"
                ).hex()
                != d["listing_binding"]
            ):
                _end(db, t, w, d, "delivery_uncertain")
                return {"recorded": "delivery_uncertain"}
    if agent and not settings.demo:
        # Only the confined browser's own observation. Never a broker's claim.
        require(not admitted or outcome in EXCEPTIONS | {"submitted", "delivery_uncertain"})
        require(outcome != "listing_found" or d.get("found"))
    if admitted and outcome in EXCEPTIONS | {"delivery_uncertain"}:
        _end(db, t, w, d, "delivery_uncertain")
        return {"recorded": "delivery_uncertain"}
    d["result"] = outcome
    d["evidence"] = "owner_report" if d["method"] == "helper" else "agent_report"
    if d["method"] in EXECUTOR:
        d["evidence"] = "executor"
    if outcome == "retry_later" and d["attempts"] < d["limit"] and not d["released"]:
        t.due_at = at + 15 * 2 ** (d["attempts"] - 1)
        _save(db, t, w, d, "queued")
    elif outcome in EXCEPTIONS or (
        outcome in ("listing_found", "possible_match") and not d.get("found")
    ):
        _save(db, t, w, d, "attention")
    else:
        if admitted and not settings.demo:
            _submitted(db, p, t, d, at)
        _save(db, t, w, d, "done")
        if (purpose == "discovery" and settings.demo) or (
            admitted and not settings.demo and not d.get("monitor")
        ):
            ops.task(db, p.id, "recheck", t.broker_id, t.case_id, due=at + 7 * ops.DAY)
    if t.case_id and outcome not in EXCEPTIONS:
        # Never turn untrusted negative results into observations or verification.
        row = store.find(db, p.id, t.case_id)
        store.File.load(row).save(db, "browser_report", at, method=d["evidence"], outcome=outcome)
    if outcome == "submitted" and d["method"] in EXECUTOR:
        followups.create(db, p, t, w, d, receipt, at)
    return {"recorded": outcome}


def _check_result(db, p, meta, t, w, d, outcome, at):
    """A fresh claim and clean form are still required after a positive status."""
    require(outcome in {"check_passed", "check_pending", "check_unknown"})
    _current(db, p, meta, d)
    require(t.id in meta["checks"] and d.get("verify") and not d["released"])
    if outcome == "check_passed":
        d.update(passed_check=True, result=None)
        t.due_at = at
        _save(db, t, w, d, "queued")
    elif outcome == "check_pending" and d["polls"] < CHECK_LIMIT:
        t.due_at = at + CHECK_INTERVAL
        _save(db, t, w, d, "checking")
    else:
        d["result"] = "check_unconfirmed"
        _save(db, t, w, d, "attention")
    audit(db, p.owner_id, p.id, "browser." + outcome, t.id)
    return {"recorded": outcome}


def _session(meta, child, at):
    """Return only the task set and counters for this private worker session."""
    if "children" not in meta:
        require(child is None)
        return meta
    session = meta["children"].get(child)
    require(session and session["expires"] > at and 0 < len(session["tasks"]) <= SESSION_SIZE)
    return session


def run(
    db,
    key,
    step,
    *,
    owner=None,
    session_id=None,
    builtin=None,
    executor=False,
    receipt=None,
    child=None,
):
    g, p, meta = _authorize(db, key=key, owner=owner, session_id=session_id, builtin=builtin)
    require(executor == (meta["method"] in EXECUTOR))
    require(builtin or owner is not None or meta["paired"])
    at = now()
    recover(db, at)
    session = _session(meta, child, at)
    minute = at // 60
    session["calls"] = session.get("calls", 0) + 1 if session.get("minute") == minute else 1
    session["minute"] = minute
    require(session["calls"] <= CALLS, "Wait a minute before continuing.")
    rows = _rows(db, p.id, g.id)
    require(all(t.id in meta["tasks"] for t, w in rows))
    rows = [(t, w) for t, w in rows if t.id in session["tasks"]]
    if step.action == "claim":
        require(step.model_dump(exclude_unset=True, exclude={"profile_id"}) == {"action": "claim"})
        result = _claim(db, g, p, meta, rows, at, session)
    else:
        require(step.grant_id == g.id)
        found = next(((t, w) for t, w in rows if t.id == step.task_id), None)
        require(found)
        t, w = found
        d = _read(t, w)
        require(
            w.state in ("leased", "admitted", "waiting", "observing")
            and w.lease_until > at
            and step.destination == d["destination"]
            and secrets.compare_digest(_digest(step.proof), d["proof"])
        )
        for bid in d["scope"]:
            ops.guard(db, p, bid, lock=False)
        require(
            (step.field is not None) == (step.action == "field")
            and (step.listing is not None) == (step.action == "candidate")
            and (step.outcome is not None) == (step.action == "result")
        )
        if d.get("inspection"):
            require(
                w.state == "leased"
                and step.action == "result"
                and step.outcome in EXCEPTIONS | {"owner_submission_required"}
                and not receipt
            )
            _current(db, p, meta, d)
            if step.outcome == "owner_submission_required":
                d["result"] = step.outcome
                _save(db, t, w, d, "attention")
                result = {"recorded": step.outcome}
            else:
                result = _record(db, p, t, w, d, step.outcome, at)
        elif w.state == "observing":
            require(builtin and step.action == "result")
            result = _check_result(db, p, meta, t, w, d, step.outcome, at)
        elif step.action == "result":
            if (
                builtin
                and step.outcome == "human_required"
                and receipt
                and d.get("verify")
                and not d.get("passed_check")
                and w.state == "leased"
                and not d["released"]
                and d["attempts"] < d["limit"]
            ):
                _current(db, p, meta, d)
                require(re.fullmatch(followups.REFERENCE, receipt))
                checks = meta.setdefault("checks", {})
                require(t.id not in checks and receipt not in checks.values())
                checks[t.id] = receipt
                d.update(result="human_required", polls=0)
                _save(db, t, w, d, "handoff")
                result = {"recorded": "human_required"}
            else:
                result = _record(db, p, t, w, d, step.outcome, at, receipt)
        elif step.action == "candidate":
            require(w.state == "leased")
            _candidate(db, p, t, d, step.listing, at)
            until = min(g.expires, at + LEASE)
            result = _packet(db, g, t, w, d, "leased", until, noted=len(d["found"]))
        else:
            require(w.state == "leased" or (w.state == "waiting" and step.action == "admit"))
            fields = _current(db, p, meta, d)
            require(g.expires > now() and w.lease_until > now())
            if step.action == "search":
                # Keep the lead-reporting lease. This is never a removal admission.
                require(
                    not settings.demo
                    and meta["method"] in AGENT
                    and "confined" in meta["capabilities"]
                    and d["purpose"] == "discovery"
                    and not d.get("search_started")
                    and set(d["released"]) == set(fields)
                )
                d["search_started"] = True
                result = _packet(db, g, t, w, d, "leased", w.lease_until, search_allowed=True)
            elif step.action == "field":
                require(
                    meta["method"] in AGENT | EXECUTOR
                    and (
                        executor
                        or "confined" in meta["capabilities"]
                        or (settings.demo and meta["method"] == "local")
                    )
                    and step.field in fields
                    and step.field not in d["released"]
                )
                d["released"].append(step.field)
                audit(db, p.owner_id, p.id, "browser.disclosed", t.id)
                until = min(g.expires, at + LEASE)
                result = _packet(db, g, t, w, d, "leased", until, value=fields[step.field])
            else:
                result = _admit(db, g, p, meta, t, w, d, fields, at)
    g.encrypted = seal(meta, _context(g))
    return result


@router.post("/step")
def step(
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
            sessions=[
                dict(
                    sites=len(child["tasks"]),
                    claims=child["claims"],
                    budget=child["budget"],
                    expires=child["expires"],
                )
                for child in meta.get("children", {}).values()
            ],
            id=g.id,
            current=g.session_id == request.state.session.id
            and meta["policy"] == p.policy_version
            and g.expires > now(),
        )
    done = db.execute(
        select(Task, BrowserWork)
        .join(BrowserWork)
        .where(Task.profile_id == p.id, BrowserWork.state == "done")
        .order_by(Task.completed_at.desc())
        .limit(40)
    )
    return dict(
        builtin=settings.builtin
        and not settings.demo
        and any(reviewed.current(bid, now()) for bid in reviewed.REVIEWED),
        followups=followups.summary(db, p.id),
        agents=settings.agents,
        forms=settings.agent_forms or settings.demo,
        accepted=accepted(db, p.id),
        graduate=GRADUATE,
        unchecked=[
            dict(id=t.id, broker_id=t.broker_id, at=t.completed_at)
            for t, d in ((t, _read(t, w)) for t, w in done)
            if not settings.demo
            and d["method"] in AGENT | EXECUTOR
            and d["purpose"] == "removal"
            and d.get("result") == "submitted"
            and d.get("evidence") in ("agent_report", "executor")
            and d.get("arrived") is None
        ],
        destinations=destinations(),
        session=session,
        tasks=[
            dict(id=t.id, broker_id=t.broker_id, grant_id=w.grant_id, **work_summary(t, w))
            for t, w in _rows(db, p.id)
        ],
    )


@router.get("/options")
def options(
    profile_id: str,
    method: Literal["helper", "handoff", "local", "hosted", "builtin", "coordinated"] = "helper",
    user: auth.User = Depends(auth.current_user),
    db: Session = Depends(get_db, scope="function"),
):
    """What is ready now, and one plain reason for what is not. Values are never included."""
    p = _owner(db, user, profile_id)
    capabilities = set().union(*REQUIRED.values()) | {"confined"}
    rows = []
    candidates = executor_destinations() if method in EXECUTOR else destinations()
    for route in candidates:
        purpose = route["purpose"]
        if method == "helper" and purpose not in ("research", "removal"):
            continue
        if method == "handoff" and purpose != "research":
            continue
        mode = "review" if purpose == "research" and method != "helper" else "supervised"
        reason = None
        try:
            target = Target(broker_id=route["broker_id"], purpose=purpose)
            _scope(db, p, target, method, mode, capabilities)
        except HTTPException as exc:
            reason = exc.detail
        extra = {}
        if method in EXECUTOR and not reason:
            extra["inspection"] = isinstance(
                reviewed.current(route["broker_id"], now()), reviewed.Inspection
            )
            for choice in ("follow_link", "monitor"):
                try:
                    _scope(
                        db, p, target.model_copy(update={choice: True}), method, mode, capabilities
                    )
                    extra[choice] = True
                except HTTPException:
                    extra[choice] = False
        rows.append(
            dict(
                broker_id=route["broker_id"],
                purpose=purpose,
                ready=not reason,
                reason=reason,
                **extra,
            )
        )
    return {"options": rows}


def _arrival(db, p, tid, arrived):
    """The owner checked the site or their inbox. This is what earns a batch approval."""
    t = db.scalar(select(Task).filter_by(id=tid, profile_id=p.id))
    w = t and db.get(BrowserWork, t.id)
    require(t and t.completed_at and w and w.state == "done")
    d = _read(t, w)
    require(
        d["method"] in AGENT | EXECUTOR
        and d["purpose"] == "removal"
        and d["result"] == "submitted"
        and d["evidence"] in ("agent_report", "executor")
        and d.get("arrived") is None
    )
    if not arrived:
        followups.stop(db, t.broker_id, p.id)
        row = store.find(db, p.id, t.case_id)
        if row.progress == "submitted":
            cases.advance(db, p, t.case_id, "marked_unanswered", {}, now())
    d["arrived"] = arrived
    w.encrypted = seal(d, _binding(t, w))
    return w.state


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
    choice = body.decision
    if choice == "stop_followup":
        for task, row in followups.rows(db, p.id):
            if task.id == body.task_id:
                followups._halt(db, task, row, followups._read(task, row), "stopped")
                audit(db, user.id, p.id, "browser.followup_stopped", task.id)
                return {"state": "stopped"}
        require(False)
    if choice in ("arrived", "not_received"):
        p = ops.guard(db, p)
        state = _arrival(db, p, body.task_id, choice == "arrived")
        audit(db, user.id, p.id, "browser.owner_" + choice, body.task_id)
        return {"state": state}
    found = next(((t, w) for t, w in _rows(db, p.id) if t.id == body.task_id), None)
    require(found)
    t, w = found
    d = _read(t, w)
    if choice == "cancel":
        require(w.state != "uncertain", "Reconcile this delivery before closing it.")
        if w.state == "admitted":
            _end(db, t, w, d, "cancelled")
        else:
            _save(db, t, w, d, "cancelled")
    elif choice in {"reconciled", "submitted"}:
        require(w.state in {"uncertain", "attention"})
        if choice == "submitted":
            # After a CAPTCHA or an uncertain send, the owner may have finished it by hand.
            require(d["purpose"] == "removal")
            if not settings.demo:
                p = ops.guard(db, p, t.broker_id)
                _submitted(db, p, t, d | {"method": "helper"}, now())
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
        if choice == "open_check":
            require(
                w.state == "handoff"
                and d.get("verify")
                and not d["released"]
                and meta["method"] == "builtin"
                and meta["mode"] == "bounded"
            )
            g, p, meta = _authorize(db, builtin=g.id)
            ref = meta["checks"][t.id]
            t.due_at = now() + CHECK_INTERVAL
            _save(db, t, w, d, "checking")
            audit(db, user.id, p.id, "browser.owner_open_check", t.id)
            return {"state": "checking", "url": d["verify"] + "/" + ref}
        if choice == "allow":
            require(w.state == "waiting")
            d["allowed"] = True
            _save(db, t, w, d, "leased", min(g.expires, max(w.lease_until, now() + LEASE)))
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
