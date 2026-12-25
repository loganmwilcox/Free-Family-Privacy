"""Private owner session with only synthetic evidence. Never reach a public site."""

import json

import pytest
from fastapi import HTTPException
from sqlalchemy import select

from app import ai, auth, backup, courier, identity, operations, qualification, qualify, visits
from app.db import now, uid
from app.models import InspectionRun, WebVisit
from tests import test_request_pilots as pilot

home = pilot.home


def test_guided_inspection_lease_scope_and_separate_holds(db, home, profile, adult, monkeypatch):
    identity.save_profile(
        db,
        adult,
        profile,
        {"identifiers": [{"kind": k, "value": v} for k, v in pilot.PERSON.items()]},
    )
    pid = profile.id
    start = qualification.Schedule(
        profile_id=pid, action="inspect", weekly=True, manifest=qualification.manifest()
    )
    qualification.schedule(start, adult, db)
    db.commit()
    assert "inspection_runs" not in {t.name for t in backup.tables()}
    state = qualification.status(pid, adult, db)
    assert not state["candidates"] and state["weekly"]
    assert state["resources"] == {
        site: list(visits.PROGRAMS[site].scripts) for site in ("peoplefinders", "spokeo")
    }
    assert state["destinations"] == qualify.destinations()
    clock = now()
    monkeypatch.setattr(qualification, "now", lambda: clock)
    monkeypatch.setattr(
        qualify,
        "inspect",
        lambda site, job: "form_observed" if site == "peoplefinders" else "missing",
    )
    first = qualification.acquire(db)
    assert first
    db.commit()
    assert not qualification.acquire(db)
    db.commit()
    clock += 310
    for _ in qualify.destinations():
        qualification.tick()
        clock += 25
    db.expire_all()
    state = qualification.status(pid, adult, db)
    assert state["candidates"] == ["peoplefinders"] and not state["pending"]
    assert "spokeo" in qualification.load(db.get(InspectionRun, pid))["quarantine"]
    assert state["due"] > clock + 6 * operations.DAY
    assert not db.scalar(select(WebVisit).where(WebVisit.site == "peoplefinders"))
    monkeypatch.setattr(type(adult), "mfa_enabled", property(lambda self: True))
    monkeypatch.setattr(auth, "reauthenticate", lambda *_: None)

    def request(url):
        return dict(
            site="peoplefinders",
            mine=True,
            digest=visits.PROGRAMS["peoplefinders"].digest,
            details=pilot.PERSON | {"profile_url": url},
        )

    def approve(urls):
        return qualification.commission(
            qualification.Commission(
                session=state["session"],
                profile_id=pid,
                verification={"password": "fake"},
                listings=[request(url) for url in urls],
            ),
            adult,
            db,
        )

    assert approve([pilot.PF, pilot.PF.replace("G-123", "G-423")]) == {"queued": 2}
    db.commit()
    with pytest.raises(HTTPException):
        approve([pilot.PF.replace("firstName=River", "firstName=%52iver")])
    db.rollback()
    rows = list(
        db.scalars(
            select(WebVisit).where(
                WebVisit.state == "queued", WebVisit.site.startswith("peoplefinders")
            )
        )
    )
    assert len(rows) == 2
    for row in rows:
        visits.available(db, row)
        visits.check(db, row, visits.read(row))
    report = qualification.status(pid, adult, db)["evidence"]
    assert len(report["attempts"]) == 2
    assert all(
        v not in json.dumps(report)
        for v in (
            pid,
            adult.id,
            pilot.PF,
            rows[1].site.split(".")[-1] if "." in rows[1].site else "G-423",
            state["session"],
            pilot.PERSON["email"],
        )
    )
    visits.halt(db, rows[0])
    assert rows[1].state == "queued" and "peoplefinders" in operations.delivery_holds(db, pid)
    qualification.schedule(qualification.Schedule(action="stop", profile_id=pid), adult, db)
    db.flush()
    with pytest.raises(HTTPException):
        visits.claim(db, (pid, rows[1].site))


@pytest.mark.parametrize(
    "to",
    [
        "",
        "To: someone@example.test",
        "To: me@example.test, other@example.test",
        "To: me@example.test\nCc: other@example.test",
    ],
)
def test_private_reply_and_bounce_require_exact_recipient(to):
    ref = uid()
    for sender in ("mailer-daemon", "support"):
        raw = f"From: {sender}@example.test\nSubject: [FP-{ref}]\n{to}\n\nSuppression completed".encode()
        result = courier.inspect_reply(raw, known={ref}, sender="me@example.test")
        assert not result["ref"] and not result["ai_used"]


def test_agent_cannot_opt_another_adult_into_local_model():
    calls = []
    ai.analyze_reply(
        {"provider": "ollama", "redact_pii": False},
        "Dear Representative Example, thank you.",
        [{"kind": "agent_name", "value": "Representative Example"}],
        invoker=lambda *args: calls.append(args[-1]),
    )
    assert calls and "Representative" not in calls[0] and "Example" not in calls[0]


@pytest.mark.parametrize("site,url", [("peoplefinders", pilot.PF), ("spokeo", pilot.SP)])
def test_token_substitution_at_click_fails(db, home, profile, adult, site, url):
    identity.save_profile(
        db,
        adult,
        profile,
        {"identifiers": [{"kind": k, "value": v} for k, v in pilot.PERSON.items()]},
    )
    rule = visits.PROGRAMS[site]
    row = visits.approve(db, profile, rule, pilot.PERSON | {"profile_url": url})
    row.state = "queued"
    key = profile.id, site
    proof, _ = visits.claim(db, key)
    for i, step in enumerate(rule.steps):
        msg = dict(
            op="step",
            index=i,
            url=rule.start,
            token_hashes={k: ("b" if step.submit else "a") * 64 for k in rule.steps[-2].tokens},
        )
        if step.submit:
            with pytest.raises(HTTPException):
                visits.handle(db, key, proof, msg)
            assert not visits.read(row)["sent"]
            break
        visits.handle(db, key, proof, msg)
        if not i:
            visits.handle(
                db,
                key,
                proof,
                dict(op="network", request=dict(url=rule.start, method="GET", headers={}, body="")),
            )


def test_terminal_hold_survives_revision_without_retaining_listing(
    db, home, profile, adult, monkeypatch
):
    identity.save_profile(
        db,
        adult,
        profile,
        {"identifiers": [{"kind": k, "value": v} for k, v in pilot.PERSON.items()]},
    )
    rule = visits.PROGRAMS["peoplefinders"]
    row = visits.approve(db, profile, rule, pilot.PERSON | dict(profile_url=pilot.PF))
    held = visits.listing_id(row)
    row.state = "owner_reported"
    visits.save(row, visits.read(row) | dict(sent=True, revoked=True))
    db.flush()
    monkeypatch.setitem(
        visits.PROGRAMS, rule.site, rule.model_copy(update={"revision": rule.revision + 1})
    )
    visits.purge(db, profile, now() + 2 * operations.DAY)
    assert visits.listing_id(row) == held and pilot.PF not in json.dumps(visits.read(row))
    assert rule.site in operations.delivery_holds(db, profile.id)
