"""Synthetic records created exclusively through the functioning domain services."""

import secrets

from sqlalchemy import select

from app import auth, cases, identity, scheduler
from app import operations as ops
from app.config import settings
from app.db import Audit, now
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
