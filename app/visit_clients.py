"""One grant, one client. Clients can report an attempt, never establish removal."""

import hashlib
import secrets
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import Field
from sqlalchemy.orm import Session

from app import auth, identity, visits
from app.db import audit, get_db, now
from app.models import WebVisit

router = APIRouter(prefix="/api/visits")


class ClientStep(visits.Choice):
    action: Literal["start", "next", "stop", "report"]
    ticket: str = Field(max_length=64, repr=False)
    index: int = Field(default=-1, ge=-1, lt=50)
    origin: str = Field(default="", max_length=300)
    result: Literal["accepted", "failed", "unsure"] = "unsure"


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def release(db, row, d, rule):
    visits.require(
        row.state in ("pairing", "paired") and d["show"] and not d["sent"] and d["provider"]
    )
    d.update(sent=True, admitted=now())
    row.state = "exported"
    audit(db, d["owner"], row.profile_id, "web.cloud_disclosure", row.site)
    # An outside agent performs these steps only. The emailed follow-up stays here,
    # so its extra details do too.
    used = {k for s in rule.steps for k in (*s.fields, *s.corroborate)}
    # No link, provider API key, profile id or reporting capability in this payload.
    return dict(
        site=row.site,
        expires=d["expires"],
        start=rule.start,
        hosts=rule.hosts,
        steps=[s.model_dump(mode="json", exclude_defaults=True) for s in rule.steps],
        fields={k: v for k, v in d["values"].items() if k in used},
        success=rule.success,
        failure=rule.failure,
        absent=rule.absent,
        instructions="Complete only these approved steps once before expiry. Stop at a login, phone prompt, ambiguity, payment, document request or changed page. Return only accepted, failed or unsure.",
    )


def record(db, row, d, rule, outcome):
    visits.require(outcome in ("accepted", "failed", "unsure"))
    visits.require(row.state in ("exported", "chrome"))
    if outcome == "accepted":
        visits.require(d["sent"] and (row.state == "exported" or d["step"] == len(rule.steps) - 1))
        row.state = "reported"
    else:
        row.state = "uncertain" if d["sent"] else "interrupted"
    d["report"] = outcome
    visits.attention(db, row, d, "web_uncertain" if d["sent"] else "web_review")
    audit(db, d["owner"], row.profile_id, "web.report." + outcome, row.site)


def issue(db, row, body):
    d = visits.read(row)
    rule = visits.check(db, row, d)
    visits.require(row.state == "armed" and not body.standing)
    visits.require(body.channel in rule.channels())
    token = secrets.token_urlsafe(32)
    d.update(
        channel=body.channel, ticket=digest(token), expires=now() + 900, show=body.share_values
    )
    row.until = d["expires"]
    row.state = "pairing"
    if body.channel in ("cloud", "cloud_mcp"):
        visits.require(body.provider.strip() and body.share_values)
        d["provider"] = body.provider.strip()
        packet = release(db, row, d, rule) if body.channel == "cloud" else row.site + ":" + token
    elif body.channel == "chrome":
        packet = dict(profile_id=row.profile_id, site=row.site, ticket=token)
    else:
        visits.require(body.channel == "mcp")
        packet = row.site + ":" + token
    visits.save(row, d)
    return dict(state=row.state, packet=packet, ticket=token if body.channel == "cloud" else None)


@router.post("/client")
def client(
    body: ClientStep,
    user: auth.User = Depends(auth.current_user),
    db: Session = Depends(get_db, scope="function"),
):
    visits.ops.lock_work(db)
    p = identity.access(db, user, body.profile_id, owner_only=True)
    row = db.get(WebVisit, (p.id, body.site))
    visits.require(row and row.state in ("exported", "pairing", "chrome"))
    d = visits.read(row)
    visits.require(
        d.get("channel") in ("chrome", "cloud")
        and secrets.compare_digest(d["ticket"], digest(body.ticket))
    )
    if body.action == "stop":
        visits.halt(db, row)
        return {"state": row.state}
    rule = visits.check(db, row, d)
    visits.available(db, row)
    result = {}
    if body.action == "report":
        record(db, row, d, rule, body.result)
    elif body.action == "start":
        visits.require(row.state == "pairing" and d["channel"] == "chrome")
        row.state = "chrome"
        result["program"] = rule.model_dump(mode="json")
    else:
        visits.require(
            row.state == "chrome" and body.index == d["step"] + 1 and body.index < len(rule.steps)
        )
        step = rule.steps[body.index]
        visits.require(step.action == "goto" or body.origin == "https://" + step.host)
        if step.submit:
            visits.require(not d["sent"])
            d.update(sent=True, admitted=now())
            audit(db, p.owner_id, p.id, "web.intent", row.site)
        d["step"] = body.index
        result["fields"] = {key: d["values"][key] for key in (*step.fields, *step.corroborate)}
    ticket = secrets.token_urlsafe(32)
    d["ticket"] = digest(ticket)
    visits.save(row, d)
    return dict(state=row.state, ticket=ticket, expires=d["expires"], **result)
