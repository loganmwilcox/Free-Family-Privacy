"""Case orchestration. Callers resolve ownership and global/broker stops first."""

from fastapi import HTTPException
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app import operations
from app.config import settings
from app.db import now, uid
from app.identity import Profile, identifiers
from app.matching import match
from app.workflows import directory, manual, removal, visibility
from app.workflows.recipes import REVIEWED, SITES, demo_brokers, revision, scope
from app.workflows.store import (
    Case,
    Evidence,
    File,
    FixtureListing,
    by_broker,
    case_group,
    dimensions,
    find,
    histories,
)

__all__ = [
    "Case",
    "advance",
    "case_due",
    "case_states",
    "demo_brokers",
    "purge",
    "record",
    "scan",
    "scope",
]


def _authorized(profile: Profile, key: str):
    if not profile.authorized or profile.suspended or profile.synthetic != settings.demo:
        raise HTTPException(409, "Profile is inactive")
    if key in SITES and not (profile.synthetic and settings.demo):
        raise HTTPException(409, "Simulation requires the isolated demonstration database")


def record(db: Session, profile: Profile, broker_id: str, observation: dict, at: int) -> Case:
    """A household assertion can never be promoted to independent evidence."""
    _authorized(profile, broker_id)
    if broker_id in SITES:
        raise HTTPException(422, "Use the simulated directory for this fixture")
    from app.identity import discovery_fields

    return manual.log_observation(
        db,
        profile.id,
        operations.broker(broker_id),
        discovery_fields(profile),
        observation,
        at,
        profile.policy_version,
    ).case


def _incomplete(db, file, at, reason, health):
    """Preserve last valid exposure, verification and time through a failed read."""
    c, d = file.case, file.data
    c.health = health
    if c.verification == "unverified":
        c.verification = "limited"
    if c.progress not in {"completed", "dismissed"}:
        c.progress = "suspended" if health == "broken" or d.get("receipt") else "review"
    d.update(limitation=reason, approval=None, recurring=False, token=uid())
    file.save(db, "check_inconclusive", at, reason=reason)
    return c


def _clear(db, file, observation, at, gap):
    c, d = file.case, file.data
    paired = bool(d["urls"]) and tuple(d["urls"]) == observation.original_urls
    evidence = dict(
        method="original_and_search" if paired else "search_only",
        checked=list(observation.original_urls),
        search=observation.search,
    )
    c.health = "healthy"
    d.update(last_valid_at=at, limitation=None)
    if c.progress == "verifying" and paired and c.response == "suppression_confirmed":
        if d.get("first_check") is None:
            c.exposure, c.verification = "no_match", "first_check"
            d.update(first_check=at, due_at=at + gap)
            file.save(db, "first_absence", at, **evidence)
        elif at >= d["first_check"] + gap:
            c.exposure, c.verification, c.progress = "absent", "verified", "completed"
            d.update(due_at=None)
            file.save(db, "verified_public_absence", at, **evidence)
        else:
            file.save(db, "recheck_too_early", at, **evidence)
    elif c.progress == "completed" and c.verification == "verified" and paired:
        file.save(db, "absence_rechecked", at, **evidence)
    else:
        # A healthy empty result before a removal is neither evidence of
        # deletion nor proof of suppression by a broker.
        c.exposure, c.verification = "no_match", "limited"
        c.progress = "review" if c.response != "none" else "none"
        d.update(
            approval=None,
            token=uid(),
            recurring=False,
            limitation="No matching listing observed. Internal processing is unknown.",
        )
        file.save(db, "no_listing_observed", at, **evidence)


def _present(db, file, profile, fields, observation, generation, at):
    c, d = file.case, file.data
    key = c.broker_id
    matches = [(entry, match(fields, entry)) for entry in observation.entries]
    accepted = [(row, result) for row, result in matches if result.status == "confirmed"]
    if len(accepted) != len(matches):
        # Uncertain or contradictory rows cannot establish a clean search.
        # Save classification codes only, not unrelated names, contacts or URLs.
        ambiguous = any(m.status == "possible" for _, m in matches)
        best = max((m for _, m in matches), key=lambda m: m.score)
        if not d.get("urls"):
            c.exposure = "possible" if ambiguous else "unknown"
            d.update(score=best.score, signals=list(best.signals))
        reason = (
            "Ambiguous listing. Review the match."
            if ambiguous
            else "Conflicting identifiers. No action permitted."
        )
        _incomplete(db, file, at, reason, "restricted" if d.get("urls") else "healthy")
        return

    urls = sorted(row["url"] for row, _ in accepted)
    best = min((result for _, result in accepted), key=lambda m: m.score)
    before = c.exposure
    relisted = before == "absent" and c.verification == "verified"
    same = (
        urls == d.get("urls")
        and d.get("policy") == profile.policy_version
        and d.get("revision") == revision(key)
        and d.get("generation") == generation
    )
    if d.get("policy") != profile.policy_version or d.get("revision") != revision(key):
        d.update(recurring=False, approval=None)
    if not same:
        d.update(token=uid(), approval=None)
    c.health = "healthy"
    c.exposure = "reappeared" if relisted or before == "reappeared" else "confirmed"
    c.verification = "unverified"
    if relisted:
        c.progress, c.response = "prepared", "none"
        d.update(receipt=None, due_at=None)
    elif c.response == "none":
        if not same or c.progress not in ("authorized", "prepared"):
            c.progress = "prepared"
    elif not same:
        c.progress = "suspended"
        d.update(recurring=False)
    d.update(
        urls=urls,
        signals=list(best.signals),
        score=best.score,
        last_valid_at=at,
        first_check=None,
        limitation=None,
        policy=profile.policy_version,
        revision=revision(key),
        generation=generation,
    )
    file.save(
        db,
        "reappeared" if relisted else "matched",
        at,
        method="directory",
        signals=list(best.signals),
        score=best.score,
        search=observation.search,
        checked=list(observation.original_urls),
        version=SITES[key].version,
    )
    if c.exposure == "reappeared" and c.progress == "prepared" and d.get("recurring"):
        group = case_group(db, profile.id, scope(key))
        removal.dispatch(db, profile, group, key, fields, at, automatic=True)


def scan(db: Session, profile: Profile, broker_id: str, at: int) -> Case:
    _authorized(profile, broker_id)
    if broker_id not in SITES:
        operations.broker(broker_id)
        return manual.handoff(db, profile.id, broker_id, at).case

    file = by_broker(db, profile.id, broker_id, at)
    c, d = file.case, file.data
    if c.progress == "dismissed":
        return c
    world = db.get(FixtureListing, c.id)
    if not world:
        world = FixtureListing(case_id=c.id)
        db.add(world)
        db.flush()
    d["source"] = "fixture"
    fields = identifiers(profile)
    subject = directory.selected_subject(fields)
    rule = SITES[broker_id]
    if not subject:
        return _incomplete(db, file, at, "Select one synthetic discovery email.", "restricted")
    if revision(broker_id) != REVIEWED[broker_id]:
        return _incomplete(db, file, at, "Definition changed. Review the integration.", "broken")
    # Checks of different identities, field consents or workflow versions
    # cannot compose into a single verification, including across upgrades.
    if (
        c.response != "none"
        and d.get("urls")
        and (d.get("policy") != profile.policy_version or d.get("revision") != revision(broker_id))
    ):
        return _incomplete(
            db, file, at, "Identity or workflow changed. Review prior evidence.", "restricted"
        )
    try:
        observation = directory.observe(rule, subject, world.generation, world.visible, d["urls"])
    except directory.RestrictedSite:
        reasons = {
            "captcha": "Human verification required. Stop at the challenge.",
            "payment": "Paid visibility only. No purchase allowed.",
            "account": "A consumer login is required. Use an existing account only.",
        }
        return _incomplete(db, file, at, reasons.get(rule.mode, "Access restricted."), "restricted")
    except directory.ChangedSite:
        return _incomplete(db, file, at, "Unexpected page or redirect. Check failed.", "broken")

    if observation.entries:
        _present(db, file, profile, fields, observation, world.generation, at)
    else:
        _clear(db, file, observation, at, rule.verification_gap_s)
    return c


def _actions(file: File, group: dict[str, File], preview: dict | None) -> list[str]:
    c = file.case
    actions = []
    if c.broker_id in SITES:
        if preview and c.progress == "prepared":
            actions.append("approve")
        if c.progress == "authorized":
            actions.append("submit")
        if c.progress == "submitted":
            actions.append("confirm")
        if c.progress == "verifying":
            actions.append("verify")
        if c.progress == "completed" and c.verification == "verified":
            actions.append("relist")
    elif c.exposure in {"confirmed", "reappeared"}:
        if c.progress == "manual":
            actions.extend(["marked_submitted", "marked_drafted"])
        if c.progress == "drafted":
            actions.append("marked_submitted")
        if c.progress == "submitted":
            actions.extend(["marked_confirmed", "marked_no_record", "marked_unanswered"])
            if c.response == "none":
                actions.append("marked_acknowledged")
    if any(other.data.get("approval") or other.data.get("recurring") for other in group.values()):
        actions.append("revoke")
    if c.exposure in {"possible", *removal.EXPOSED} and c.progress not in {
        "submitted",
        "verifying",
    }:
        actions.append("dispute")
    if c.progress in {"review", "manual", "suspended"}:
        actions.append("dismiss")
    if c.exposure in {"no_match", "absent", "disputed", "unknown"} and c.progress != "verifying":
        actions.append("report")
    return actions


def _feedback(db, file, group, action, at, method="manual"):
    c, d = file.case, file.data
    if action in {"revoke", "dispute", "dismiss", "report"}:
        for other in group.values():
            if other.data.get("approval") or other.data.get("recurring"):
                other.data.update(approval=None, recurring=False, token=uid())
                if other.case.progress == "authorized":
                    other.case.progress = "prepared"
                elif other.case.progress == "submitted":
                    other.case.progress = "suspended"
                    other.data["limitation"] = (
                        "Already submitted. Reconcile manually before any further action."
                    )
                other.save(db, "authorization_revoked", at)
    if action == "revoke":
        return
    if action in {"dispute", "report", "dismiss"}:
        d.pop("checks", None)
        d.pop("assessment", None)
        d.pop("cleared", None)
    if action == "dispute":
        d.pop("observed_urls", None)
        d.pop("observed_fields", None)
        c.exposure, c.progress = "disputed", "dismissed"
        c.verification = "limited"
        d.update(
            due_at=None, urls=[], signals=[], score=0, limitation="Flagged as a different person."
        )
    elif action == "report":
        c.progress, c.exposure, c.verification = "review", "possible", "limited"
        d.update(limitation="Possible missed listing. Check identifiers before taking action.")
    elif action == "dismiss":
        c.progress = "dismissed"
    elif action == "marked_drafted":
        c.progress = "drafted"
    elif action == "marked_acknowledged":
        c.response = "delivery_acknowledged"
    elif action == "marked_no_record":
        c.progress, c.response = "completed", "no_record_claimed"
        d.update(
            due_at=None,
            claimed=at,
            limitation="Broker reports no record. Public visibility remains unverified.",
        )
    elif action == "marked_submitted":
        c.progress = "submitted"
        c.response = "none"
        d.update(due_at=at + 30 * 86400)
    elif action == "marked_unanswered":
        # Only the owner can decide that an earlier request is not still being handled.
        c.progress, c.response = "manual", "none"
        d.update(due_at=None, limitation="The earlier request got no result. You may ask again.")
    elif action == "marked_confirmed":
        c.progress, c.response = "completed", "suppression_confirmed"
        d.update(
            due_at=None,
            claimed=at,
            limitation="Owner reported broker confirmation. Public absence is unverified.",
        )
    file.save(db, action, at, method=method)


def advance(
    db: Session,
    profile: Profile,
    case_id: str,
    action: str,
    options: dict,
    at: int,
    *,
    method: str = "manual",
) -> dict:
    c = find(db, profile.id, case_id)
    key = c.broker_id
    # Owners may always withdraw authorization, even during emergency stop.
    if action != "revoke" or profile.synthetic != settings.demo:
        _authorized(profile, key)
    group = case_group(db, profile.id, scope(key))
    file = group[key]
    if action == "visibility":
        # This path may append a report, but cannot change workflow dimensions.
        visibility.note(db, file, options, at)
        return {"case_id": c.id, **dimensions(c)}
    fields = [] if action == "revoke" else identifiers(profile)
    preview = removal.proposal(profile, group, key, fields)
    if action not in _actions(file, group, preview) or (options and action != "approve"):
        raise HTTPException(409, "Action unavailable. Refresh the case.")
    if action == "approve":
        removal.approve(db, profile, group, key, fields, options, at)
    elif action == "submit":
        removal.dispatch(db, profile, group, key, fields, at)
    elif action == "confirm":
        removal.confirm(db, profile, group, key, fields, at)
    elif action in {"verify", "relist"}:
        if action == "relist":
            world = db.get(FixtureListing, case_id)
            world.visible = True
            world.generation += 1
        scan(db, profile, key, at)
    else:
        _feedback(db, file, group, action, at, method)
    return {"case_id": c.id, **dimensions(c)}


def case_due(case: Case) -> int | None:
    """A discovery scan or a visibility report must never extend a deadline."""
    return File.load(case).data.get("due_at")


def case_states(db: Session, profile: Profile, redacted: bool = False) -> list[dict]:
    fields = [] if redacted else identifiers(profile)
    files = {
        c.broker_id: File.load(c)
        for c in db.scalars(
            select(Case).filter_by(profile_id=profile.id).order_by(Case.updated_at.desc(), Case.id)
        )
    }
    from app.models import Capture

    captures = {}
    if not redacted:
        for image in db.scalars(select(Capture).join(Case).where(Case.profile_id == profile.id)):
            captures.setdefault(image.case_id, {})[image.phase] = image.at
    history = histories(db, profile.id, redacted)
    states = []
    for key, file in files.items():
        c, d = file.case, file.data
        group = {k: files[k] for k in scope(key) if k in files}
        preview = None if redacted else removal.proposal(profile, group, key, fields)
        actions = [] if redacted else _actions(file, group, preview)
        if not profile.authorized or profile.suspended:
            actions = [a for a in actions if a == "revoke"]
        limitation = d.get("limitation")
        if c.progress == "prepared" and not preview and not redacted:
            limitation = (
                "Check current discovery, email sharing and all affected brands. Run another scan."
            )
        if key in SITES and d.get("policy") and d["policy"] != profile.policy_version:
            limitation = "Profile policy changed. Recheck the match and disclosure."
        severity = (
            "high"
            if c.exposure in removal.EXPOSED
            else "medium"
            if c.exposure == "possible"
            else "low"
        )
        urls = [] if redacted else d["urls"]
        states.append(
            {
                "id": c.id,
                "broker_id": key,
                **dimensions(c),
                "created_at": c.created_at,
                "updated_at": c.updated_at,
                "severity": severity,
                "score": 0 if redacted else d.get("score", 0),
                "signals": [] if redacted else d.get("signals", []),
                "history": history.get(c.id, []),
                "actions": actions,
                "preview": preview,
                "url": urls[0] if urls else None,
                "urls": urls,
                "due_at": d.get("due_at"),
                "last_valid_at": d.get("last_valid_at"),
                "limitation": limitation,
                "recurring": bool(
                    d.get("recurring")
                    and not redacted
                    and d.get("policy") == profile.policy_version
                ),
                "source": d.get("source"),
                # Two owner rounds found nothing. Still a report, never verification.
                "owner_absent": "cleared" in d,
                "monitor": None if redacted else d.get("monitor", "default"),
                "assessment": None if redacted else d.get("assessment"),
                "checks": {}
                if redacted
                or d.get("checks", {}).get("scope", {}).get("policy") != profile.policy_version
                else {
                    k: v
                    for k, v in d.get("checks", {}).items()
                    if k in ("first", "second", "fresh", "checked")
                },
                "captures": captures.get(c.id, {}),
                "visibility": [] if redacted else visibility.summary(file),
            }
        )
    return states


def purge(db: Session, profile: Profile, cutoff: int):
    owned = select(Case.id).filter_by(profile_id=profile.id)
    db.execute(delete(Evidence).where(Evidence.case_id.in_(owned), Evidence.at < cutoff))
    for c in db.scalars(select(Case).filter_by(profile_id=profile.id).with_for_update()):
        file = File.load(c)
        previous = file.data.get("visibility", {})
        remaining = {k: v for k, v in previous.items() if v["at"] >= cutoff}
        if file.data.get("last_valid_at", c.updated_at) >= cutoff:
            data = file.data
            changed = False
            dates = data.get("observed_urls", {})
            current = {url: at for url, at in dates.items() if at >= cutoff}
            if current != dates:
                changed = True
                data["observed_urls"] = current
                data["urls"] = sorted(current)
                data.pop("checks", None)
            for url, stamps in list(data.get("observed_fields", {}).items()):
                kept = {ref: at for ref, at in stamps.items() if at >= cutoff}
                if stamps != kept or (url and url not in data["urls"]):
                    changed = True
                    if kept and (not url or url in data["urls"]):
                        data["observed_fields"][url] = kept
                    else:
                        del data["observed_fields"][url]
            if data.get("checks", {}).get("started", cutoff) < cutoff:
                data.pop("checks")
                changed = True
            if data.get("assessment", {}).get("at", cutoff) < cutoff:
                data.pop("assessment")
                changed = True
            if previous != remaining or changed:
                file.data["visibility"] = remaining
                file.save(db, "evidence_pruned" if changed else "visibility_expired", now())
            continue
        # Keep the opaque receipt ledger for idempotency, discard stale material.
        # Retention must not opt a disputed listing back into monitoring.
        if c.progress != "dismissed":
            c.progress = "review"
        c.exposure = "disputed" if c.exposure == "disputed" else "unknown"
        c.verification = "limited"
        c.response = "none"
        # A bare date recognizes a later return without keeping any listing detail.
        kept = {k: file.data[k] for k in ("cleared",) if k in file.data}
        file.data = {
            **kept,
            "urls": [],
            "individual_references": True,
            "source": file.data.get("source"),
            "monitor": file.data.get("monitor", "default"),
            "visibility": remaining,
            "limitation": "Evidence expired. Recheck before acting.",
        }
        file.save(db, "evidence_expired", now())
