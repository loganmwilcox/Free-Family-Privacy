"""Trusted opt-out authority. No transaction spans browser or network I/O."""

import base64
import hashlib
import json
import secrets
from typing import Literal
from urllib.parse import parse_qsl, urlencode

from fastapi import APIRouter, Depends, HTTPException
from pydantic import Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import ai, auth, identity, routes
from app import operations as ops
from app.config import settings
from app.crypto import seal, unseal
from app.db import audit, get_db, now, uid
from app.models import Task, WebVisit
from app.workflows.web import PROGRAMS, Recipe, allowed

router = APIRouter(prefix="/api/visits")
BUSY = ("running", "waiting", "admitted")
HOLD = (
    "pairing",
    "paired",
    "chrome",
    "exported",
    "reported",
    *BUSY,
    "queued",
    "mail_review",
    "confirmed",
    "still_listed",
    "uncertain",
    "submitted",
    "verification_email",
    "pending_mail",
    "confirming",
)
SIGNALS = {
    "failed",
    "changed",
    "blocked",
    "absent",
    "submitted",
    "verification_email",
    "interrupted",
    "still_listed",
}
LEASE = 120


def require(ok):
    if not ok:
        raise HTTPException(
            409, "Review the approved details, current page and any outstanding requests."
        )


def group(site):
    return {site, *next((x["covers"] for x in routes.guided() if x["id"] == site), [])}


def read(row):
    return unseal(row.encrypted, row.context)


def save(row, d):
    row.encrypted = seal(d, row.context)


def report(row, d):
    return dict(
        site=row.site,
        digest=d["digest"],
        mode=d["mode"],
        step=d.get("removal_step", d["step"] + 1),
        signal=row.state,
        captcha=d["captcha"],
    )


def transient(row):
    return unseal(row.transient, row.context + ":live") if row.transient else {}


def live(row, data):
    row.transient = seal(data, row.context + ":live") if data else None


def attention(db, row, d, reason=None):
    t = db.get(Task, d["task"]) if d.get("task") else None
    if reason:
        if not t or t.completed_at:
            t = ops.task(db, row.profile_id, "web_visit", row.site, reference=d["id"])
            d["task"] = t.id
        t.reason = reason
    elif t:
        t.completed_at = now()
        t.active_key = None
        d.pop("task", None)


def halt(db, row, reason="stopped"):
    d = read(row)
    row.state = "uncertain" if d["sent"] or row.state == "uncertain" else reason
    d["revoked"] = True
    row.transient = row.storage = None
    attention(db, row, d, "web_uncertain" if row.state == "uncertain" else None)
    save(row, d)


def stop(db, bid=None, pid=None):
    q = select(WebVisit)
    if pid:
        q = q.where(WebVisit.profile_id == pid)
    for row in db.scalars(q):
        if not bid or bid in group(row.site):
            halt(db, row)


def values(profile, program):
    fields = identity.identifiers(profile)
    identity.require_adult(fields)
    result = {}
    for kind in program.fields:
        matches = [f["value"] for f in fields if f["kind"] == kind]
        require(len(matches) == 1)
        if kind == "profile_url":
            require(program.accepts_listing(matches[0]))
        result[kind] = matches[0]
    return result


def scope(db, p, recipe):
    require(recipe.active())
    for bid in group(recipe.site):
        p = ops.guard(db, p, bid)
    require(not settings.demo and not p.synthetic)
    return values(p, recipe)


def check(db, row, d):
    rule = PROGRAMS.get(row.site)
    require(rule and rule.digest == d["digest"] and not d["revoked"] and d["expires"] > now())
    p = db.get(identity.Profile, row.profile_id)
    require(p and p.owner_id == d["owner"] and scope(db, p, rule) == d["values"])
    if d["mode"] == "standing":
        require(rule.qualified())
    if d.get("mandate_id"):
        from app import sending

        sending.check_visit(db, p, row.site, d)
    if d.get("phase") == "confirm":
        from app.visit_mail import binding

        require(rule.confirmation and now() < d["deadline"])
        box = binding(db, row.profile_id, d["values"])
        require(all(box[k] == d["box"][k] for k in ("revision", "validity")))
    return rule


def available(db, row):
    holds = ops.delivery_holds(db, row.profile_id, for_browser=True, web_site=row.site)
    require(not holds.intersection(group(row.site)))


def approve(
    db, p, rule, details, *, mode="qualification", days=1, interval=90, model=None, mandate_id=None
):
    ops.lock_work(db)
    require(scope(db, p, rule) == details and (mode == "qualification" or rule.qualified()))
    row = db.get(WebVisit, (p.id, rule.site), populate_existing=True)
    require(not row or row.state not in HOLD)
    # Resolve the mailbox before adding a new visit. A lookup can autoflush
    # an incomplete row when this is the first approval for the product.
    box = None
    if rule.confirmation:
        from app.visit_mail import binding

        box = binding(db, p.id, details)
    if not row:
        row = WebVisit(profile_id=p.id, site=rule.site)
        db.add(row)
    else:
        attention(db, row, read(row))
    old = read(row) if row.encrypted else {}
    row.state = "armed" if mode == "qualification" else "queued"
    row.until = now()
    row.transient = row.storage = None
    save(
        row,
        dict(
            id=uid(),
            owner=p.owner_id,
            mode=mode,
            mandate_id=mandate_id,
            digest=rule.digest,
            values=details,
            expires=now() + days * ops.DAY,
            interval=interval,
            revoked=False,
            step=-1,
            sent=False,
            model=model,
            captcha="none",
            failures=old.get("failures", 0) if old.get("digest") == rule.digest else 0,
            used_links=old.get("used_links", []),
            box=box,
            phase="remove",
            clear=False,
        ),
    )
    db.flush()
    available(db, row)
    audit(db, p.owner_id, p.id, "web.approved", rule.site)
    return row


def claim(db, key):
    ops.lock_work(db)
    row = db.get(WebVisit, key, populate_existing=True)
    require(row and row.state == "queued" and row.until <= now())
    d = read(row)
    rule = check(db, row, d)
    available(db, row)
    if d["phase"] == "confirm":
        link = transient(row).get("link")
        c = rule.confirmation
        require(
            link
            and c.accepts(link)
            and d.get("used_links")
            and hashlib.sha256(link.encode()).hexdigest() == d["used_links"][-1]
        )
        rule = rule.model_copy(
            update=dict(
                start=link, hosts=(c.host,), steps=c.steps(), success=c.success, absent="", terms=""
            )
        )
        d["opened"] = False
        audit(db, d["owner"], row.profile_id, "web.confirm_intent", row.site)
        row.transient = None
    row.state = "running"
    row.until = now() + LEASE
    d.update(
        proof=secrets.token_hex(24),
        step=-1,
        sent=d["phase"] == "confirm",
        visits=0,
        written=[],
        captcha=d["captcha"] if d["phase"] == "confirm" else "none",
        tries=0,
    )
    storage = None
    if row.storage and d.pop("storage_id", None) == d["id"]:
        storage = unseal(row.storage, row.context + ":storage:" + d["id"])
    row.storage = None
    save(row, d)
    return d["proof"], dict(
        program=rule.model_dump(mode="json"),
        confirming=d["phase"] == "confirm",
        storage=storage,
        watch=d["mode"] == "qualification",
        observe=d["phase"] == "recheck" and not d["clear"],
    )


def current(db, key, proof):
    ops.lock_work(db)
    row = db.get(WebVisit, key, populate_existing=True)
    require(row and row.state in BUSY and row.until > now())
    d = read(row)
    require(secrets.compare_digest(d["proof"], proof))
    rule = check(db, row, d)
    available(db, row)
    row.until = now() + LEASE
    if d["phase"] == "confirm":
        rule = rule.model_copy(
            update=dict(
                hosts=(rule.confirmation.host,),
                steps=rule.confirmation.steps(),
                success=rule.confirmation.success,
                absent="",
                terms="",
            )
        )
    return row, d, rule


def resource(rule: Recipe, d, request):
    step = rule.steps[d["step"]]
    url = request["url"]
    method = request["method"]
    require(allowed(url, rule.hosts) and method in ("GET", "POST", "OPTIONS", "HEAD"))
    d["visits"] += 1
    require(d["visits"] <= 500)
    if step.get:
        # A query can itself disclose identity. Admit it once, with no
        # additional keys or redirected search and no client-supplied referrer.
        require(method == "GET" and not request["body"])
        target, sep, query = url.partition("?")
        if d["step"] in d["written"]:
            # The results page may load its own assets. No second search and no query.
            require(target != step.get and not sep and "#" not in url)
            request.get("headers", {}).pop("referer", None)
            return
        require(target == step.get and sep and "#" not in query)
        fields = [(k, d["values"][v]) for k, v in step.form_fields.items()]
        require(sorted(parse_qsl(query, keep_blank_values=True)) == sorted(fields))
        request["url"] = step.get + "?" + urlencode(fields)
        request.get("headers", {}).pop("referer", None)
        d["written"].append(d["step"])
        return
    if d["phase"] == "confirm":
        # One exact GET, then at most the separately reviewed form POST.
        # Never forward the URL token as a Referer.
        request.get("headers", {}).pop("referer", None)
        if method == "GET":
            require(
                d["step"] == 0
                and not d["opened"]
                and rule.confirmation.accepts(url)
                and hashlib.sha256(url.encode()).hexdigest() == d["used_links"][-1]
            )
            d["opened"] = True
        else:
            require(d["opened"] and method == "POST")
    if method == "POST":
        require(
            url == step.post and d["step"] not in d["written"] and (not step.submit or d["sent"])
        )
        raw = base64.b64decode(request["body"], validate=True)
        require(len(raw) <= 16384)
        if step.json_fields:
            body = json.loads(raw)
            require(body == {k: d["values"][v] for k, v in step.json_fields.items()})
            request["body"] = base64.b64encode(
                json.dumps(body, separators=(",", ":")).encode()
            ).decode()
        elif step.form_fields:
            mime = request.get("headers", {}).get("content-type", "").split(";")[0].lower()
            require(mime == "application/x-www-form-urlencoded")
            pairs = parse_qsl(
                raw.decode("ascii"),
                keep_blank_values=True,
                strict_parsing=True,
                errors="strict",
                max_num_fields=16,
            )
            expected = [(k, d["values"][v]) for k, v in step.form_fields.items()]
            require(sorted(pairs) == sorted(expected))
            request["body"] = base64.b64encode(urlencode(expected).encode()).decode()
        else:
            require(not raw)
        d["written"].append(d["step"])
    else:
        require(not request["body"])


def email_fallback(db, row, d):
    from app import autopilot

    if d["mode"] != "standing" or d["sent"] or d["phase"] != "remove":
        return False
    p = db.get(identity.Profile, row.profile_id)
    try:
        plan, _, _ = autopilot.standing(db, p)
    except HTTPException:
        return False
    web = plan.get("web", {}).get(row.site, {})
    fallback = web.get("fallback")
    if not fallback or web["digest"] != d["digest"] or web["details"] != d["values"]:
        return False
    plan["fallback_active"] = sorted({*plan.get("fallback_active", []), row.site})
    route = autopilot.allowed_routes(plan).get(fallback["id"])
    if not route or autopilot.paused(db, route):
        return False
    refused = row.state
    row.state = "email_fallback"
    db.flush()
    autopilot.enqueue(db, p, plan, now())
    if not db.scalar(
        select(autopilot.Outreach.id).where(
            autopilot.Outreach.profile_id == p.id,
            autopilot.Outreach.route_id == route.id,
            autopilot.Outreach.state == "queued",
        )
    ):
        # A hold or an earlier request suppressed the letter. Keep the refusal
        # with the owner. Never show an email that nobody will send.
        row.state = refused
        return False
    db.get(autopilot.Grant, p.id).encrypted = seal(plan, f"grant:{p.id}")
    return True


def finish(db, row, d, rule, msg):
    outcome = msg["signal"]
    require(outcome in SIGNALS)
    if outcome in ("verification_email", "submitted"):
        require(
            d["sent"]
            and d["step"] == len(rule.steps) - 1
            and outcome == ("submitted" if rule.goal == "removal" else rule.goal)
        )
        require(all(i in d["written"] for i, s in enumerate(rule.steps) if s.post or s.get))
        if d["phase"] == "confirm":
            require(d["opened"])
    elif d["sent"]:
        outcome = "uncertain"
    elif outcome == "absent":
        # An empty form page is not a search result.
        require(
            rule.absent
            and all(
                i in d["written"]
                for i, s in enumerate(rule.steps)
                if s.action == "search" and (s.get or s.post)
            )
        )
    row.storage = None
    continuation = outcome == "verification_email" or (
        outcome == "submitted" and rule.confirmation and d["phase"] != "confirm"
    )
    if continuation and msg.get("storage"):
        require(len(json.dumps(msg["storage"])) <= 524288)
        d["storage_id"] = d["id"]
        row.storage = seal(msg["storage"], row.context + ":storage:" + d["id"])
    row.until = now()
    if outcome == "submitted" and d["phase"] == "confirm":
        outcome = "confirmed"
        d["phase"] = "complete"
        d.pop("deadline", None)
    elif outcome == "submitted" and rule.confirmation:
        outcome = "pending_mail"
        d["removal_step"] = d["step"] + 1
        d["deadline"] = d["admitted"] + rule.confirmation.hours * 3600
    if outcome in ("submitted", "confirmed", "absent", "still_listed"):
        d["clear"] = outcome == "absent"
        d["failures"] = 0
        row.until = now() + d["interval"] * ops.DAY
    row.state = outcome
    if outcome == "blocked" and email_fallback(db, row, d):
        outcome = "email_fallback"
    if outcome in ("failed", "blocked", "changed", "interrupted"):
        d["failures"] += 1
        if d["failures"] >= 3:
            row.state = "broken"
    row.transient = None
    attention(
        db,
        row,
        d,
        {
            "verification_email": "confirm",
            "uncertain": "web_uncertain",
            "submitted": None,
            "email_fallback": None,
            "confirmed": None,
            "pending_mail": None,
            "still_listed": None,
            "absent": None,
        }.get(outcome, "web_review"),
    )
    audit(db, d["owner"], row.profile_id, "web." + row.state, row.site)


def handle(db, key, proof, msg):
    row, d, rule = current(db, key, proof)
    result = {}
    op = msg["op"]
    if op == "step":
        i = msg["index"]
        require(i == d["step"] + 1 and i < len(rule.steps))
        step = rule.steps[i]
        if step.action != "goto":
            require(allowed(msg["url"], [step.host]))
            if d["phase"] == "confirm" and step.action != "expect":
                require(
                    d["opened"]
                    and hashlib.sha256(msg["url"].encode()).hexdigest() == d["used_links"][-1]
                )
        if d["phase"] == "confirm" and step.post:
            audit(db, d["owner"], row.profile_id, "web.confirm_form_intent", row.site)
        if step.action == "search":
            audit(db, d["owner"], row.profile_id, "web.search_intent", row.site)
        d["step"] = i
        if step.submit:
            require(not d["sent"] and (d["phase"] != "recheck" or d["clear"]))
            if rule.confirmation:
                from app.visit_mail import binding

                box = binding(db, row.profile_id, d["values"])
                require(all(box[k] == d["box"][k] for k in ("revision", "validity")))
                d["box"] = box
            row.state = "admitted"
            d.update(sent=True, admitted=now())
            audit(db, d["owner"], row.profile_id, "web.intent", row.site)
        result["fields"] = {k: d["values"][k] for k in (*step.fields, *step.corroborate)}
    elif op == "network":
        require(d["step"] >= 0)
        resource(rule, d, msg["request"])
    elif op == "screen":
        reason = msg["reason"]
        require(
            reason in ("watch", "record", "visual", "login", "sms", "call")
            and len(msg["image"]) < 600000
        )
        data = transient(row)
        if reason != "watch":
            require(rule.steps[d["step"]].action in ("captcha", "select_record"))
            if row.state != "waiting":
                attention(db, row, d, "web_visit")
                row.state = "waiting"
            result = data.pop("input", {})
            if reason == "record":
                require(len(msg["choices"]) <= 20)
                data["choices"] = msg["choices"]
        live(row, {**data, "image": msg["image"], "reason": reason})
    elif op == "resume":
        require(row.state == "waiting")
        attention(db, row, d)
        row.state = "admitted" if d["sent"] else "running"
        row.transient = None
    elif op == "adapt":
        step = rule.steps[d["step"]]
        k = msg["field"]
        require(step.action in ("search", "fill") and k in step.labels)
        if d.get("channel") == "mcp":
            live(row, {"field": k, "label": step.labels[k], "id": uid()})
            result = {"wait": True}
    elif op == "challenge":
        step = rule.steps[d["step"]]
        require(step.action == "captcha" and step.frame and step.challenge == "visual")
        if d.get("channel") == "mcp" and d["tries"] < 3 and len(msg["image"]) <= 350000:
            d["tries"] += 1
            live(row, {"agent_image": msg["image"], "id": uid()})
            result = {"wait": True}
        elif d["model"] and d["tries"] < 3 and len(msg["image"]) <= 350000:
            d["tries"] += 1
            live(row, {"challenge": msg["image"], "id": uid()})
            result = {"wait": True}
    elif op == "captcha":
        require(
            rule.steps[d["step"]].action == "captcha" and msg["by"] in ("natural", "owner", "agent")
        )
        d["captcha"] = msg["by"]
    elif op == "result":
        finish(db, row, d, rule, msg)
    else:
        raise ValueError
    save(row, d)
    return result


def recover(db):
    ops.lock_work(db)
    for row in db.scalars(select(WebVisit).where(WebVisit.storage.is_not(None))):
        d = read(row)
        if d["revoked"] or d["expires"] <= now() or d.get("storage_id") != d["id"]:
            row.storage = None
    for row in db.scalars(
        select(WebVisit).where(
            WebVisit.state.in_(("pairing", "paired", "exported", "chrome", "armed")),
            WebVisit.until <= now(),
        )
    ):
        if read(row)["expires"] <= now():
            halt(db, row, "expired")
    for row in db.scalars(
        select(WebVisit).where(
            WebVisit.state.in_(
                (
                    "submitted",
                    "confirmed",
                    "absent",
                    "still_listed",
                    "pending_mail",
                    "blocked",
                    "interrupted",
                )
            ),
            WebVisit.until <= now(),
        )
    ):
        d = read(row)
        if row.state == "pending_mail":
            if now() >= d["deadline"]:
                from app.visit_mail import review

                review(db, row, d, [])
            continue
        if d["mode"] != "standing" or d["revoked"]:
            continue
        try:
            rule = check(db, row, d)
        except HTTPException:
            halt(db, row, "changed")
            continue
        if not rule.absent or not any(s.action == "select_record" for s in rule.steps):
            continue
        if row.state in ("blocked", "interrupted"):
            if d["failures"] >= 3:
                row.state = "broken"
                continue
            if row.until + ops.DAY > now():
                continue
        else:
            d["phase"] = "recheck"
        row.state = "queued"
        d["id"] = uid()
        save(row, d)
    for row in db.scalars(
        select(WebVisit).where(WebVisit.state.in_(BUSY), WebVisit.until <= now())
    ):
        d = read(row)
        row.state = "uncertain" if d["sent"] else "interrupted"
        d["failures"] += 1
        row.until = now()
        row.transient = row.storage = None
        attention(db, row, d, "web_uncertain" if d["sent"] else "web_review")
        save(row, d)


class Choice(identity.Input):
    profile_id: str = Field(max_length=36)
    site: identity.BrokerId


class Approval(Choice):
    verification: auth.Credentials
    digest: str
    details: dict[str, str] = Field(max_length=12, repr=False)
    agree: Literal[True]
    channel: Literal["local", "chrome", "cloud", "cloud_mcp", "mcp"] = "local"
    provider: str = Field(default="", max_length=64, pattern=r"^[A-Za-z0-9 ._-]*$")
    share_values: bool = False
    standing: bool = False
    interval: int = Field(default=90, ge=7, le=365)
    model: str | None = Field(default=None, max_length=36)


class Interaction(Choice):
    attempt: str = Field(max_length=36)
    x: int | None = Field(default=None, ge=0, lt=1000)
    y: int | None = Field(default=None, ge=0, lt=720)
    text: str = Field(default="", max_length=128, repr=False)
    key: Literal["Enter", "Tab", "Backspace"] | None = None
    choice: int | None = Field(default=None, ge=0, lt=20)


@router.get("")
def status(
    profile_id: str,
    user: auth.User = Depends(auth.current_user),
    db: Session = Depends(get_db, scope="function"),
):
    p = identity.access(db, user, profile_id, owner_only=True)
    result = []
    if settings.demo:
        return result
    model = db.get(ai.AIConfig, p.id)
    for rule in PROGRAMS.values():
        row = db.get(WebVisit, (p.id, rule.site))
        try:
            details = scope(db, p, rule)
        except HTTPException:
            details = {}
        d = read(row) if row else {}
        screen = transient(row) if row and row.state in BUSY and row.until > now() else {}
        result.append(
            dict(
                site=rule.site,
                start=rule.start,
                hosts=rule.hosts,
                terms=rule.terms,
                goal=rule.goal,
                qualified=rule.qualified(),
                model=dict(revision=model.revision, provider=model.provider)
                if model and model.enabled and any(s.frame for s in rule.steps)
                else None,
                digest=rule.digest,
                needed=rule.fields,
                disclosures=rule.disclosures(),
                details=details,
                state=row.state if row else "idle",
                mode=d.get("mode"),
                expires=d.get("expires"),
                due=row.until if row else None,
                deadline=d.get("deadline"),
                confirmation=rule.confirmation.model_dump() if rule.confirmation else None,
                step=d.get("step", -1) + 1,
                attempt=d.get("id"),
                screen={k: screen[k] for k in ("image", "reason", "choices") if k in screen},
            )
        )
    return result


@router.post("/approve")
def authorize(
    body: Approval,
    user: auth.User = Depends(auth.current_user),
    db: Session = Depends(get_db, scope="function"),
):
    p = identity.access(db, user, body.profile_id, owner_only=True)
    rule = PROGRAMS.get(body.site)
    require(rule and rule.digest == body.digest and user.mfa_enabled)
    auth.reauthenticate(db, user, body.verification)
    if body.model:
        model = db.get(ai.AIConfig, p.id)
        require(model and model.enabled and model.revision == body.model)
    row = approve(
        db,
        p,
        rule,
        body.details,
        model=body.model,
        mode="standing" if body.standing else "qualification",
        days=365 if body.standing else 1,
        interval=body.interval,
    )
    if body.channel != "local":
        from app.visit_clients import issue

        return issue(db, row, body)
    return {"state": row.state}


@router.post("/input")
def interact(
    body: Interaction,
    user: auth.User = Depends(auth.current_user),
    db: Session = Depends(get_db, scope="function"),
):
    ops.lock_work(db)
    p = identity.access(db, user, body.profile_id, owner_only=True)
    row = db.get(WebVisit, (p.id, body.site))
    require(row and row.state == "waiting" and row.until > now())
    d = read(row)
    require(body.attempt == d["id"])
    check(db, row, d)
    data = transient(row)
    require(data.get("reason") != "watch" and "input" not in data)
    if data.get("reason") == "record":
        require(body.choice is not None and body.choice < len(data["choices"]))
        data["input"] = {"choice": body.choice}
    else:
        require(body.choice is None)
        data["input"] = body.model_dump(include={"x", "y", "text", "key"})
    live(row, data)
    return {"ok": True}


@router.post("/stop")
def revoke(
    body: Choice,
    user: auth.User = Depends(auth.current_user),
    db: Session = Depends(get_db, scope="function"),
):
    ops.lock_work(db)
    p = identity.access(db, user, body.profile_id, owner_only=True)
    row = db.get(WebVisit, (p.id, body.site))
    require(row)
    halt(db, row)
    audit(db, user.id, p.id, "web.revoked", body.site)
    return {"state": row.state}
