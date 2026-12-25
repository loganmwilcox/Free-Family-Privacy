"""One approval, then standing requests. Consent, ledger and API. No network access here.

The courier process performs delivery. See docs/security/threat-model.md before
changing who can receive a request, what it discloses or when it repeats.
"""

import hashlib
import json
import re
from collections import Counter
from datetime import UTC, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import BigInteger, ForeignKey, Text, UniqueConstraint, func, select, update
from sqlalchemy.orm import Mapped, Session, mapped_column

from app import ai, drop, jurisdictions, notify, routes
from app import operations as ops
from app.auth import Credentials, User, current_user, reauthenticate
from app.config import settings
from app.crypto import seal, unseal
from app.db import Base, audit, get_db, now, uid
from app.identity import Profile, access, identifiers, require_adult
from app.models import Task
from app.operations import DAY

router = APIRouter(prefix="/api/autopilot")
LETTER_VERSION = "2026-12-21"
REMIND_AFTER = 45 * DAY
NAMES = ("name", "first_name", "middle_name", "last_name")
SHAREABLE = (
    *NAMES,
    "previous_name",
    "maiden_name",
    "previous_last_name",
    "alias",
    "email",
    "phone",
    "address",
    "city",
    "state",
)
LABELS = {
    "previous_name": "Previous name",
    "maiden_name": "Maiden name",
    "previous_last_name": "Previous last name",
    "alias": "Also known as",
    "email": "Email",
    "phone": "Phone",
    "address": "Address",
    "city": "City",
    "state": "State",
}
# States of one request. "done" is what a broker said, never verified absence.
WAITING = ("sent", "acknowledged")
ATTENTION = ("needs_you", "denied")
SETTLED = ("done", "no_record", "resolved")


class Mailbox(Base):
    __tablename__ = "mailboxes"
    profile_id: Mapped[str] = mapped_column(
        ForeignKey("profiles.id", ondelete="CASCADE"), primary_key=True
    )
    encrypted: Mapped[str] = mapped_column(Text)
    revision: Mapped[str] = mapped_column(default=uid)
    status: Mapped[str] = mapped_column(default="pending")  # pending | ok | failed
    error: Mapped[str | None]
    retry_at: Mapped[int] = mapped_column(BigInteger, default=0)
    checked_at: Mapped[int | None] = mapped_column(BigInteger)
    validity: Mapped[int | None] = mapped_column(BigInteger)
    cursor: Mapped[int] = mapped_column(BigInteger, default=0)
    spam_validity: Mapped[int | None] = mapped_column(BigInteger)
    spam_cursor: Mapped[int] = mapped_column(BigInteger, default=0)


class Grant(Base):
    __tablename__ = "autopilot_grants"
    profile_id: Mapped[str] = mapped_column(
        ForeignKey("profiles.id", ondelete="CASCADE"), primary_key=True
    )
    enabled: Mapped[bool] = mapped_column(default=False)
    granted_at: Mapped[int] = mapped_column(BigInteger)
    summary_at: Mapped[int] = mapped_column(BigInteger)
    next_send_at: Mapped[int] = mapped_column(BigInteger, default=0)
    encrypted: Mapped[str] = mapped_column(Text)


class Outreach(Base):
    """One request per adult, mailbox and cycle, even after replay or a crash."""

    __tablename__ = "outreach"
    __table_args__ = (UniqueConstraint("profile_id", "route_id", "cycle"),)
    id: Mapped[str] = mapped_column(primary_key=True, default=uid)
    profile_id: Mapped[str] = mapped_column(
        ForeignKey("profiles.id", ondelete="CASCADE"), index=True
    )
    route_id: Mapped[str]
    cycle: Mapped[int] = mapped_column(default=1)
    state: Mapped[str] = mapped_column(default="queued", index=True)
    created_at: Mapped[int] = mapped_column(BigInteger, default=now)
    due_at: Mapped[int] = mapped_column(BigInteger)
    claimed_at: Mapped[int | None] = mapped_column(BigInteger)
    sent_at: Mapped[int | None] = mapped_column(BigInteger)
    reminded_at: Mapped[int | None] = mapped_column(BigInteger)
    reply_at: Mapped[int | None] = mapped_column(BigInteger)
    attempts: Mapped[int] = mapped_column(default=0)
    encrypted: Mapped[str] = mapped_column(Text)

    @property
    def context(self):
        return f"outreach:{self.profile_id}:{self.id}"


class GuidedCheck(Base):
    __tablename__ = "guided_checks"
    profile_id: Mapped[str] = mapped_column(
        ForeignKey("profiles.id", ondelete="CASCADE"), primary_key=True
    )
    broker_id: Mapped[str] = mapped_column(primary_key=True)
    done_at: Mapped[int] = mapped_column(BigInteger)
    due_at: Mapped[int] = mapped_column(BigInteger)


# Mail providers that still accept an app password. Hosts are fixed here.
PROVIDERS = {
    "gmail": ("imap.gmail.com", "smtp.gmail.com", 465, ("gmail.com", "googlemail.com")),
    "icloud": ("imap.mail.me.com", "smtp.mail.me.com", 587, ("icloud.com", "me.com", "mac.com")),
    "yahoo": ("imap.mail.yahoo.com", "smtp.mail.yahoo.com", 465, ("yahoo.com", "ymail.com")),
    "aol": ("imap.aol.com", "smtp.aol.com", 465, ("aol.com",)),
    "fastmail": ("imap.fastmail.com", "smtp.fastmail.com", 465, ("fastmail.com",)),
    "zoho": ("imap.zoho.com", "smtp.zoho.com", 465, ("zohomail.com",)),
}
UNSUPPORTED = ("outlook.com", "hotmail.com", "live.com", "msn.com", "proton.me", "protonmail.com")

Address = Annotated[
    str,
    Field(
        max_length=254,
        pattern=r"^[A-Za-z0-9_.+-]{1,64}@(?:[A-Za-z0-9][A-Za-z0-9-]{0,62}\.)+[A-Za-z]{2,63}$",
    ),
]
Host = Annotated[
    str,
    Field(max_length=253, pattern=r"^(?:[a-z0-9][a-z0-9-]{0,62}\.)+[a-z]{2,63}$"),
]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)


class Subject(Strict):
    profile_id: str = Field(max_length=36)


class Connect(Subject):
    address: Address
    password: str | None = Field(
        default=None, min_length=1, max_length=256, pattern=r"^[ -~]+$", repr=False
    )
    provider: Literal[
        "auto", "gmail", "icloud", "yahoo", "aol", "fastmail", "zoho", "custom", "outlook"
    ] = "auto"
    imap_host: Host | None = None
    smtp_host: Host | None = None
    smtp_port: Literal[465, 587] = 465
    shared_inbox: bool = False


class Plan(Subject):
    fields: list[Annotated[str, Field(max_length=36)]] = Field(max_length=32)
    groups: list[Literal["filed", "corroborated", "listed", "europe"]] = Field(
        min_length=1, max_length=4
    )
    web_sites: list[Annotated[str, Field(max_length=64)]] = Field(
        default_factory=list, max_length=32
    )
    challenge_help: bool = False
    include_new: bool = False
    skip_drop_filed: bool = False
    summary: bool = True
    daily: int = Field(default=40, ge=5, le=100)
    repeat_days: Literal[90, 180, 365] = 180
    jurisdiction: str = Field(default="voluntary", max_length=16)
    warmup: bool = True
    # None is the existing recurring group plan. An empty pilot must never fall back to it.
    pilot: list[Annotated[str, Field(max_length=32)]] | None = Field(
        default=None, min_length=1, max_length=3
    )


class Setup(Subject):
    action: Literal["finish", "save"]
    draft: Plan | None = None


class Approve(Plan):
    verification: Credentials | None = None
    token: str = Field(min_length=64, max_length=64)


class Switch(Subject):
    enabled: bool


class Settle(Subject):
    action: Literal["resolve", "skip", "retry", "reopen"]


class Done(Subject):
    broker_id: str = Field(max_length=128)
    done: bool


def _values(profile: Profile, ids: list[str]) -> list[dict]:
    """Resolve chosen identifiers now, from the vault. Never trust stored copies."""
    vault = {f["id"]: f for f in identifiers(profile)}
    require_adult(list(vault.values()))
    if len(set(ids)) != len(ids) or any(
        i not in vault or vault[i]["kind"] not in SHAREABLE for i in ids
    ):
        raise HTTPException(409, "Your details changed. Review Autopilot before it continues.")
    order = {kind: i for i, kind in enumerate(SHAREABLE)}
    return sorted(
        ({k: vault[i][k] for k in ("id", "kind", "value")} for i in ids),
        key=lambda f: (order[f["kind"]], f["value"]),
    )


def full_name(fields: list[dict]) -> str:
    by_kind = {}
    for f in fields:
        by_kind.setdefault(f["kind"], f["value"])
    if "name" in by_kind and len(by_kind["name"].split()) > 1:
        return by_kind["name"]
    if by_kind.get("first_name") and by_kind.get("last_name"):
        return " ".join(
            by_kind[k] for k in ("first_name", "middle_name", "last_name") if by_kind.get(k)
        )
    raise HTTPException(422, "Choose your full name so brokers can find your record.")


def digest(fields: list[dict], sender: str, plan: dict) -> str:
    """What an adult approved. Any change here needs a new approval."""
    material = {
        "letter": LETTER_VERSION,
        "sender": sender.lower(),
        "fields": [[f["id"], f["kind"], f["value"]] for f in fields],
        "groups": sorted(plan["groups"]),
        "include_new": plan["include_new"],
        "repeat_days": plan["repeat_days"],
        "daily": plan["daily"],
        "summary": plan["summary"],
        "routes": sorted(plan["routes"]),
        "scope": plan.get("scope"),
        "existing": plan.get("existing"),
    }
    material |= {
        k: plan[k]
        for k in (
            "jurisdiction",
            "warmup",
            "pilot",
            "mailbox_revision",
            "web",
            "skip_drop_filed",
            "drop_revision",
            "agent",
            "mandate_id",
        )
        if k in plan
    }
    rule = jurisdictions.get(plan.get("jurisdiction"))
    if rule.code != "voluntary":
        # A corrected citation is a different letter.
        material["law"] = [rule.law, rule.citation, rule.response_days]
    return hashlib.sha256(json.dumps(material, sort_keys=True).encode()).hexdigest()


def subject_line(reference: str, agent=None) -> str:
    if agent:
        return f"Authorized agent privacy request [FP-{reference}]"
    return f"Privacy request: delete my data and opt me out [FP-{reference}]"


def letter(
    names,
    fields: list[dict],
    sender: str,
    *,
    reminder: str | None = None,
    jurisdiction: str = "voluntary",
    agent: dict | None = None,
) -> str:
    person = full_name(fields)
    lines = [f"Name: {person}", f"Email: {sender}"]
    seen = {sender.lower()}
    for f in fields:
        if f["kind"] in NAMES or f["value"].lower() in seen:
            continue
        seen.add(f["value"].lower())
        lines.append(f"{LABELS[f['kind']]}: {f['value']}")
    brands = ", ".join(names[:6]) + (" and affiliated brands" if len(names) > 6 else "")
    if agent:
        rule = jurisdictions.get(jurisdiction)
        basis = (
            f"The person I represent has confirmed eligibility under {rule.law} ({rule.citation})."
            if rule.code != "voluntary"
            else "Please honor this request voluntarily wherever no law applies."
        )
        return "\n".join(
            [
                "Hello,",
                "",
                *([f"This follows our request of {reminder}."] if reminder else []),
                f"I am {agent['name']}, the authorized household agent for {person}.",
                f"{person} gave me documented permission on {agent['date']} to submit this request.",
                f"For {brands}, please delete their personal information, stop selling or sharing it,",
                "and opt them out of future collection. Keep only what is needed to honor this request.",
                basis,
                "",
                "Details to locate their record:",
                *lines,
                "",
                "Use these details only for this request. Reply to this address with the outcome",
                "or instructions for providing any required proof securely.",
                "",
                "Thank you,",
                agent["name"],
                f"Authorized agent for {person}",
                "",
            ]
        )
    opening = (
        f"I wrote to you on {reminder} and have not received an outcome. My request is below."
        if reminder
        else "I am writing on my own behalf about my personal information."
    )
    return "\n".join(
        [
            "Hello,",
            "",
            opening,
            "",
            f"For {brands}, please:",
            "",
            "1. Delete the personal information you hold about me.",
            "2. Stop selling and sharing it, and opt me out of future collection.",
            "3. Keep only the minimum needed to honor this request.",
            "4. Reply to this email with the outcome.",
            "",
            jurisdictions.clause(jurisdiction),
            "",
            "Details to find my record:",
            *lines,
            "",
            "Use these details only for this request. Please do not add me to a mailing list or",
            "create an account. If you cannot find a match, please say so.",
            "",
            "Thank you,",
            person,
            "",
        ]
    )


def daily_cap(plan: dict, started: int, at: int) -> int:
    """Ramp up over four days so a fresh mailbox is not throttled as spam."""
    if not plan.get("warmup", True) or at >= started + 4 * DAY:
        return plan["daily"]
    return min(plan["daily"], 10 if at < started + 2 * DAY else 20)


def warm_from(grant: Grant, plan: dict) -> int:
    return plan.get("warm_from", grant.granted_at)


def sending_days(count: int, plan: dict, started: int, at: int) -> int:
    days = 0
    while count > 0:
        count -= daily_cap(plan, started, at + days * DAY)
        days += 1
    return days


def overdue(row: Outreach, plan: dict, at: int) -> bool:
    limit = jurisdictions.get(plan.get("jurisdiction")).response_days * DAY
    return row.state in WAITING and bool(row.sent_at) and row.sent_at <= at - limit


def _selected(groups) -> list[str]:
    return sorted(r.id for r in routes.book().values() if r.group in groups)


def mailbox_settings(row: Mailbox) -> dict:
    return unseal(row.encrypted, f"mailbox:{row.profile_id}:{row.revision}")


def terms(row: Grant) -> dict:
    return unseal(row.encrypted, f"grant:{row.profile_id}")


def standing(db: Session, profile: Profile) -> tuple[dict, list[dict], str]:
    """The current, still-valid approval, or 409. Call in every sending transaction."""
    grant = db.get(Grant, profile.id)
    box = db.get(Mailbox, profile.id)
    if not grant or not grant.enabled or not box:
        raise HTTPException(409, "Autopilot is off")
    if now() >= grant.granted_at + 365 * DAY:
        raise HTTPException(409, "Your year of approval has ended. Review your plan again.")
    plan = terms(grant)
    fields = _values(profile, plan["fields"])
    if "scope" not in plan or "existing" not in plan:
        raise HTTPException(
            409, "Review the updated destination controls and approve the letter again."
        )
    if plan.get("mailbox_revision") != box.revision:
        raise HTTPException(409, "Review this mailbox connection and approve the letter again.")
    sender = mailbox_settings(box)["address"]
    if digest(fields, sender, plan) != plan["digest"]:
        raise HTTPException(409, "Your details changed. Review Autopilot before it continues.")
    if plan.get("skip_drop_filed") and (
        plan.get("jurisdiction") != "CA"
        or plan.get("pilot") is not None
        or drop.revision(db, profile.id) != plan.get("drop_revision")
    ):
        raise HTTPException(409, "Your DROP filing changed. Review your mail plan again.")
    if "agent" in plan or "mandate_id" in plan:
        from app import sending

        sending.validate(db, profile, plan)
    if plan.get("fallback_active"):
        # An approved mail plan can outlive an individual visit (e.g. a budget edit).
        plan["fallback_active"] = [
            site
            for site in plan["fallback_active"]
            if _live_fallback(db, profile.id, site, plan["web"].get(site))
        ]
    return plan, fields, sender


def _live_fallback(db, pid, site, entry):
    from app import visits

    row = db.get(visits.WebVisit, (pid, site), populate_existing=True)
    if not entry or not row or row.state != "email_fallback":
        return False
    d = visits.read(row)
    if (
        d["mode"] != "standing"
        or d["sent"]
        or d["phase"] != "remove"
        or d["digest"] != entry["digest"]
        or d["values"] != entry["details"]
    ):
        return False
    try:
        visits.check(db, row, d)
    except HTTPException:
        return False
    return True


def route_scope(route: routes.Route) -> str:
    facts = [route.mailbox, route.brokers, route.names, route.group, route.filings]
    return hashlib.sha256(json.dumps(facts).encode()).hexdigest()


def _fallback(site, rule, route):
    from app.visits import group

    if (
        route
        and rule
        and rule.site == site
        and rule.goal == "removal"
        and route.covers_target(site, group(site))
        and rule.mail_scope == route_scope(route)
    ):
        return dict(
            id=route.id, mailbox=route.mailbox, scope=rule.mail_scope, names=list(route.names)
        )
    return None


def allowed_routes(plan: dict) -> dict[str, routes.Route]:
    """Approved mailboxes that still ship. New ones join only with the adult's opt-in."""
    known = set(plan["routes"])
    from app.visits import PROGRAMS, group

    covered = {bid for site in plan.get("web", {}) for bid in group(site)}
    if plan.get("pilot") is not None:
        if plan.get("skip_drop_filed"):
            return {}
        return {
            key: route
            for key in plan["pilot"]
            if key in known
            and (route := routes.book().get(key))
            and route.group == "filed"
            and route.filings
            and plan["scope"].get(key) == route_scope(route)
        }
    # Re-evaluate the target, including for a validly sealed pre-fix plan.
    fallbacks = set()
    reserved = set()
    for site, entry in plan.get("web", {}).items():
        saved = entry.get("fallback")
        if not saved:
            continue
        key = saved["id"]
        reserved.add(key)
        rule = PROGRAMS.get(site)
        if (
            site in plan.get("fallback_active", [])
            and rule
            and rule.digest == entry["digest"]
            and rule.qualified()
            and saved == _fallback(site, rule, routes.book().get(key))
        ):
            fallbacks.add(key)
    existing = set(plan.get("existing", []))
    scopes = plan.get("scope", {})
    return {
        key: route
        for key, route in routes.book().items()
        if route.group in plan["groups"]
        and not (plan.get("skip_drop_filed") and route.group == "filed")
        and (
            key in fallbacks
            or (
                key not in reserved
                and not covered.intersection(route.brokers)
                and (key in known or plan["include_new"])
                and (
                    scopes.get(key) == route_scope(route)
                    or (
                        key not in known
                        and key not in scopes
                        and not existing.intersection(route.brokers)
                    )
                )
            )
        )
    }


def paused(db: Session, route: routes.Route) -> bool:
    from app.cases import scope

    stops = set(json.loads(ops.installation(db).paused))
    return any(stops.intersection(scope(bid)) for bid in route.brokers)


def held_brokers(db, pid, *, exclude=None):
    """An unresolved request also blocks other mailboxes and later cycles."""
    return ops.delivery_holds(db, pid, exclude=exclude)


def matches_scope(row, route):
    details = unseal(row.encrypted, row.context)
    return (
        row.route_id == route.id
        and details.get("scope") == route_scope(route)
        and details.get("brokers") == list(route.brokers)
    )


def enqueue(db: Session, profile: Profile, plan: dict, at: int) -> int:
    """Create missing requests and start the next cycle when it is due."""
    latest, contacted = {}, {}
    held = ops.nonmail_holds(db, profile.id)
    previous = {}
    prior_brokers = set()
    for row in db.scalars(
        select(Outreach).where(Outreach.profile_id == profile.id).order_by(Outreach.cycle)
    ):
        latest[row.route_id] = row
        details = unseal(row.encrypted, row.context)
        previous[row.route_id] = details
        prior_brokers.update(details["brokers"])
        if row.state in {"sending", "uncertain", *ATTENTION}:
            held.update(details["brokers"])
        if row.sent_at and row.state != "bounced":
            for bid in details["brokers"]:
                contacted[bid] = max(contacted.get(bid, 0), row.sent_at)
    created = 0
    repeat = plan["repeat_days"] * DAY
    ordered = sorted(allowed_routes(plan).values(), key=lambda r: (r.rank, r.names[0], r.id))
    for position, route in enumerate(ordered):
        row = latest.get(route.id)
        if plan.get("pilot") and (row or prior_brokers.intersection(route.brokers)):
            continue  # A pilot is one initial request, never a later cycle or moved contact.
        if held.intersection(route.brokers):
            continue
        if route.id not in plan["routes"] and (
            (row and previous[row.route_id].get("scope") != route_scope(route))
            or (not row and prior_brokers.intersection(route.brokers))
        ):
            continue
        if row:
            if row.state in ("queued", "sending", "skipped", "bounced", "uncertain", *ATTENTION):
                continue
            if not row.sent_at or at < row.sent_at + repeat:
                continue
        elif any(at < contacted.get(bid, -repeat) + repeat for bid in route.brokers):
            continue  # The contact moved. This broker already has a current request.
        if row:
            close_task(db, row)  # The new request replaces any open question.
        entry = Outreach(
            id=uid(),
            profile_id=profile.id,
            route_id=route.id,
            cycle=row.cycle + 1 if row else 1,
            created_at=at,
            due_at=at - len(ordered) + position,  # Ready now, most exposed first.
            state="queued",
        )
        entry.encrypted = seal(
            {
                "brokers": list(route.brokers),
                "names": list(route.names),
                "scope": route_scope(route),
                "reply": None,
            },
            entry.context,
        )
        db.add(entry)
        created += 1
    db.flush()
    return created


def note_reply(
    db: Session,
    row: Outreach,
    category: str,
    sender: str,
    at: int,
    *,
    summary: str | None = None,
    action_type: str | None = None,
    portal_url: str | None = None,
    expires_at: int | None = None,
    ai_used: bool = False,
    ticket: str | None = None,
) -> bool:
    """Apply one correlated reply. Later mail cannot undo an outcome with a receipt.

    Returns True when this reply newly requires the adult's attention.
    """
    outcome = {
        "done": "done",
        "no_record": "no_record",
        "needs_you": "needs_you",
        "denied": "denied",
        "bounced": "bounced",
        "acknowledged": "acknowledged",
    }[category]
    details = unseal(row.encrypted, row.context)
    # A mailbox-level claim has no per-product proof. Keep the original report
    # sealed, but never settle every sibling from one unscoped reply.
    previous = details.get("reply") or {}
    if row.state in ("skipped", "queued", "resolved"):
        return False
    if outcome == "acknowledged" and row.state not in (
        "sent",
        "acknowledged",
        "sending",
        "uncertain",
    ):
        return False
    if outcome == "bounced" and row.state in SETTLED + ATTENTION:
        return False
    if (ticket and previous.get("ticket") and previous["ticket"] != ticket) or (
        row.state in ("denied", "done", "no_record")
        and outcome in ("denied", "done", "no_record")
        and row.state != outcome
    ):
        outcome, action_type = "needs_you", "scope_review"
    disputed = details.get("disputed") or previous.get("action_type") in (
        "partial",
        "scope_review",
    )
    if disputed and row.state == "needs_you" and outcome == "acknowledged":
        return False
    if outcome in ("done", "no_record") and (len(details["brokers"]) > 1 or disputed):
        outcome = "needs_you"
        action_type = "scope_review"
    if disputed or action_type in ("partial", "scope_review"):
        # A later question or refusal replaces the shown reply, never this fact.
        details["disputed"] = True
    reply_record: dict = {"from": sender, "category": category, "at": at}
    if previous.get("ticket") or ticket:
        reply_record["ticket"] = previous.get("ticket") or ticket
    if summary:
        reply_record["summary"] = summary[:240]
    if action_type and action_type != "none":
        reply_record["action_type"] = action_type
    if portal_url:
        reply_record["portal_url"] = portal_url[:512]
    if expires_at:
        reply_record["expires_at"] = expires_at
    if ai_used:
        reply_record["ai_used"] = True
    details["reply"] = reply_record
    row.encrypted = seal(details, row.context)
    row.reply_at = at
    if row.state in ("uncertain", "sending"):
        audit(db, None, row.profile_id, "autopilot.reply_held", row.id)
        return False
    was = row.state
    row.state = outcome
    newly_needs = outcome in ATTENTION and was not in ATTENTION
    if newly_needs:
        ops.task(db, row.profile_id, "autopilot_reply", details["brokers"][0], reference=row.id)
    elif outcome not in ATTENTION:
        close_task(db, row)
    audit(db, None, row.profile_id, "autopilot." + outcome, row.id)
    return newly_needs


def close_task(db: Session, row: Outreach):
    for task in db.scalars(
        select(Task).where(
            Task.profile_id == row.profile_id,
            Task.kind == "autopilot_reply",
            Task.active_key.endswith("/" + row.id),
        )
    ):
        task.completed_at, task.active_key = now(), None


def counts(db: Session, pid: str) -> dict:
    """Brokers by the state of their latest request."""
    newest = (
        select(Outreach.route_id, func.max(Outreach.cycle).label("cycle"))
        .where(Outreach.profile_id == pid)
        .group_by(Outreach.route_id)
        .subquery()
    )
    states = Counter(
        db.scalars(
            select(Outreach.state)
            .join(
                newest,
                (newest.c.route_id == Outreach.route_id) & (newest.c.cycle == Outreach.cycle),
            )
            .where(Outreach.profile_id == pid)
        )
    )
    review = db.scalar(
        select(func.count())
        .select_from(Outreach)
        .where(Outreach.profile_id == pid, Outreach.state.in_((*ATTENTION, "uncertain")))
    )
    sent = db.scalar(
        select(func.count())
        .select_from(Outreach)
        .where(Outreach.profile_id == pid, Outreach.sent_at.is_not(None))
    )
    return {
        "total": sum(states.values()),
        "queued": states["queued"] + states["sending"],
        "waiting": sum(states[s] for s in WAITING),
        "settled": sum(states[s] for s in SETTLED),
        "attention": sum(states[s] for s in ATTENTION),
        "undelivered": states["bounced"] + states["uncertain"],
        "skipped": states["skipped"],
        "sent_ever": sent,
        "review": review + states["bounced"],
    }


def overview(db: Session, profile: Profile) -> dict:
    grant = db.get(Grant, profile.id)
    box = db.get(Mailbox, profile.id)
    checks = set(
        db.scalars(
            select(GuidedCheck.broker_id).where(
                GuidedCheck.profile_id == profile.id, GuidedCheck.due_at > now()
            )
        )
    )
    priority = [site for site in routes.guided() if site["priority"]]
    result = {
        "available": settings.email or settings.demo,
        "simulated": settings.demo,
        "enabled": bool(grant and grant.enabled),
        "approved": bool(grant),
        "pilot": bool(grant and terms(grant).get("pilot")),
        "local_only": not grant and unseal(profile.vault, profile.context).get("setup") == "local",
        "review": None,
        "mailbox": box.status if box else None,
        "counts": counts(db, profile.id),
        "guided_done": sum(site["id"] in checks for site in priority),
        "guided_total": len(priority),
        "held_routes": 0,
    }
    if result["enabled"]:
        try:
            plan, _, _ = standing(db, profile)
            result["held_routes"] = len(set(plan["routes"]) - set(allowed_routes(plan)))
        except HTTPException as exc:
            result["review"] = exc.detail
    return result


def _mask(kind: str, value: str) -> str:
    if kind == "email":
        name, _, host = value.partition("@")
        return name[:2] + "•••@" + host
    if kind == "phone":
        return "•••" + re.sub(r"\D", "", value)[-4:]
    return value


def _owner(db, user, pid) -> Profile:
    return access(db, user, pid, owner_only=True)


def _available():
    if settings.demo:
        raise HTTPException(409, "The demo is simulated. No mailbox can be connected.")
    if not settings.email:
        raise HTTPException(409, "Autopilot is turned off on this server. Set FP_EMAIL=true.")


@router.get("")
def state(
    profile_id: str,
    user: User = Depends(current_user),
    db: Session = Depends(get_db, scope="function"),
):
    profile = _owner(db, user, profile_id)
    grant = db.get(Grant, profile.id)
    box = db.get(Mailbox, profile.id)
    book = routes.book()
    checks = {
        c.broker_id: c
        for c in db.scalars(select(GuidedCheck).where(GuidedCheck.profile_id == profile.id))
    }
    vault = unseal(profile.vault, profile.context)
    fields = [f for f in vault["identifiers"] if f["kind"] in SHAREABLE]
    plan = terms(grant) if grant else None
    requests = []
    seen = set()
    for row in db.scalars(
        select(Outreach)
        .where(Outreach.profile_id == profile.id)
        .order_by(Outreach.cycle.desc(), Outreach.due_at)
    ):
        if row.route_id in seen and row.state not in (*ATTENTION, "uncertain"):
            continue
        seen.add(row.route_id)
        details = unseal(row.encrypted, row.context)
        route = book.get(row.route_id)
        requests.append(
            {
                "id": row.id,
                "names": details["names"],
                "group": route.group if route else None,
                "mailbox": route.mailbox if route and matches_scope(row, route) else None,
                "state": row.state,
                "cycle": row.cycle,
                "sent_at": row.sent_at,
                "reminded_at": row.reminded_at,
                "reply": details["reply"],
                "can_escalate": row.state == "denied" or overdue(row, plan or {}, now()),
            }
        )
    states = [f["value"] for f in fields if f["kind"] == "state"]
    suggested = jurisdictions.suggest(states)
    from app import outlook
    from app.sending import AGENT_RECIPES
    from app.visits import PROGRAMS

    return overview(db, profile) | {
        "agent_web_sites": [
            r.site
            for r in PROGRAMS.values()
            if r.qualified() and AGENT_RECIPES.get(r.site) == r.digest
        ],
        "acting_as_agent": bool(plan and plan.get("agent")),
        "web_sites": [r.site for r in PROGRAMS.values() if r.qualified()],
        "address": mailbox_settings(box)["address"] if box else None,
        "shared_inbox": bool(box and mailbox_settings(box).get("shared_login")),
        "mailbox_error": box.error if box else None,
        "outlook_available": bool(settings.microsoft_client_id),
        "outlook_pair": outlook.public_status(box),
        "checked_at": box.checked_at if box else None,
        "has_identifiers": bool(vault["identifiers"]),
        "policy_version": profile.policy_version,
        "draft": _draft(db, profile, vault.get("setup")) if not grant else None,
        "pilot_contacts": [
            {"id": r.id, "names": r.names, "mailbox": r.mailbox}
            for r in sorted(book.values(), key=lambda r: (r.rank, r.names[0], r.id))
            if box and box.status == "ok" and r.group == "filed" and r.filings
        ],
        "plan": {k: v for k, v in plan.items() if k in Plan.model_fields} if plan else None,
        "granted_at": grant.granted_at if grant else None,
        "fields": [
            {"id": f["id"], "kind": f["kind"], "value": _mask(f["kind"], f["value"])}
            for f in fields
        ],
        "groups": [
            {
                "id": key,
                "label": label,
                "detail": detail,
                "count": sum(r.group == key for r in book.values()),
                "default": key in routes.DEFAULT_GROUPS,
            }
            for key, (label, detail) in routes.GROUPS.items()
        ],
        "jurisdictions": jurisdictions.catalog(),
        "suggested_jurisdiction": suggested,
        "official_hubs": [
            {
                **hub,
                "done_at": checks[hub["id"]].done_at if hub["id"] in checks else None,
                "due_at": checks[hub["id"]].due_at if hub["id"] in checks else None,
            }
            for hub in jurisdictions.OFFICIAL_HUBS
        ],
        "ai": ai.ai_state(db, profile),
        "notifications": notify.notification_state(db, profile),
        "requests": requests,
        "guided": guided_sites(db, profile.id, checks),
        "california": suggested == "CA" or bool(plan and plan.get("jurisdiction") == "CA"),
        "drop": drop.summary(db, profile.id),
    }


@router.post("/mailbox")
def connect(
    body: Connect,
    user: User = Depends(current_user),
    db: Session = Depends(get_db, scope="function"),
):
    _available()
    profile = ops.guard(db, _owner(db, user, body.profile_id))
    host = body.address.rpartition("@")[2].lower()
    if body.provider != "outlook" and not body.password:
        raise HTTPException(422, "Enter your provider app password")
    if body.provider == "outlook":
        from app import outlook

        if (
            not settings.microsoft_client_id
            or host not in ("outlook.com", "hotmail.com", "live.com", "msn.com")
            or body.password
            or body.shared_inbox
            or body.imap_host
            or body.smtp_host
        ):
            raise HTTPException(422, "Use a personal Outlook.com address and Microsoft sign-in.")
        server = (outlook.IMAP, outlook.SMTP, 587)
    elif body.provider == "custom":
        if not body.imap_host or not body.smtp_host:
            raise HTTPException(422, "Enter both mail server names")
        server = (body.imap_host, body.smtp_host, body.smtp_port)
    else:
        if host in UNSUPPORTED:
            raise HTTPException(
                422,
                "This provider no longer accepts app passwords. Use Gmail, iCloud, Yahoo or Fastmail.",
            )
        match = body.provider
        if match == "auto":
            match = next((key for key, p in PROVIDERS.items() if host in p[3]), None)
        if not match:
            raise HTTPException(422, "Choose your mail provider or enter its server names")
        server = PROVIDERS[match][:3]
    login = body.address
    if body.shared_inbox:
        base, _, suffix = body.address.partition("@")[0].partition("+")
        if not base or not re.fullmatch(r"[A-Za-z0-9_-]{1,32}", suffix):
            raise HTTPException(422, "Choose a unique plus address for a shared inbox.")
        login = base + "@" + host
    for other in db.scalars(select(Mailbox).where(Mailbox.profile_id != profile.id)):
        config = mailbox_settings(other)
        shared = config.get("shared_login")
        if (shared or config["address"]).lower() == login.lower() and not (
            shared and body.shared_inbox
        ):
            raise HTTPException(409, "Use a separate address for each adult")
        if config["address"].lower() == body.address.lower():
            raise HTTPException(409, "Use a separate address for each adult")
    row = db.get(Mailbox, profile.id)
    if row:
        from app import followups

        followups.stop(db, pid=profile.id, mail_only=True)
        db.delete(row)
        db.flush()
    row = Mailbox(profile_id=profile.id, revision=uid(), status="pending", cursor=0, retry_at=0)
    # Major providers display app passwords in space-separated groups.
    password = (
        (body.password or "").replace(" ", "") if body.provider != "custom" else body.password
    )
    row.encrypted = seal(
        {
            "address": body.address,
            **({"shared_login": login} if body.shared_inbox else {}),
            **(
                {"client": settings.microsoft_client_id}
                if body.provider == "outlook"
                else {"password": password}
            ),
            "imap": server[0],
            "smtp": server[1],
            "port": server[2],
        },
        f"mailbox:{profile.id}:{row.revision}",
    )
    db.add(row)
    _save_setup(profile, None)
    audit(db, user.id, profile.id, "mailbox.connected")
    return {"status": "pending"}


@router.post("/mailbox/remove")
def disconnect(
    body: Subject,
    user: User = Depends(current_user),
    db: Session = Depends(get_db, scope="function"),
):
    profile = _owner(db, user, body.profile_id)
    ops.installation(db, lock=True)
    if row := db.get(Mailbox, profile.id):
        from app import followups

        followups.stop(db, pid=profile.id, mail_only=True)
        db.delete(row)
    if grant := db.get(Grant, profile.id):
        grant.enabled = False
    db.refresh(profile, with_for_update=True)
    _save_setup(profile, None)
    audit(db, user.id, profile.id, "mailbox.removed")
    return {"ok": True}


def _proposal(
    db: Session, profile: Profile, body: Plan, *, agent=None, mandate_id=None
) -> tuple[dict, list[dict], str]:
    box = db.get(Mailbox, profile.id)
    if not box or box.status != "ok":
        raise HTTPException(409, "Connect your mailbox first")
    if body.jurisdiction not in jurisdictions.JURISDICTIONS:
        raise HTTPException(422, "Choose a supported privacy jurisdiction or voluntary")
    plan = body.model_dump(
        include={
            "fields",
            "groups",
            "include_new",
            "summary",
            "daily",
            "repeat_days",
            "jurisdiction",
            "warmup",
        }
    )
    plan["groups"] = sorted(set(plan["groups"]))
    plan["mailbox_revision"] = box.revision
    if body.skip_drop_filed:
        if body.jurisdiction != "CA" or body.pilot is not None:
            raise HTTPException(422, "DROP exclusions require a recurring California plan.")
        # Omit both keys for ordinary plans to preserve existing signed approvals.
        plan["skip_drop_filed"] = True
        plan["drop_revision"] = drop.revision(db, profile.id)
    if body.pilot is None:
        plan["routes"] = _selected(
            [g for g in plan["groups"] if not (body.skip_drop_filed and g == "filed")]
        )
        if body.skip_drop_filed and not plan["routes"] and not body.web_sites:
            raise HTTPException(
                422, "No contacts remain. Choose another group or leave Autopilot off."
            )
    else:
        if plan["groups"] != ["filed"] or body.include_new:
            raise HTTPException(422, "A pilot is limited to the selected registered contacts.")
        selected = set()
        for key in body.pilot:
            route = routes.book().get(key)
            if not route or route.group != "filed" or not route.filings:
                raise HTTPException(409, "Review the current list of registered contacts.")
            if selected.intersection(route.brokers) or paused(db, route):
                raise HTTPException(409, "Choose separate contacts for active brokers.")
            selected.update(route.brokers)
        plan["pilot"] = plan["routes"] = sorted(body.pilot)
        plan["summary"] = False
    if body.web_sites:
        from app import visits

        visits.require(not body.pilot and len(set(body.web_sites)) == len(body.web_sites))
        model = db.get(ai.AIConfig, profile.id)
        if body.challenge_help:
            visits.require(model and model.enabled)
        plan["web"] = {}
        covered = set()
        for site in body.web_sites:
            rule = visits.PROGRAMS.get(site)
            visits.require(
                rule and rule.qualified() and not covered.intersection(visits.group(site))
            )
            covered.update(visits.group(site))
            details = visits.scope(db, profile, rule)
            if rule.confirmation:
                from app.visit_mail import binding

                binding(db, profile.id, details)
            fallback = next(
                (
                    candidate
                    for key in plan["routes"]
                    if rule.mail_scope
                    if (candidate := _fallback(site, rule, routes.book()[key]))
                ),
                None,
            )
            plan["web"][site] = dict(
                fallback=fallback,
                details=details,
                disclosures=rule.disclosures(),
                digest=rule.digest,
                hosts=list(rule.hosts),
                terms=rule.terms,
                model=model.revision if body.challenge_help else None,
                provider=model.provider if body.challenge_help else None,
                sender=(rule.confirmation.sender_address or rule.confirmation.sender)
                if rule.confirmation
                else None,
            )
            if rule.monitor:
                plan["web"][site]["monitor"] = dict(
                    prefix=rule.listing_prefix,
                    discover=rule.monitor.discover,
                    alias=rule.monitor.alias,
                    relist=rule.monitor.relist,
                    historical=rule.monitor.historical,
                )
            if rule.confirmation and rule.confirmation.code_field:
                plan["web"][site]["code"] = True
        plan["routes"] = [
            key for key in plan["routes"] if not covered.intersection(routes.book()[key].brokers)
        ]
    plan["scope"] = {key: route_scope(routes.book()[key]) for key in plan["routes"]}
    plan["existing"] = sorted({bid for r in routes.book().values() for bid in r.brokers})
    fields = _values(profile, plan["fields"])
    full_name(fields)
    sender = mailbox_settings(box)["address"]
    if agent is not None:
        plan["agent"] = agent
        if mandate_id is not None:
            plan["mandate_id"] = mandate_id
    plan["digest"] = digest(fields, sender, plan)
    return plan, fields, sender


def _save_setup(profile: Profile, value: dict | str | None):
    """Write only while holding the owner profile lock. A checkpoint is never a grant."""
    vault = unseal(profile.vault, profile.context)
    if value is None:
        if "setup" not in vault:
            return
        del vault["setup"]
    else:
        vault["setup"] = value
    profile.vault = seal(vault, profile.context)


def _draft(db: Session, profile: Profile, saved) -> dict | None:
    if not isinstance(saved, dict) or saved.get("policy") != profile.policy_version:
        return None
    try:
        body = Plan.model_validate(saved["choices"])
        plan, _, _ = _proposal(db, profile, body)
    except (HTTPException, KeyError, ValueError):
        return None
    if body.profile_id == profile.id and plan["digest"] == saved.get("digest"):
        return body.model_dump(exclude={"profile_id"})
    return None


@router.post("/setup")
def setup(
    body: Setup,
    user: User = Depends(current_user),
    db: Session = Depends(get_db, scope="function"),
):
    profile = ops.guard(db, _owner(db, user, body.profile_id))
    if db.get(Grant, profile.id):
        raise HTTPException(409, "You already have a plan. Manage it in Autopilot.")
    if body.action == "save":
        _available()
        if not body.draft or body.draft.profile_id != profile.id:
            raise HTTPException(422, "Review your profile and choices.")
        plan, _, _ = _proposal(db, profile, body.draft)
        _save_setup(
            profile,
            {
                "choices": body.draft.model_dump(),
                "policy": profile.policy_version,
                "digest": plan["digest"],
            },
        )
    else:
        _save_setup(profile, "local")
    audit(db, user.id, profile.id, "setup." + body.action)
    return {"ok": True}


def _warm_start(db: Session, profile: Profile, sender: str) -> int:
    """Editing a plan must not send an established mailbox back to the slow start."""
    grant = db.get(Grant, profile.id)
    if not grant:
        return now()
    old = terms(grant)
    return warm_from(grant, old) if old.get("sender", sender) == sender else now()


@router.post("/preview")
def preview(
    body: Plan,
    user: User = Depends(current_user),
    db: Session = Depends(get_db, scope="function"),
):
    _available()
    profile = ops.guard(db, _owner(db, user, body.profile_id))
    plan, fields, sender = _proposal(db, profile, body)
    return preview_data(db, profile, plan, fields, sender)


def preview_data(db, profile, plan, fields, sender):
    agent = plan.get("agent")
    rule = jurisdictions.get(plan["jurisdiction"])
    started = _warm_start(db, profile, sender)
    return {
        "token": plan["digest"],
        "recipients": len(plan["routes"]),
        "web": plan.get("web", {}),
        "days": sending_days(len(plan["routes"]), plan, started, now()),
        "reminder_days": None if plan.get("pilot") else rule.response_days,
        "sender": sender,
        "destinations": [
            {
                "mailbox": route.mailbox,
                "names": route.names,
                "letter": letter(
                    route.names, fields, sender, jurisdiction=plan["jurisdiction"], agent=agent
                )
                if plan.get("pilot")
                else None,
            }
            for route in (routes.book()[key] for key in plan["routes"])
        ],
        "subject": subject_line("your-reference", agent),
        "letter": letter(
            ("Example Broker",), fields, sender, jurisdiction=plan["jurisdiction"], agent=agent
        ),
    }


def _retained_web(db, profile, previous, plan):
    """An edit to other destinations cannot restart or extend an existing visit."""
    from app import visits

    keep = set()
    if any(previous.get(k) != plan.get(k) for k in ("repeat_days", "mailbox_revision")):
        return keep
    for site, entry in plan.get("web", {}).items():
        if previous.get("web", {}).get(site) != entry:
            continue
        row = db.get(visits.WebVisit, (profile.id, site), populate_existing=True)
        if not row:
            continue
        d = visits.read(row)
        if (
            d["mode"] == "standing"
            and d["digest"] == entry["digest"]
            and d["values"] == entry["details"]
            and d["interval"] == plan["repeat_days"]
            and d["model"] == entry["model"]
            and not d["revoked"]
            and d["expires"] > now()
        ):
            visits.check(db, row, d)
            keep.add(site)
    return keep


@router.post("/enable")
def enable(
    body: Approve,
    user: User = Depends(current_user),
    db: Session = Depends(get_db, scope="function"),
):
    _available()
    profile = ops.guard(db, _owner(db, user, body.profile_id))
    plan, _, sender = _proposal(db, profile, body)
    if plan["digest"] != body.token:
        raise HTTPException(409, "Something changed. Review the letter again before approving.")
    from app import visits

    if plan.get("web"):
        visits.require(body.verification and user.mfa_enabled)
        reauthenticate(db, user, body.verification)
    from app import sending

    sending.replace(db, profile.id, user.id)
    return activate(db, user, profile, plan, sender)


def activate(db, user, profile, plan, sender):
    from app import visits

    plan |= {"sender": sender, "warm_from": _warm_start(db, profile, sender)}
    retained = set()
    grant = db.get(Grant, profile.id)
    if not grant:
        grant = Grant(profile_id=profile.id, summary_at=now(), next_send_at=0)
        db.add(grant)
    elif grant.encrypted:
        previous = terms(grant)
        if not (previous.get("mandate_id") or plan.get("mandate_id")):
            retained = _retained_web(db, profile, previous, plan)
        else:
            for site in previous.get("web", {}):
                visits.stop(db, site, profile.id)
        active = retained.intersection(previous.get("fallback_active", []))
        if active:
            plan["fallback_active"] = sorted(active)
        for site in previous.get("web", {}):
            if site not in plan.get("web", {}):
                visits.stop(db, site, profile.id)
    grant.enabled, grant.granted_at = True, now()
    grant.encrypted = seal(plan, f"grant:{profile.id}")
    _save_setup(profile, None)
    # Requests queued under an earlier, wider approval must not go out.
    keep = allowed_routes(plan)
    for row in db.scalars(select(Outreach).filter_by(profile_id=profile.id, state="queued")):
        if row.route_id not in keep or unseal(row.encrypted, row.context).get(
            "scope"
        ) != route_scope(keep[row.route_id]):
            db.delete(row)
    db.flush()
    for site, entry in plan.get("web", {}).items():
        if site in retained:
            continue
        visits.approve(
            db,
            profile,
            visits.PROGRAMS[site],
            entry["details"],
            mode="standing",
            days=365,
            interval=plan["repeat_days"],
            model=entry["model"],
            mandate_id=plan.get("mandate_id"),
        )
    enqueue(db, profile, plan, now())
    audit(db, user.id, profile.id, "autopilot.approved")
    return overview(db, profile)


@router.post("/switch")
def switch(
    body: Switch,
    user: User = Depends(current_user),
    db: Session = Depends(get_db, scope="function"),
):
    profile = _owner(db, user, body.profile_id)
    ops.installation(db, lock=True)
    grant = db.get(Grant, profile.id)
    if not grant:
        raise HTTPException(409, "Approve Autopilot first")
    grant.enabled = body.enabled
    if not body.enabled:
        from app import visits

        for site in terms(grant).get("web", {}):
            visits.stop(db, site, profile.id)
    if body.enabled:
        _available()
        ops.guard(db, profile)
        db.flush()
        standing(db, profile)
    audit(db, user.id, profile.id, "autopilot.resumed" if body.enabled else "autopilot.paused")
    return overview(db, profile)


@router.post("/requests/{rid}")
def settle(
    rid: str,
    body: Settle,
    user: User = Depends(current_user),
    db: Session = Depends(get_db, scope="function"),
):
    profile = _owner(db, user, body.profile_id)
    if body.action == "retry":
        profile = ops.guard(db, profile)
        plan, _, _ = standing(db, profile)
    row = db.scalar(select(Outreach).filter_by(profile_id=profile.id, id=rid).with_for_update())
    if not row:
        raise HTTPException(404, "Request unavailable")
    if body.action == "skip" and row.state == "queued":
        row.state = "skipped"
    elif body.action == "resolve" and row.state in (*ATTENTION, *WAITING, "bounced", "uncertain"):
        row.state = "resolved"
        close_task(db, row)
    elif body.action == "retry" and row.state in ("bounced", "skipped"):
        route = allowed_routes(plan).get(row.route_id)
        if (
            not route
            or paused(db, route)
            or held_brokers(db, profile.id).intersection(route.brokers)
        ):
            raise HTTPException(
                409, "Review the approved destinations, pauses and unresolved requests first."
            )
        if not matches_scope(row, route):
            details = unseal(row.encrypted, row.context)
            if (
                plan["scope"].get(route.id) != route_scope(route)
                or details["brokers"] != list(route.brokers)
                or details["names"] != list(route.names)
            ):
                raise HTTPException(
                    409,
                    "The original scope changed. Leave this request on hold and review the current plan.",
                )
            # A legacy request may only be rebound to the same explicitly approved mailbox and brands.
            row.encrypted = seal({**details, "scope": route_scope(route)}, row.context)
        # The ID is also present on any late failure from the prior delivery.
        row.encrypted = seal(
            unseal(row.encrypted, row.context) | {"reference_reused": True}, row.context
        )
        row.state = "queued"
        row.attempts = 0
        row.due_at = now()
        # A new send starts a new waiting period.
        row.sent_at = row.reminded_at = None
        close_task(db, row)
    elif body.action == "reopen" and row.sent_at and row.state in SETTLED:
        # The reply was sorted wrongly. Wait for a real outcome, reminder included.
        row.state = "acknowledged"
    else:
        raise HTTPException(409, "This request has already moved on. Refresh and try again.")
    audit(db, user.id, profile.id, "autopilot." + row.state, row.id)
    return {"state": row.state}


@router.post("/requests/{rid}/escalate")
def escalate(
    rid: str,
    body: Subject,
    user: User = Depends(current_user),
    db: Session = Depends(get_db, scope="function"),
):
    """Build a copy-ready follow-up, appeal, or regulator escalation draft locally."""
    profile = _owner(db, user, body.profile_id)
    row = db.scalar(select(Outreach).filter_by(profile_id=profile.id, id=rid))
    if not row:
        raise HTTPException(404, "Request unavailable")
    details = unseal(row.encrypted, row.context)
    grant = db.get(Grant, profile.id)
    box = db.get(Mailbox, profile.id)
    plan = terms(grant) if grant else {}
    if row.state != "denied" and not overdue(row, plan, now()):
        raise HTTPException(409, "This broker still has time to answer.")
    fields = [f for f in identifiers(profile) if f["kind"] in SHAREABLE]
    try:
        person = full_name(fields)
    except HTTPException:
        person = "Data Subject"
    sender = mailbox_settings(box)["address"] if box else "your email address"
    sent_date = (
        datetime.fromtimestamp(row.sent_at, UTC).strftime("%B %-d, %Y") if row.sent_at else None
    )
    reason = "denied" if row.state == "denied" else "overdue"
    route = routes.book().get(row.route_id)
    draft = jurisdictions.escalation_letter(
        details["names"],
        person,
        sender,
        row.id,
        sent_date,
        plan.get("jurisdiction"),
        reason=reason,
    )
    draft["recipient"] = route.mailbox if route else None
    audit(db, user.id, profile.id, "autopilot.escalation_drafted", row.id)
    return draft


def guided_sites(db, pid, checks=None):
    if checks is None:
        checks = {c.broker_id: c for c in db.scalars(select(GuidedCheck).filter_by(profile_id=pid))}
    return [
        {
            **site,
            "done_at": c.done_at if (c := checks.get(site["id"])) else None,
            "due_at": c.due_at if c else None,
        }
        for site in routes.guided()
    ]


@router.post("/guided")
def guided(
    body: Done,
    user: User = Depends(current_user),
    db: Session = Depends(get_db, scope="function"),
):
    profile = _owner(db, user, body.profile_id)
    known_ids = {site["id"] for site in routes.guided()} | {
        hub["id"] for hub in jurisdictions.OFFICIAL_HUBS
    }
    if body.broker_id not in known_ids:
        raise HTTPException(404, "Unknown site")
    ops.lock_work(db)
    return record_check(db, user, profile, body)


def record_check(db, user, profile, body):
    row = db.get(GuidedCheck, (profile.id, body.broker_id))
    if row:
        db.delete(row)
        db.flush()
    if body.done:
        db.add(
            GuidedCheck(
                profile_id=profile.id,
                broker_id=body.broker_id,
                done_at=now(),
                due_at=now() + 180 * DAY,
            )
        )
    audit(db, user.id, profile.id, "guided." + ("done" if body.done else "reopened"))
    return {"ok": True}


def after_restore(db: Session):
    """A restored ledger may miss later sends. Require a new approval and credentials."""
    db.execute(update(Grant).values(enabled=False))
    db.execute(update(Mailbox).values(status="failed", error="restored"))
    db.execute(update(Outreach).where(Outreach.state == "sending").values(state="uncertain"))
