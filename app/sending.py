"""Two-person approval for one fixed Autopilot plan. No general profile access."""

import hashlib
import secrets
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import Field
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app import autopilot as mail
from app import jurisdictions, visits
from app import operations as ops
from app.auth import Credentials, User, current_user, reauthenticate
from app.config import settings
from app.crypto import seal, unseal
from app.db import audit, get_db, now, uid
from app.identity import Profile, access, identifiers, require_adult
from app.models import MailMandate, WebVisit

router = APIRouter(prefix="/api/mandates/mail")
TERM = 365 * ops.DAY
AGENT_VERSION = 1
# A personal qualification is insufficient. Review the representative's disclosures
# and terms separately and pin that exact qualified recipe here.
AGENT_RECIPES: dict[str, str] = {}


class Offer(mail.Plan):
    manager: str = Field(min_length=3, max_length=48)
    agent_name: str = Field(min_length=2, max_length=96, pattern=r"^[\p{L}\p{M} .’'-]+$")


class Consent(Offer):
    token: str = Field(min_length=64, max_length=64)
    verification: Credentials
    authorize_agent: bool


class Target(mail.Subject):
    mandate_id: str = Field(max_length=36)


class Accept(Target):
    token: str = Field(min_length=64, max_length=64)
    verification: Credentials
    confirm_identity: bool


def _context(row):
    return f"mandate:{row.id}:{row.profile_id}:{row.manager_profile_id}:{row.granted_at}"


def _details(row):
    return unseal(row.encrypted, _context(row))


def _require(value):
    if not value:
        raise HTTPException(409, "Sending permission is unavailable or changed. Review it again.")


def _parties(db, owner, manager):
    _require(not settings.demo and settings.email and manager and manager.id != owner.id)
    for p in (owner, manager):
        _require(not p.synthetic and p.authorized and not p.suspended)
        require_adult(identifiers(p))
        _require(db.scalar(select(User.id).where(User.id == p.owner_id, User.totp.is_not(None))))


def _scope(plan):
    _require(not plan.get("include_new"))
    for site, entry in plan.get("web", {}).items():
        _require(AGENT_RECIPES.get(site) == entry["digest"])


def _active(db, owner, row):
    _require(row and row.profile_id == owner.id and row.granted_at <= now() < row.granted_at + TERM)
    manager = db.get(Profile, row.manager_profile_id, populate_existing=True)
    _parties(db, owner, manager)
    details = _details(row)
    _require(details["agent"]["version"] == AGENT_VERSION)
    _require(details["agent"]["manager"] == manager.id)
    _require(details["agent"]["policy"] == owner.policy_version)
    return details


def validate(db, owner, plan):
    """Recheck on claim, every SMTP authorization, reminders and replenishment."""
    _require(plan.get("mandate_id") and plan.get("agent"))
    row = db.get(MailMandate, plan["mandate_id"], populate_existing=True)
    details = _active(db, owner, row)
    _require(row.accepted_at and details["digest"] == plan["digest"])
    _require(plan["agent"] == details["agent"])
    _scope(plan)


def check_visit(db, owner, site, data):
    # Avoid standing() here: mail fallback resolution also calls visits.check().
    grant = db.get(mail.Grant, owner.id, populate_existing=True)
    _require(grant and grant.enabled)
    plan = mail.terms(grant)
    _require(plan.get("mandate_id") == data["mandate_id"])
    _require(plan.get("web", {}).get(site, {}).get("digest") == data["digest"])
    validate(db, owner, plan)


def permissions(db, profile):
    result = {"outgoing": [], "incoming": []}
    if settings.demo:
        return result
    for row in db.scalars(
        select(MailMandate).where(
            or_(MailMandate.profile_id == profile.id, MailMandate.manager_profile_id == profile.id),
            MailMandate.granted_at > now() - TERM,
        )
    ):
        outgoing = row.profile_id == profile.id
        peer = db.get(Profile, row.manager_profile_id if outgoing else row.profile_id)
        if not outgoing and (ops.installation(db).stopped or not peer.authorized or peer.suspended):
            continue
        result["outgoing" if outgoing else "incoming"].append(
            {
                "id": row.id,
                "profile_id": row.profile_id,
                "expires_at": row.granted_at + TERM,
                "username": db.get(User, peer.owner_id).username,
                "accepted": bool(row.accepted_at),
            }
        )
    return result


def revoke(db, row, actor):
    if not row:
        return
    grant = db.get(mail.Grant, row.profile_id, populate_existing=True)
    if grant and mail.terms(grant).get("mandate_id") == row.id:
        grant.enabled = False
        for site in mail.terms(grant).get("web", {}):
            visit = db.get(WebVisit, (row.profile_id, site), populate_existing=True)
            if visit and visits.read(visit).get("mandate_id") == row.id:
                visits.halt(db, visit)
    db.delete(row)
    audit(db, actor, row.profile_id, "mail_mandate.revoked", row.id)
    db.flush()


def replace(db, pid, actor):
    revoke(db, db.scalar(select(MailMandate).filter_by(profile_id=pid)), actor)


def withdraw(db, pid, actor):
    for row in db.scalars(
        select(MailMandate).where(
            or_(MailMandate.profile_id == pid, MailMandate.manager_profile_id == pid)
        )
    ).all():
        revoke(db, row, actor)


def _propose(db, user, body):
    p = access(db, user, body.profile_id, owner_only=True)
    ops.lock_work(db)
    p = ops.guard(db, p)
    manager = db.scalar(
        select(Profile)
        .join(User, User.id == Profile.owner_id)
        .where(User.username == body.manager.strip().lower())
    )
    _parties(db, p, manager)
    current = db.get(mail.Grant, p.id)
    if current and current.enabled:
        raise HTTPException(409, "Pause your current plan before delegating a new one.")
    if body.include_new or body.challenge_help:
        raise HTTPException(422, "Choose fixed recipients and leave automated challenge help off.")
    if any(site not in AGENT_RECIPES for site in body.web_sites):
        raise HTTPException(422, "Only web forms reviewed for agent use can be delegated.")
    name = " ".join(body.agent_name.split())
    _require(len(name) >= 2 and any(c.isalpha() for c in name))
    agent = {
        "manager": manager.id,
        "policy": p.policy_version,
        "name": name,
        "date": datetime.fromtimestamp(now(), UTC).date().isoformat(),
        "version": AGENT_VERSION,
    }
    choices = body.model_dump(include=set(mail.Plan.model_fields))
    plan, fields, sender = mail._proposal(db, p, body, agent=agent)
    _scope(plan)
    return p, choices, plan, fields, sender


@router.post("/preview")
def preview(
    body: Offer, user: User = Depends(current_user), db: Session = Depends(get_db, scope="function")
):
    p, _, plan, fields, sender = _propose(db, user, body)
    return mail.preview_data(db, p, plan, fields, sender)


def _receipt(row, plan, fields, sender):
    agent = plan["agent"]
    person = mail.full_name(fields)
    expiry = datetime.fromtimestamp(row.granted_at + TERM, UTC).date().isoformat()
    rule = jurisdictions.get(plan["jurisdiction"])
    groups = (
        ", ".join(g for g in plan["groups"] if not (g == "filed" and plan.get("skip_drop_filed")))
        or "web only"
    )
    sites = ", ".join(plan.get("web", {})) or "none"
    scope = (
        "a one-time pilot"
        if plan.get("pilot")
        else f"recurring requests every {plan['repeat_days']} days"
    )
    return (
        f"Authorized agent permission\n\nOn {agent['date']}, I, {person}, authorized {agent['name']} "
        f"to submit deletion and opt-out requests on my behalf through {sender}. "
        f"This covers {scope} for the approved list of {len(plan['routes'])} contacts "
        f"({groups}). Approved sites include {sites}. Jurisdiction selected — {rule.name}. "
        f"Permission expires by {expiry} UTC and may be revoked earlier.\n\n"
        "Broker receiving this copy ____________________\n"
        "Signature ____________________    Date ____________________\n\n"
        "Confirm permission is still active before use. Check the broker's proof requirements."
    )


@router.post("")
def authorize(
    body: Consent,
    user: User = Depends(current_user),
    db: Session = Depends(get_db, scope="function"),
):
    p, choices, plan, fields, sender = _propose(db, user, body)
    _require(body.authorize_agent and plan["digest"] == body.token)
    reauthenticate(db, user, body.verification)
    replace(db, p.id, user.id)
    code = secrets.token_urlsafe(32)
    row = MailMandate(
        id=uid(),
        profile_id=p.id,
        manager_profile_id=plan["agent"]["manager"],
        revocation_digest=hashlib.sha256(code.encode()).hexdigest(),
        granted_at=now(),
    )
    plan["mandate_id"] = row.id
    plan["digest"] = mail.digest(fields, sender, plan)
    row.encrypted = seal(
        {"choices": choices, "agent": plan["agent"], "digest": plan["digest"]}, _context(row)
    )
    db.add(row)
    audit(db, user.id, p.id, "mail_mandate.granted", row.id)
    return {"id": row.id, "code": code, "permission": _receipt(row, plan, fields, sender)}


def _review(db, user, body, *, manager_only=False):
    ops.lock_work(db)
    row = db.get(MailMandate, body.mandate_id, populate_existing=True)
    if not row or row.profile_id != body.profile_id:
        raise HTTPException(404, "Sending plan unavailable")
    p = db.get(Profile, row.profile_id)
    manager = db.get(Profile, row.manager_profile_id)
    if user.id != manager.owner_id and (manager_only or user.id != p.owner_id):
        raise HTTPException(404, "Sending plan unavailable")
    p = ops.guard(db, p)
    details = _active(db, p, row)
    choices = mail.Plan.model_validate(details["choices"])
    plan, fields, sender = mail._proposal(db, p, choices, agent=details["agent"], mandate_id=row.id)
    _require(plan["digest"] == details["digest"])
    _scope(plan)
    return p, row, plan, fields, sender


@router.post("/review")
def review(
    body: Target,
    user: User = Depends(current_user),
    db: Session = Depends(get_db, scope="function"),
):
    p, row, plan, fields, sender = _review(db, user, body)
    return mail.preview_data(db, p, plan, fields, sender) | {
        "accepted": bool(row.accepted_at),
        "name": plan["agent"]["name"],
        "daily": plan["daily"],
        "repeat_days": None if plan.get("pilot") else plan["repeat_days"],
        "skip_drop_filed": plan.get("skip_drop_filed", False),
        "permission": _receipt(row, plan, fields, sender),
    }


@router.post("/accept")
def accept(
    body: Accept,
    user: User = Depends(current_user),
    db: Session = Depends(get_db, scope="function"),
):
    p, row, plan, _, sender = _review(db, user, body, manager_only=True)
    _require(body.confirm_identity and not row.accepted_at and body.token == plan["digest"])
    current = db.get(mail.Grant, p.id)
    _require(not current or not current.enabled)
    reauthenticate(db, user, body.verification)
    row.accepted_at = now()
    db.flush()
    mail.activate(db, user, p, plan, sender)
    audit(db, user.id, p.id, "mail_mandate.accepted", row.id)
    return {"ok": True}
