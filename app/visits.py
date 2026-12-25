"""Trusted opt-out authority. No transaction spans browser or network I/O."""

import base64
import hashlib
import hmac
import json
import re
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
CHECKS = ("direct", "fresh", "alias", "replacement")
HOLD = (
    "owner_reported",
    "verified_absent",
    "monitor_review",
    "returned",
    "verification_pending",
    "pairing",
    "paired",
    "chrome",
    "exported",
    "reported",
    "dispatched",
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
    "dispatched",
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
        site=row.product,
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
            t = ops.task(db, row.profile_id, "web_visit", row.product, reference=d["id"])
            d["task"] = t.id
        t.reason = reason
        if reason == "web_visit":
            d["interaction_until"] = min(d["expires"], now() + 720)
            t.due_at = d["interaction_until"]
    elif t:
        t.completed_at = now()
        t.active_key = None
        d.pop("task", None)
        d.pop("interaction_until", None)


def halt(db, row, reason="stopped"):
    if row.state == "owner_reported":
        return  # Already revoked. The completed reminder must stay closed on restore.
    d = read(row)
    row.state = (
        "uncertain" if d["sent"] or d.get("episodes") or row.state == "uncertain" else reason
    )
    d["revoked"] = True
    row.transient = row.storage = None
    attention(db, row, d, "web_uncertain" if row.state == "uncertain" else None)
    save(row, d)


def stop(db, bid=None, pid=None):
    from app.models import InspectionRun
    from app.qualification import cancel

    if not bid:
        runs = select(InspectionRun)
        if pid:
            runs = runs.where(InspectionRun.profile_id == pid)
        for run in db.scalars(runs):
            cancel(run)
    q = select(WebVisit)
    if pid:
        q = q.where(WebVisit.profile_id == pid)
    for row in db.scalars(q):
        if not bid or bid in group(row.product):
            halt(db, row)


def values(profile, program, listing=None, *, contact=None):
    fields = identity.identifiers(profile)
    identity.require_adult(fields)
    result = {}
    pilot = program.goal == "request"
    kinds = ("first_name", "last_name", "city", "state", "email") if pilot else program.fields
    for kind in kinds:
        matches = [f["value"] for f in fields if f["kind"] == kind]
        if pilot and kind == "email" and not matches and contact:
            matches = [contact]
        if kind == "alias" and program.monitor and program.monitor.historical:
            names = list(
                dict.fromkeys(
                    f["value"]
                    for f in fields
                    if f["kind"] in ("previous_name", "alias", "maiden_name") and f.get("discover")
                )
            )
            require(1 <= len(names) <= 5 and all(len(name.split()) >= 2 for name in names))
            result.update({f"alias_{n}": v for n, v in enumerate(names[1:], 2)})
            matches = names[:1]
        require(len(matches) == 1)
        if kind == "profile_url":
            require(program.accepts_listing(matches[0]))
        result[kind] = matches[0]
    if pilot and listing is not None:
        require(program.pilot_listing(listing, result))
        result["profile_url"] = listing
    return result


def scope(db, p, recipe, listing=None):
    require(recipe.active())
    for bid in group(recipe.site):
        p = ops.guard(db, p, bid)
    require(not settings.demo and not p.synthetic)
    contact = None
    if recipe.goal == "request":
        from app import autopilot

        box = db.get(autopilot.Mailbox, p.id)
        if box and box.status == "ok":
            config = autopilot.mailbox_settings(box)
            if not config.get("shared_login"):
                contact = config["address"]
    return values(p, recipe, listing, contact=contact)


def effective(d):
    values = dict(d["values"])
    if d.get("listing"):
        values["profile_url"] = d["listing"]
    if d.get("phase") == "replacement":
        values["profile_url"] = d["round"]["candidate"]
    if d.get("phase") == "alias" and d.get("alias_index", 1) > 1:
        values["alias"] = values["alias_" + str(d["alias_index"])]
    return values


def check(db, row, d):
    rule = PROGRAMS.get(row.product)
    require(rule and rule.digest == d["digest"] and not d["revoked"] and d["expires"] > now())
    p = db.get(identity.Profile, row.profile_id)
    require(
        p
        and p.owner_id == d["owner"]
        and scope(db, p, rule, d["values"].get("profile_url")) == d["values"]
    )
    if rule.goal == "request":
        from app.qualification import check_route

        check_route(db, p, rule, d)
    if d["mode"] == "standing":
        require(rule.qualified())
    if d.get("listing"):
        require(rule.monitor and rule.monitor.discover and rule.accepts_listing(d["listing"]))
    if d.get("mandate_id"):
        from app import sending

        sending.check_visit(db, p, row.site, d)
    if d.get("phase") == "confirm":
        from app.visit_mail import binding

        require(rule.confirmation and now() < d["deadline"])
        box = binding(db, row.profile_id, d["values"])
        require(all(box[k] == d["box"][k] for k in ("revision", "validity")))
    return rule


def listing_id(row):
    """The same record in another slug or query order is still the same request."""
    if not row or row.product not in ("peoplefinders", "spokeo"):
        return None
    details = read(row)
    if details.get("record_hold"):
        return details["record_hold"]
    rule = PROGRAMS.get(row.product)
    fields = details["values"]
    url = fields.get("profile_url")
    if (
        not rule
        or rule.digest != details["digest"]
        or not url
        or not rule.pilot_listing(url, fields)
    ):
        return None
    if row.product == "peoplefinders":
        identifier = dict(parse_qsl(url.partition("?")[2]))["id"][2:]
    else:
        identifier = url.rsplit("/", 1)[1][1:]
    value = f"record:v1:{row.profile_id}:{row.product}:{int(identifier)}"
    return hmac.new(settings.key, value.encode(), "sha256").hexdigest()


def purge(db, profile, cutoff):
    """Retire terminal request data without ever releasing an admitted record."""
    for row in db.scalars(select(WebVisit).where(WebVisit.profile_id == profile.id)):
        d = read(row)
        if (
            row.product not in ("peoplefinders", "spokeo")
            or d["expires"] >= cutoff
            or row.state in BUSY
        ):
            continue
        if not d["sent"] and not d.get("episodes") and row.state not in HOLD:
            attention(db, row, d)
            db.delete(row)
        elif row.state == "owner_reported" and d["values"]:
            # A legacy digest without a usable key keeps a product-wide hold.
            d.update(record_hold=listing_id(row), values={})
            d.pop("token_hashes", None)
            row.storage = row.transient = None
            save(row, d)


def distinct(left, right):
    if not left or left.product != right.product:
        return False
    a, b = listing_id(left), listing_id(right)
    return a and b and a != b


def available(db, row):
    holds = ops.delivery_holds(db, row.profile_id, for_browser=True, web_site=row.site)
    require(not holds.intersection(group(row.product)))


def approve(
    db,
    p,
    rule,
    details,
    *,
    mode="qualification",
    days=1,
    interval=90,
    model=None,
    mandate_id=None,
    separate=False,
):
    ops.lock_work(db)
    if rule.goal == "request":
        require(
            mode == "qualification"
            and not mandate_id
            and not model
            and days == 1
            and details.get("profile_url")
        )
    require(
        scope(db, p, rule, details.get("profile_url")) == details
        and (mode == "qualification" or rule.qualified())
    )
    row = db.get(WebVisit, (p.id, rule.site), populate_existing=True)
    key = rule.site
    if separate:
        require(rule.goal == "request")
        require(
            len(
                list(
                    db.scalars(
                        select(WebVisit.site)
                        .where(
                            WebVisit.profile_id == p.id, WebVisit.site.startswith(rule.site + ".")
                        )
                        .limit(32)
                    )
                )
            )
            < 32
        )
        if row and row.state in HOLD + ("armed",):
            key = rule.site + "." + uid()
            row = None
    require(not row or row.state not in HOLD)
    # Resolve the mailbox before adding a new visit. A lookup can autoflush
    # an incomplete row when this is the first approval for the product.
    box = None
    if rule.confirmation:
        from app.visit_mail import binding

        box = binding(db, p.id, details)
    if not row:
        row = WebVisit(profile_id=p.id, site=key)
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
    if rule.goal == "request":
        record = listing_id(row)
        require(record)
        save(row, read(row) | {"record_hold": record})
    db.flush()
    available(db, row)
    audit(db, p.owner_id, p.id, "web.approved", rule.site)
    return row


def fingerprint(confirmation, secret):
    if confirmation.code_field:
        return hmac.new(settings.key, b"removal-code:v1:" + secret.encode(), "sha256").hexdigest()
    return hashlib.sha256(secret.encode()).hexdigest()


def claim(db, key):
    ops.lock_work(db)
    row = db.get(WebVisit, key, populate_existing=True)
    require(row and row.state == "queued" and row.until <= now())
    d = read(row)
    rule = check(db, row, d)
    available(db, row)
    code = None
    if d["phase"] in CHECKS:
        require(rule.monitor and d["mode"] == "standing" and d.get("episodes"))
        rule = rule.observation(d["phase"], effective(d)["profile_url"])
        audit(db, d["owner"], row.profile_id, "web." + d["phase"] + "_intent", row.site)
    if d["phase"] == "confirm":
        link = transient(row).get("link")
        c = rule.confirmation
        require(
            link
            and c.accepts(link)
            and d.get("used_links")
            and fingerprint(c, link) == d["used_links"][-1]
        )
        if c.code_field:
            code, link = link, "https://" + c.host + c.prefix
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
        started=now(),
        step=-1,
        sent=d["phase"] == "confirm",
        visits=0,
        written=[],
        matched=False,
        positive=False,
        loaded=False,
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
        watch=d["mode"] == "qualification" and d["phase"] != "confirm",
        code=code,
        observe=d["phase"] == "recheck" and not d["clear"],
        phase=d["phase"],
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
    if d["phase"] in CHECKS:
        rule = rule.observation(d["phase"], effective(d)["profile_url"])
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


def bound_confirmation(c, d, url):
    if c.code_field:
        return url == "https://" + c.host + c.prefix
    return c.accepts(url) and hashlib.sha256(url.encode()).hexdigest() == d["used_links"][-1]


def resource(rule: Recipe, d, request):
    step = rule.steps[d["step"]]
    url = request["url"]
    method = request["method"]
    require(allowed(url, rule.hosts) and method in ("GET", "POST", "OPTIONS", "HEAD"))
    d["visits"] += 1
    require(d["visits"] <= 500)
    if rule.monitor and d["phase"] != "confirm":
        # The monitor uses static pages and a single, exact GET search. No
        # assets, speculative requests, redirects or cross-session referrers.
        if step.action == "goto":
            require(
                method == "GET"
                and url == (step.url or rule.start)
                and not d["loaded"]
                and not request["body"]
            )
            d["loaded"] = True
            request["headers"] = {}
            return
        require(d["loaded"] and d["step"] not in d["written"])
        require(step.get or (step.submit and d["matched"] and method == "POST"))
    if rule.goal == "request":
        # After release no beacon, resource or redirect can carry form data.
        if any(s.fields for s in rule.steps[: d["step"] + 1]):
            require(method == "POST")
        elif method == "GET" and url == rule.start:
            require(d["step"] == 0 and not d.get("loaded"))
            d["loaded"] = True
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
        fields = [(k, effective(d)[v]) for k, v in step.form_fields.items()]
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
                d["step"] == 0 and not d["opened"] and bound_confirmation(rule.confirmation, d, url)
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

        def outbound(pairs, mapping):
            expected = {k: effective(d)[v] for k, v in mapping.items()}
            if d["phase"] == "confirm" and rule.confirmation.code_field:
                name = rule.confirmation.code_field
                value = dict(pairs).get(name, "")
                require(
                    rule.confirmation.accepts(value)
                    and fingerprint(rule.confirmation, value) == d["used_links"][-1]
                )
                expected[name] = value
            for name in step.tokens:
                token = dict(pairs).get(name)
                require(
                    isinstance(token, str) and re.fullmatch(r"[a-zA-Z0-9_+/=.-]{16,8192}", token)
                )
                require(hashlib.sha256(token.encode()).hexdigest() == d["token_hashes"][name])
                expected[name] = token
            require(len(pairs) == len(expected) and dict(pairs) == expected)
            return expected

        if step.json_fields:
            if step.tokens:
                require(
                    request["headers"].get("content-type", "").split(";")[0].lower()
                    == "application/json"
                )
            pairs = json.loads(raw, object_pairs_hook=list)
            require(isinstance(pairs, list) and raw.lstrip().startswith(b"{"))
            body = outbound(pairs, step.json_fields)
            request["body"] = base64.b64encode(
                json.dumps(body, separators=(",", ":")).encode()
            ).decode()
        elif step.form_fields or (d["phase"] == "confirm" and rule.confirmation.code_field):
            mime = request.get("headers", {}).get("content-type", "").split(";")[0].lower()
            require(mime == "application/x-www-form-urlencoded")
            pairs = parse_qsl(
                raw.decode("ascii"),
                keep_blank_values=True,
                strict_parsing=True,
                errors="strict",
                max_num_fields=16,
            )
            expected = outbound(pairs, step.form_fields)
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


def event(db, row, d, signal):
    at = now()
    d["events"] = [*d.get("events", [])[-95:], dict(at=at, signal=signal)]
    audit(db, d["owner"], row.profile_id, "web." + signal, row.site)


def next_check(row, d, phase, delay, state="queued"):
    d.update(phase=phase, id=uid(), step=-1, sent=False)
    row.state = state
    row.until = now() + delay
    row.transient = row.storage = None


def observe(db, row, d, rule, outcome):
    phase = d["phase"]
    require(not d["sent"] and rule.monitor and phase in CHECKS)
    if outcome not in ("absent", "still_listed"):
        d["failures"] += 1
        event(db, row, d, "inconclusive")
        if d["failures"] >= 3:
            row.state = "monitor_review"
            attention(db, row, d, "check_review")
        else:
            next_check(row, d, "direct", d["failures"] * 3600)
        return
    require(
        d["step"] == len(rule.steps) - 1
        and d["loaded"]
        and (phase in ("direct", "replacement") or 1 in d["written"])
    )
    require(outcome != "absent" or not d.get("positive"))
    event(db, row, d, phase + "_" + outcome)
    if phase == "direct":
        d["round"] = {"at": now()}
    current = d["round"]
    current[phase if phase != "alias" else "alias_" + str(d.get("alias_index", 1))] = outcome
    if outcome == "still_listed":
        # Even if a later alias check fails, this round broke the negative streak.
        d["rounds"] = []
    if now() - current["at"] > 3600:
        next_check(row, d, "direct", 3600)
        return
    if phase == "direct":
        next_check(row, d, "fresh", 5)
        return
    if phase == "fresh" and rule.monitor.alias:
        d["alias_index"] = 1
        next_check(row, d, "alias", 5)
        return
    if phase == "alias" and f"alias_{d['alias_index'] + 1}" in d["values"]:
        d["alias_index"] += 1
        next_check(row, d, "alias", 5)
        return
    if current.get("candidate"):
        require(
            rule.monitor.relist
            and d["clear"]
            and current["direct"] == "absent"
            and current["fresh"] == "still_listed"
        )
        if phase != "replacement":
            next_check(row, d, "replacement", 5)
            return
        if outcome == "still_listed":
            d["history"] = [
                *d.get("history", []),
                dict(listing=d["listing"], rounds=d["verified"], at=now()),
            ]
            d.update(listing=current["candidate"], clear=False, rounds=[], failures=0)
            event(db, row, d, "new_url_return")
            next_check(row, d, "repeat", 5, "returned")
            return
    d["failures"] = 0
    if "still_listed" in current.values():
        returned = d["clear"] and current["direct"] == current["fresh"] == "still_listed"
        if returned:
            event(db, row, d, "returned")
            d.update(clear=False, rounds=[])
            next_check(row, d, "repeat", 5, "returned")
        else:
            # A disagreement can never authorize another request.
            if not d["clear"]:
                d["rounds"] = []
            next_check(row, d, "direct", d["interval"] * ops.DAY, "still_listed")
        return
    rounds = d.get("rounds", [])
    if not rounds or current["at"] - rounds[-1] >= 2 * ops.DAY:
        d["rounds"] = rounds = [*rounds[-1:], now()]
    if len(rounds) == 2:
        if not d["clear"]:
            event(db, row, d, "verified_absent")
            d["verified"] = d.get("verified", 0) + 1
        d["clear"] = True
        next_check(row, d, "direct", d["interval"] * ops.DAY, "verified_absent")
    else:
        next_check(row, d, "direct", 2 * ops.DAY, "verification_pending")


def finish(db, row, d, rule, msg):
    outcome = msg["signal"]
    require(outcome in SIGNALS)
    if d["phase"] in CHECKS:
        observe(db, row, d, rule, outcome)
        return
    if outcome == "dispatched":
        require(
            rule.goal == "request"
            and d["sent"]
            and d["step"] == len(rule.steps) - 1
            and d["step"] - 1 in d["written"]
        )
    elif outcome in ("verification_email", "submitted"):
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
        if rule.monitor and d["mode"] == "standing":
            event(db, row, d, "search_empty")
            next_check(row, d, "direct" if d.get("episodes") else "remove", d["interval"] * ops.DAY)
            return
    row.storage = None
    continuation = outcome == "verification_email" or (
        outcome == "submitted" and rule.confirmation and d["phase"] != "confirm"
    )
    if continuation and msg.get("storage"):
        require(len(json.dumps(msg["storage"])) <= 524288)
        d["storage_id"] = d["id"]
        row.storage = seal(msg["storage"], row.context + ":storage:" + d["id"])
    row.until = now()
    if outcome == "submitted" and d["phase"] != "confirm":
        d["episodes"] = d.get("episodes", 0) + 1
        event(db, row, d, "request_accepted")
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
    if outcome in ("submitted", "confirmed") and rule.monitor and d["mode"] == "standing":
        event(db, row, d, outcome)
        d.update(rounds=[], clear=False)
        next_check(row, d, "direct", 7 * ops.DAY, "verification_pending")
    if outcome == "blocked" and email_fallback(db, row, d):
        outcome = "email_fallback"
    if outcome in ("failed", "blocked", "changed", "interrupted"):
        d["failures"] += 1
        if (
            rule.monitor
            and d["mode"] == "standing"
            and outcome in ("blocked", "interrupted")
            and d["failures"] < 3
        ):
            next_check(row, d, d["phase"], 3600 * d["failures"])
            outcome = "queued"
        elif d.get("episodes"):
            row.state = "monitor_review"
        elif d["failures"] >= 3:
            row.state = "broken"
    row.transient = None
    attention(
        db,
        row,
        d,
        {
            "verification_email": "confirm",
            "dispatched": "confirm",
            "uncertain": "web_uncertain",
            "submitted": None,
            "email_fallback": None,
            "confirmed": None,
            "pending_mail": None,
            "queued": None,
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
            if rule.goal == "request" and step.action != "expect":
                require(msg["url"] == rule.start and d.get("loaded"))
            if d["phase"] == "confirm" and step.action != "expect":
                require(d["opened"] and bound_confirmation(rule.confirmation, d, msg["url"]))
        if d["phase"] == "confirm" and step.post:
            audit(db, d["owner"], row.profile_id, "web.confirm_form_intent", row.site)
        if step.action == "search":
            audit(db, d["owner"], row.profile_id, "web.search_intent", row.site)
        if rule.monitor and d["phase"] != "confirm" and i > 2:
            require(d["matched"])
        d["step"] = i
        if rule.goal == "request" and step.action == "fill":
            hashes = msg.get("token_hashes", {})
            require(
                hashes.keys() == rule.steps[-2].tokens.keys()
                and all(re.fullmatch("[a-f0-9]{64}", h) for h in hashes.values())
            )
            d["token_hashes"] = hashes
        if step.submit:
            require(not d["sent"] and (d["phase"] != "recheck" or d["clear"]))
            if step.tokens:
                hashes = msg.get("token_hashes", {})
                require(
                    hashes.keys() == step.tokens.keys()
                    and all(re.fullmatch("[a-f0-9]{64}", h) for h in hashes.values())
                )
                if rule.goal == "request":
                    require(hashes == d.get("token_hashes"))
                d["token_hashes"] = hashes
            if rule.confirmation:
                from app.visit_mail import binding

                box = binding(db, row.profile_id, d["values"])
                require(all(box[k] == d["box"][k] for k in ("revision", "validity")))
                d["box"] = box
            row.state = "admitted"
            d.update(sent=True, admitted=now())
            audit(db, d["owner"], row.profile_id, "web.intent", row.site)
        result["fields"] = {
            k: effective(d)[k]
            for k in (*step.fields, *step.corroborate)
            if k != "profile_url" or step.action != "select_record" or k in effective(d)
        }
    elif op == "positive":
        require(
            rule.monitor
            and d["phase"] in CHECKS
            and rule.steps[d["step"]].action == "select_record"
        )
        d["rounds"] = []
        d["positive"] = True
    elif op == "candidate":
        listing = msg.get("listing")
        require(
            rule.monitor
            and rule.monitor.relist
            and d["phase"] == "fresh"
            and d["step"] == 2
            and 1 in d["written"]
            and d["clear"]
            and d["round"]["direct"] == "absent"
            and "candidate" not in d["round"]
            and isinstance(listing, str)
            and rule.accepts_listing(listing)
            and listing != d["listing"]
            and len(d.get("history", [])) < 32
        )
        d["round"]["candidate"] = listing
    elif op == "matched":
        require(
            rule.monitor
            and d["phase"] in ("remove", "repeat")
            and d["step"] == 2
            and 1 in d["written"]
            and not d["matched"]
        )
        listing = msg.get("listing")
        require(isinstance(listing, str) and rule.accepts_listing(listing))
        if "profile_url" in effective(d):
            require(listing == effective(d)["profile_url"])
        else:
            require(rule.monitor.discover)
            d["listing"] = listing
        d["matched"] = True
        event(db, row, d, "matched")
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
                    "verification_pending",
                    "verified_absent",
                    "returned",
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
        if rule.monitor and d["phase"] in (*CHECKS, "repeat"):
            row.state = "queued"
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
        if not d["sent"] and d["mode"] == "standing" and d["failures"] < 3:
            next_check(row, d, "direct" if d["phase"] in CHECKS else d["phase"], 60 * d["failures"])
            attention(db, row, d)
            event(db, row, d, "recovered")
        else:
            if not d["sent"] and d.get("episodes"):
                row.state = "monitor_review"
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


class Receipt(Choice):
    attempt: str = Field(max_length=36)
    received: Literal[True]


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
    rows = {r.site: r for r in db.scalars(select(WebVisit).where(WebVisit.profile_id == p.id))}
    for key in sorted(set(PROGRAMS) | rows.keys()):
        row = rows.get(key)
        rule = PROGRAMS.get(row.product if row else key)
        if not rule:
            continue
        try:
            details = scope(db, p, rule)
        except HTTPException:
            details = {}
        d = read(row) if row else {}
        screen = transient(row) if row and row.state in BUSY and row.until > now() else {}
        result.append(
            dict(
                site=rule.site,
                case=key,
                start=rule.start,
                hosts=rule.hosts,
                terms=rule.terms,
                goal=rule.goal,
                qualified=rule.qualified(),
                model=dict(revision=model.revision, provider=model.provider)
                if model and model.enabled and any(s.frame for s in rule.steps)
                else None,
                digest=rule.digest,
                needed=["first_name", "last_name", "city", "state", "email"]
                if rule.goal == "request"
                else sorted(details)
                if details
                else rule.fields,
                relist=bool(rule.monitor and rule.monitor.relist),
                historical=bool(rule.monitor and rule.monitor.historical),
                disclosures=rule.disclosures(),
                discovery=rule.listing_prefix if rule.monitor and rule.monitor.discover else None,
                monitoring=bool(rule.monitor),
                details=details,
                state=row.state if row else "idle",
                mode=d.get("mode"),
                phase=d.get("phase"),
                task=d.get("task"),
                listing=effective(d).get("profile_url")
                if d.get("task") or (row and rule.goal == "request")
                else None,
                episodes=d.get("episodes", 0),
                verified=d.get("verified", 0),
                interventions=d.get("interventions", 0),
                expires=d.get("expires"),
                due=row.until if row else None,
                deadline=d.get("interaction_until") or d.get("deadline"),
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
    # Listing pilots use the inspected, batch-scoped owner endpoint only.
    require(rule.goal != "request" and body.channel in rule.channels())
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
    require(body.attempt == d["id"] and now() < d.get("interaction_until", d["expires"]))
    check(db, row, d)
    data = transient(row)
    require(data.get("reason") != "watch" and "input" not in data)
    if data.get("reason") == "record":
        require(body.choice is not None and body.choice < len(data["choices"]))
        data["input"] = {"choice": body.choice}
    else:
        require(body.choice is None)
        require(
            sum((body.x is not None, body.key is not None, bool(body.text))) == 1
            and (body.x is None) == (body.y is None)
        )
        data["input"] = body.model_dump(include={"x", "y", "text", "key"})
    if d.get("assisted_attempt") != d["id"]:
        d.update(assisted_attempt=d["id"], interventions=d.get("interventions", 0) + 1)
        event(db, row, d, "owner_input")
        save(row, d)
    live(row, data)
    return {"ok": True}


@router.post("/receipt")
def receipt(
    body: Receipt,
    user: auth.User = Depends(auth.current_user),
    db: Session = Depends(get_db, scope="function"),
):
    """Close this reminder only. An owner report never releases a duplicate hold."""
    ops.lock_work(db)
    p = identity.access(db, user, body.profile_id, owner_only=True)
    row = db.get(WebVisit, (p.id, body.site))
    require(row and row.state in ("dispatched", "uncertain", "mail_review"))
    d = read(row)
    require(d["owner"] == user.id and body.attempt == d["id"] and d.get("task"))
    attention(db, row, d)
    row.transient = row.storage = None
    row.state = "owner_reported"
    d.update(revoked=True, interventions=d.get("interventions", 0) + 1)
    d.pop("deadline", None)
    event(db, row, d, "owner_reported")
    save(row, d)
    return {"state": row.state}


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
