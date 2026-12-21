"""Consent, dry run, one transactional simulated write, explicit confirmation."""

import hashlib
import secrets

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.db import uid
from app.identity import Profile
from app.matching import match
from app.workflows import directory
from app.workflows.recipes import REVIEWED, SITES, revision, scope
from app.workflows.store import File, FixtureListing, Submission

EXPOSED = {"confirmed", "reappeared"}
Files = dict[str, File]


def ready(profile: Profile, group: Files, key: str) -> bool:
    keys = scope(key)
    return (
        settings.demo
        and profile.synthetic
        and profile.authorized
        and not profile.suspended
        and key in SITES
        and all(k in group for k in keys)
        and len({group[k].data.get("generation") for k in keys}) == 1
        and all(
            group[k].case.exposure in EXPOSED
            and group[k].case.health == "healthy"
            and group[k].data.get("policy") == profile.policy_version
            and group[k].data.get("revision") == revision(k) == REVIEWED[k]
            and SITES[k].channel != "manual"
            for k in keys
        )
    )


def proposal(profile: Profile, group: Files, key: str, fields: list[dict]) -> dict | None:
    if not ready(profile, group, key):
        return None
    rule = SITES[key]
    keys = scope(key)
    subject = directory.selected_subject(fields)
    if not subject:
        return None
    expected = directory.RECORDS[subject]["email"]
    emails = [
        f
        for f in fields
        if f["kind"] == "email"
        and f.get("discover")
        and f["value"] == expected
        and f.get("to_year") is None
        and set(keys).issubset(f.get("brokers", []))
    ]
    if len(emails) != 1:
        return None
    disclosure = {"email": expected}
    if "listing_url" in rule.required_fields:
        disclosure["listing_url"] = ", ".join(group[key].data["urls"])
    # Bind approvals to a random nonce per affected brand and observation.
    token = hashlib.sha256("|".join(group[k].data["token"] for k in keys).encode()).hexdigest()
    return {
        "action": "Suppress public listing",
        "destination": rule.destination,
        "fields": disclosure,
        "version": rule.version,
        "token": token,
        "scope": list(keys),
        "channel": rule.channel,
        "steps": list(rule.steps),
        "terms": rule.terms,
        "jurisdiction": rule.jurisdiction,
        "confirmation": rule.confirmation,
        "expires_in": rule.deadline_s,
        "cooldown": rule.cooldown_s,
        "criteria": rule.success,
        "simulation": True,
    }


def _invalidate(group: Files, db: Session, at: int, message: str):
    for file in group.values():
        c, d = file.case, file.data
        c.progress = "suspended"
        d.update(recurring=False, approval=None, due_at=None, token=uid(), limitation=message)
        file.save(db, "workflow_suspended", at, reason=message)


def approve(
    db: Session,
    profile: Profile,
    group: Files,
    key: str,
    fields: list[dict],
    options: dict,
    at: int,
):
    review = proposal(profile, group, key, fields)
    token = options.get("token")
    recurring = options.get("recurring", False)
    if (
        not review
        or type(recurring) is not bool
        or not isinstance(token, str)
        or not token.isascii()
        or not secrets.compare_digest(token, review["token"])
        or any(f.case.progress != "prepared" for f in group.values())
        or options.keys() - {"token", "recurring"}
    ):
        raise HTTPException(409, "Review the current proposal before approving")
    for file in group.values():
        file.case.progress = "authorized"
        file.data.update(
            approval=review["token"], recurring=recurring, due_at=at + review["expires_in"]
        )
        file.save(db, "approved", at, proposal=review, recurring=recurring)


def _fresh(db: Session, group: Files, fields: list[dict]):
    for key, file in group.items():
        world = db.get(FixtureListing, file.case.id)
        subject = directory.selected_subject(fields)
        if not world or not subject or file.data.get("generation") != world.generation:
            raise directory.ChangedSite
        observed = directory.observe(
            SITES[key], subject, world.generation, world.visible, file.data["urls"]
        )
        if (
            not observed.entries
            or sorted(x["url"] for x in observed.entries) != file.data["urls"]
            or any(match(fields, x).status != "confirmed" for x in observed.entries)
        ):
            raise directory.ChangedSite


def dispatch(
    db: Session,
    profile: Profile,
    group: Files,
    key: str,
    fields: list[dict],
    at: int,
    *,
    automatic: bool = False,
):
    """No retry against an uncertain recipient. Fixture effects share our transaction."""
    rule = SITES[key]
    review = proposal(profile, group, key, fields)
    if automatic:
        if not (
            settings.recurring
            and review
            and all(
                f.data.get("recurring")
                and f.case.exposure == "reappeared"
                and f.case.progress == "prepared"
                for f in group.values()
            )
        ):
            return
    elif not review or any(
        f.data.get("approval") != review["token"]
        or f.case.progress != "authorized"
        or f.data["due_at"] <= at
        for f in group.values()
    ):
        _invalidate(group, db, at, "Authorization expired or the proposal changed. Review again.")
        return

    generation = group[key].data["generation"]
    last = db.scalar(
        select(Submission)
        .filter_by(profile_id=profile.id, controller=rule.controller)
        .order_by(Submission.generation.desc())
        .limit(1)
    )
    if last and (last.generation >= generation or not last.confirmed):
        raise HTTPException(409, "An existing request must be reconciled first")
    if last and at < last.at + rule.cooldown_s:
        if automatic:
            return
        raise HTTPException(409, "Wait for the request cooldown")
    receipt_id = uid()
    try:
        _fresh(db, group, fields)
        receipt = directory.simulate(rule, review["destination"], review["fields"], receipt_id)
    except directory.ChangedSite:
        _invalidate(group, db, at, "Listing, form, or destination changed. Review again.")
        return

    db.add(
        Submission(
            id=receipt_id,
            profile_id=profile.id,
            controller=rule.controller,
            generation=generation,
            at=at,
        )
    )
    db.flush()
    for file in group.values():
        c, d = file.case, file.data
        c.progress, c.response = "submitted", "confirmation_pending"
        d.update(approval=review["token"], receipt=receipt_id, due_at=at + rule.deadline_s)
        file.save(
            db,
            "recurring_submission" if automatic else "simulation_submitted",
            at,
            receipt=receipt,
            version=rule.version,
        )


def confirm(db: Session, profile: Profile, group: Files, key: str, fields: list[dict], at: int):
    """Explicit synthetic confirmation, never an inbound email classification."""
    review = proposal(profile, group, key, fields)
    receipt = db.scalar(
        select(Submission)
        .filter_by(profile_id=profile.id, id=group[key].data.get("receipt"))
        .with_for_update()
    )
    if (
        not review
        or not receipt
        or receipt.confirmed
        or receipt.controller != SITES[key].controller
        or any(
            f.data.get("receipt") != receipt.id
            or f.data.get("generation") != receipt.generation
            or f.data.get("approval") != review["token"]
            or f.case.progress != "submitted"
            or f.data["due_at"] <= at
            for f in group.values()
        )
    ):
        _invalidate(group, db, at, "Confirmation expired or changed. Reconcile manually.")
        return
    try:
        _fresh(db, group, fields)
    except directory.ChangedSite:
        _invalidate(group, db, at, "The listing changed before confirmation.")
        return

    receipt.confirmed = True
    for file in group.values():
        # The broker fixture suppresses the listing. Crucially, this action does
        # not set absence or verification, even after a successful confirmation.
        db.get(FixtureListing, file.case.id).visible = False
        file.case.progress = "verifying"
        file.case.response = "suppression_confirmed"
        file.data.update(approval=None, due_at=at, token=uid())
        file.save(db, "simulation_confirmed", at, method=SITES[key].confirmation)
