"""Synthetic records created exclusively through the functioning domain services."""

import secrets

from sqlalchemy import select

from app import auth, autopilot, cases, identity, routes, scheduler
from app import operations as ops
from app.config import settings
from app.crypto import seal
from app.db import Audit, now, uid
from app.operations import DAY


def household(db):
    if not settings.demo:
        raise RuntimeError("The sample household requires an isolated demo database")
    if db.scalar(select(auth.User.id)):
        return
    adults = []
    fixtures = cases.demo_brokers()
    for first, birth, handle in (("Avery", "1985", "demo"), ("Jordan", "1987", "jordan")):
        user = auth.create_user(db, handle, secrets.token_urlsafe(32), admin=handle == "demo")
        profile = db.scalar(select(identity.Profile).filter_by(owner_id=user.id))
        values = {
            "first_name": first,
            "last_name": "Bennett",
            "birth_year": birth,
            "address": "100 Example Lane, Testville, TN 37000",
            "email": first.lower() + "@example.test",
        }
        fields = [
            dict(
                kind=k,
                value=v,
                discover=True,
                brokers=[b["id"] for b in fixtures] if k == "email" else [],
            )
            for k, v in values.items()
        ]
        identity.save_profile(
            db,
            user,
            profile,
            {"name": first + " Bennett", "identifiers": fields, "authorized": True},
        )
        adults.append((user, profile))
    primary, secondary = adults
    db.add(identity.Delegation(profile_id=secondary[1].id, user_id=primary[0].id))
    anchor = now() - 120
    for _, profile in adults:
        rows = {}
        count = len(fixtures) if profile == primary[1] else 6
        for index, fixture in enumerate(fixtures[:count]):
            key = fixture["id"]
            rows[key] = cases.scan(
                db, profile, key, anchor - (29 - index * 2 if index < 10 else 16 - index) * DAY
            )
        if profile == primary[1]:
            for brand, start, stage in (
                ("field", 17, "complete"),
                ("elm", 14, "complete"),
                ("grove", 13, "relist"),
                ("harbor", 10, "complete"),
                ("isle", 7, "complete"),
                ("juniper", 3, "verify"),
                ("beacon", 0, "submitted"),
            ):
                key = "demo-" + brand
                row = rows[key]
                t = anchor - start * DAY
                state = next(r for r in cases.case_states(db, profile) if r["id"] == row.id)
                cases.advance(
                    db,
                    profile,
                    row.id,
                    "approve",
                    {"token": state["preview"]["token"], "recurring": brand == "elm"},
                    t,
                )
                cases.advance(db, profile, row.id, "submit", {}, t + 1)
                if stage == "submitted":
                    continue
                cases.advance(db, profile, row.id, "confirm", {}, t + 2)
                cases.advance(db, profile, row.id, "verify", {}, t + DAY)
                if stage == "verify":
                    continue
                cases.advance(db, profile, row.id, "verify", {}, t + DAY * 3)
                if stage == "relist":
                    cases.advance(db, profile, row.id, "relist", {}, anchor - DAY)
        db.add(Audit(at=anchor, actor_id=None, profile_id=profile.id, event="discovery.completed"))
        ops.report(db, profile)
        scheduler.schedule(db, profile, now())
    pretend_autopilot(db, primary[1])


FIRST = "Bluefern Quillstone Marlow Tidewell Ashgrove Copperline Fernhollow Glasswing".split()
SECOND = ("Data", "Insights", "Audiences", "Leads", "Records", "Reach", "Signals", "Lists")


def pretend_autopilot(db, profile):
    """Invented progress for invented brokers. No mailbox exists and nothing is sent."""
    start = now() - 38 * DAY
    sender = "avery@example.test"
    chosen = [
        f["id"]
        for f in identity.identifiers(profile)
        if f["kind"] in ("first_name", "last_name", "email")
    ]
    plan = {
        "fields": chosen,
        "groups": ["filed"],
        "include_new": True,
        "summary": True,
        "daily": 40,
        "repeat_days": 180,
        "routes": [],
        "scope": {},
        "existing": [],
    }
    plan["digest"] = autopilot.digest(autopilot._values(profile, chosen), sender, plan)
    box = autopilot.Mailbox(profile_id=profile.id, revision=uid(), status="ok", checked_at=now())
    box.encrypted = seal({"address": sender}, f"mailbox:{profile.id}:{box.revision}")
    db.add(box)
    db.add(
        autopilot.Grant(
            profile_id=profile.id,
            enabled=True,
            granted_at=start,
            summary_at=start,
            encrypted=seal(plan, f"grant:{profile.id}"),
        )
    )
    names = [f"{a} {b}" for b in SECOND for a in FIRST]
    for index, name in enumerate(names):
        row = autopilot.Outreach(
            id=uid(),
            profile_id=profile.id,
            route_id=f"demo-{index}",
            created_at=start,
            due_at=start + index,
            state="queued",
        )
        host = name.lower().replace(" ", "-") + ".test"
        row.encrypted = seal(
            {"brokers": ["demo-kite"], "names": [name], "reply": None}, row.context
        )
        db.add(row)
        if index >= 58:
            continue
        row.sent_at = row.claimed_at = start + index * DAY // 2
        row.state = "sent"
        category = (
            "needs_you"
            if index in (7, 31)
            else "bounced"
            if index == 19
            else ("done", "done", "no_record", "acknowledged", None)[index % 5]
        )
        if category:
            autopilot.note_reply(db, row, category, host, row.sent_at + 2 * DAY)
    for site in routes.guided()[:7]:
        db.add(
            autopilot.GuidedCheck(
                profile_id=profile.id,
                broker_id=site["id"],
                done_at=start,
                due_at=start + 180 * DAY,
            )
        )
