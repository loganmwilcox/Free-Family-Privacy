import json
import secrets

import pytest
from fastapi import HTTPException
from sqlalchemy import func, select

from app import cases
from app.auth import create_user
from app.config import settings
from app.identity import Profile, identifiers, save_profile
from app.workflows import directory
from app.workflows.recipes import SITES
from app.workflows.store import Evidence, File, Submission


@pytest.fixture
def person(db, adult, profile):
    values = {
        "first_name": "Avery",
        "last_name": "Bennett",
        "birth_year": "1985",
        "email": "avery@example.test",
        "address": "100 Example Lane, Testville, TN 37000",
    }
    save_profile(
        db,
        adult,
        profile,
        {
            "identifiers": [
                {
                    "kind": kind,
                    "value": v,
                    "discover": True,
                    "brokers": list(SITES) if kind == "email" else [],
                }
                for kind, v in values.items()
            ]
        },
    )
    db.commit()
    return profile


def state(db, person, key="demo-atlas", **kwargs):
    return next(c for c in cases.case_states(db, person, **kwargs) if c["broker_id"] == key)


def act(db, person, case, action, at, **options):
    if action == "approve" and "token" not in options:
        options["token"] = state(db, person, case.broker_id)["preview"]["token"]
    return cases.advance(db, person, case.id, action, options, at)


def submit(db, person, *, key="demo-atlas", recurring=False):
    c = cases.scan(db, person, key, 1)
    act(db, person, c, "approve", 2, recurring=recurring)
    act(db, person, c, "submit", 3)
    return c


def count(db):
    return db.scalar(select(func.count()).select_from(Submission))


def test_lifecycle_and_relisting(db, person, monkeypatch):
    monkeypatch.setattr(settings, "recurring", True)
    c = submit(db, person, recurring=True)
    assert c.progress == "submitted" and c.exposure == "confirmed"
    old_url = state(db, person)["url"]
    assert count(db) == 1
    with pytest.raises(HTTPException):
        act(db, person, c, "submit", 3)
    for t in range(4, 10):
        cases.scan(db, person, c.broker_id, t)
    assert count(db) == 1
    act(db, person, c, "confirm", 10)
    assert c.response == "suppression_confirmed" and c.exposure == "confirmed"
    assert c.verification != "verified"
    for _ in range(3):
        act(db, person, c, "verify", 11)
        assert c.verification == "first_check"
    act(db, person, c, "verify", 12)
    assert c.exposure == "absent" and c.verification == "verified"
    assert state(db, person)["history"][-1]["checked"] == [old_url]
    act(db, person, c, "relist", 14)
    new = state(db, person)
    assert new["url"] != old_url and new["exposure"] == "reappeared"
    assert new["progress"] == "submitted" and count(db) == 2
    assert any(h["event"] == "recurring_submission" for h in new["history"])
    assert all("exposure" in e for e in new["history"])


@pytest.mark.parametrize(
    "key", [k for k, rule in SITES.items() if rule.channel != "manual" and len(cases.scope(k)) == 1]
)
def test_each_operational_fixture(db, person, key):
    c = submit(db, person, key=key)
    data = state(db, person, key)
    assert len(data["urls"]) == (2 if key == "demo-elm" else 1)
    assert data["preview"]["fields"].keys() == {"email", "listing_url"}
    assert data["preview"]["destination"] == SITES[key].destination
    for t, action in enumerate(("confirm", "verify", "verify"), start=4):
        act(db, person, c, action, t)
    assert c.verification == "verified"
    assert state(db, person, key)["history"][-1]["checked"] == data["urls"]


def test_one_shared_receipt_then_independent_brand_checks(db, person):
    a = cases.scan(db, person, "demo-cove", 1)
    assert state(db, person, a.broker_id)["preview"] is None
    b = cases.scan(db, person, "demo-drift", 1)
    proposal = state(db, person, b.broker_id)["preview"]
    assert proposal["scope"] == ["demo-cove", "demo-drift"]
    assert proposal["fields"] == {"email": "avery@example.test"}
    act(db, person, a, "approve", 2)
    act(db, person, b, "submit", 3)
    act(db, person, a, "confirm", 4)
    assert count(db) == 1
    assert a.response == b.response == "suppression_confirmed"
    for t in (5, 6):
        cases.scan(db, person, a.broker_id, t)
    assert a.verification == "verified" and b.verification == "unverified"
    for t in (7, 8):
        cases.scan(db, person, b.broker_id, t)
    assert b.verification == "verified"


@pytest.mark.parametrize(
    ("key", "exposure"),
    [
        ("demo-kite", "possible"),
        ("demo-orbit", "unknown"),
        ("demo-maple", "no_match"),
        ("demo-lumen", "unknown"),
        ("demo-north", "unknown"),
        ("demo-pioneer", "unknown"),
    ],
)
def test_unsupported_or_wrong_identity_never_submitted(db, person, key, exposure):
    c = cases.scan(db, person, key, 1)
    shown = state(db, person, key)
    assert shown["exposure"] == exposure and shown["verification"] == "limited"
    assert shown["preview"] is None
    assert "unrelated@example.test" not in json.dumps(shown)
    for forged in ("approve", "submit", "confirm", "verify"):
        with pytest.raises(HTTPException):
            act(db, person, c, forged, 2, token="forged")
    assert count(db) == 0


def test_no_manual_override_and_dispute_persists(db, person):
    c = cases.scan(db, person, "demo-atlas", 1)
    act(db, person, c, "dispute", 2)
    cases.scan(db, person, "demo-atlas", 3)
    assert c.exposure == "disputed" and state(db, person)["preview"] is None
    with pytest.raises(HTTPException):
        cases.record(db, person, "demo-atlas", {"name": "Avery Bennett"}, 4)
    assert count(db) == 0


def test_stale_approval_and_recurring_revocation(db, person):
    c = cases.scan(db, person, "demo-atlas", 1)
    token = state(db, person)["preview"]["token"]
    with pytest.raises(HTTPException):
        act(db, person, c, "approve", 2, token="forged")
    act(db, person, c, "approve", 3, recurring=True)
    act(db, person, c, "revoke", 4)
    assert c.progress == "prepared" and not state(db, person)["recurring"]
    with pytest.raises(HTTPException):
        act(db, person, c, "approve", 5, token=token)
    with pytest.raises(HTTPException):
        act(db, person, c, "submit", 6)
    assert count(db) == 0


def test_policy_change_at_dispatch(db, adult, person):
    c = cases.scan(db, person, "demo-atlas", 1)
    act(db, person, c, "approve", 2)
    fields = identifiers(person)
    for f in fields:
        f["brokers"] = []
    save_profile(db, adult, person, {"identifiers": fields})
    act(db, person, c, "submit", 3)
    assert c.progress == "suspended" and count(db) == 0
    cases.scan(db, person, "demo-atlas", 4)
    assert state(db, person)["preview"] is None


def test_changed_workflow_suspends(db, person, monkeypatch):
    c = cases.scan(db, person, "demo-atlas", 1)
    act(db, person, c, "approve", 2)
    rule = SITES["demo-atlas"].model_copy(update={"terms": "changed"})
    monkeypatch.setitem(SITES, "demo-atlas", rule)
    act(db, person, c, "submit", 3)
    assert c.progress == "suspended" and count(db) == 0


def test_expired_confirmation(db, person):
    c = submit(db, person)
    act(db, person, c, "confirm", 100000)
    assert c.progress == "suspended" and c.verification != "verified"


def test_wrong_profile_or_revoked_consent(db, person):
    c = cases.scan(db, person, "demo-atlas", 1)
    user = create_user(db, "other", secrets.token_urlsafe(20))
    other = db.scalar(select(Profile).filter_by(owner_id=user.id))
    other.authorized = True
    assert cases.case_states(db, other) == []
    with pytest.raises(HTTPException) as denied:
        act(db, other, c, "submit", 2)
    assert denied.value.status_code == 404
    act(db, person, c, "approve", 3)
    person.authorized = False
    with pytest.raises(HTTPException):
        act(db, person, c, "submit", 4)
    assert count(db) == 0


def test_evidence_integrity_encryption_and_retention(db, person):
    c = submit(db, person)
    rows = db.scalars(select(Evidence)).all()
    for payload in [c.payload, *(e.payload for e in rows)]:
        assert "avery@" not in payload and "https://" not in payload
    redacted = state(db, person, redacted=True)
    assert "@" not in json.dumps(redacted) and "https" not in json.dumps(redacted)
    assert not redacted["actions"] and redacted["preview"] is None
    rows[0].payload, rows[1].payload = rows[1].payload, rows[0].payload
    with pytest.raises(ValueError):
        state(db, person)
    rows[0].payload, rows[1].payload = rows[1].payload, rows[0].payload
    c.verification = "verified"
    with pytest.raises(ValueError):
        File.load(c)
    c.verification = "unverified"
    cases.purge(db, person, 100)
    data = state(db, person)
    assert data["urls"] == [] and not data["recurring"] and len(data["history"]) == 1
    assert count(db) == 1


@pytest.mark.parametrize("failure", ["redirect", "payment", "error", "changed", "private"])
def test_parser_failures_never_mark_absent(db, person, monkeypatch, failure):
    c = submit(db, person)
    act(db, person, c, "confirm", 4)
    act(db, person, c, "verify", 5)
    saved = state(db, person)
    original = directory.serve

    def fail(*args):
        page = original(*args)
        match failure:
            case "redirect":
                return directory.Response("https://other.test/", 302, "")
            case "payment":
                return directory.Response(page.url, 402, page.content)
            case "error":
                return directory.Response(page.url, 200, "Login failed. No results.")
            case "changed":
                return directory.Response(page.url, 200, page.content + "<p>Captcha</p>")
            case "private":
                return directory.Response("http://169.254.169.254/", 200, page.content)

    monkeypatch.setattr(directory, "serve", fail)
    cases.scan(db, person, "demo-atlas", 100)
    failed = state(db, person)
    assert failed["exposure"] == saved["exposure"]
    assert failed["last_valid_at"] == saved["last_valid_at"]
    assert failed["verification"] == "first_check" and failed["health"] == "broken"


def test_crash_during_synthetic_write_is_atomic(db, person, monkeypatch):
    c = cases.scan(db, person, "demo-atlas", 1)
    act(db, person, c, "approve", 2)
    db.commit()
    with monkeypatch.context() as m:

        def crash(*args, **kwargs):
            raise RuntimeError("crash")

        m.setattr(File, "save", crash)
        with pytest.raises(RuntimeError):
            act(db, person, c, "submit", 3)
        db.rollback()
    assert count(db) == 0
    act(db, person, c, "submit", 4)
    db.commit()
    db.expire_all()
    with pytest.raises(HTTPException):
        act(db, person, c, "submit", 5)
    assert count(db) == 1


def test_manual_data_cannot_be_verified(db, person, monkeypatch):
    monkeypatch.setattr(
        cases.operations, "broker", lambda _: {"id": "manual", "domains": ["manual.test"]}
    )
    data = {"name": "Avery Bennett", "email": "avery@example.test", "birth_year": "1985"}
    for url in (
        "https://127.0.0.1/a",
        "http://manual.test/a",
        "https://a@manual.test/",
        "https://manual.test/?key=t",
    ):
        with pytest.raises(HTTPException):
            cases.record(db, person, "manual", dict(data, url=url), 1)
    c = cases.record(db, person, "manual", dict(data, url="https://manual.test/a"), 2)
    act(db, person, c, "marked_submitted", 3)
    act(db, person, c, "marked_confirmed", 4)
    assert c.verification == "limited" and c.exposure == "confirmed"
    assert count(db) == 0


def test_policy_changed_between_verification_observations(db, person, adult):
    c = submit(db, person)
    act(db, person, c, "confirm", 10)
    act(db, person, c, "verify", 11)
    fields = identifiers(person)
    for f in fields:
        if f["kind"] == "email":
            f["value"] = "jordan@example.test"
    save_profile(db, adult, person, {"identifiers": fields})
    cases.scan(db, person, c.broker_id, 12)
    assert c.verification == "first_check" and c.health == "restricted"
    assert c.progress == "suspended"


def test_owner_can_revoke_while_paused(db, person):
    c = cases.scan(db, person, "demo-atlas", 1)
    act(db, person, c, "approve", 2, recurring=True)
    person.suspended = True
    assert state(db, person)["actions"] == ["revoke"]
    act(db, person, c, "revoke", 3)
    assert not state(db, person)["actions"]
    assert not state(db, person)["recurring"]


def test_form_change_after_approval(db, person, monkeypatch):
    c = cases.scan(db, person, "demo-atlas", 1)
    act(db, person, c, "approve", 2)

    def changed_form(rule):
        return directory.Response(rule.destination, 200, '<form><input name="password"></form>')

    monkeypatch.setattr(directory, "form", changed_form)
    act(db, person, c, "submit", 3)
    assert c.progress == "suspended" and count(db) == 0


def test_visibility_is_encrypted_by_surface_and_never_authorizes(db, person):
    c = cases.scan(db, person, "demo-kite", 1)
    before = state(db, person, c.broker_id)
    for index, item in enumerate(before["visibility"], start=1):
        assert item["at"] is None and item["method"] == "unchecked"
        act(
            db,
            person,
            c,
            "visibility",
            10 + index,
            surface=item["surface"],
            result="claimed_suppressed",
            method="broker_statement",
        )
    act(
        db,
        person,
        c,
        "visibility",
        25,
        surface="subscriber",
        result="payment_required",
        method="owner_check",
    )
    after = state(db, person, c.broker_id)
    for key in ("exposure", "progress", "verification", "health", "response", "preview", "actions"):
        assert after[key] == before[key]
    surfaces = {v["surface"]: v for v in after["visibility"]}
    assert len(surfaces) == 7
    assert surfaces["subscriber"]["result"] == "payment_required"
    assert "paywall" in surfaces["subscriber"]["limitation"]
    assert surfaces["public"]["result"] == "claimed_suppressed"
    assert len([e for e in after["history"] if e["event"] == "visibility_reported"]) == 8
    assert "payment_required" not in c.payload
    assert state(db, person, c.broker_id, redacted=True)["visibility"] == []
    cases.purge(db, person, 20)
    rows = state(db, person, c.broker_id)["visibility"]
    assert [x["surface"] for x in rows if x["at"]] == ["subscriber"]
    with pytest.raises(HTTPException):
        act(
            db,
            person,
            c,
            "visibility",
            30,
            surface="public",
            result="verified",
            method="owner_check",
        )
    with pytest.raises(HTTPException):
        act(
            db,
            person,
            c,
            "visibility",
            31,
            surface="public",
            result="not_observed",
            method="owner_check",
            verify=True,
        )
    assert count(db) == 0


def test_deadlines_are_independent_of_visibility_and_rescans(db, person):
    c = submit(db, person)
    original = cases.case_due(c)
    assert original == 3 + SITES[c.broker_id].deadline_s
    act(
        db,
        person,
        c,
        "visibility",
        998,
        surface="subscriber",
        result="payment_required",
        method="owner_check",
    )
    cases.scan(db, person, c.broker_id, 999)
    assert cases.case_due(c) == original


def test_past_contact_may_match_but_cannot_be_disclosed(db, person, adult):
    fields = identifiers(person)
    for f in fields:
        if f["kind"] == "email":
            f["to_year"] = 2020
    save_profile(db, adult, person, {"identifiers": fields})
    c = cases.scan(db, person, "demo-atlas", 1)
    assert c.exposure == "confirmed"
    assert state(db, person)["preview"] is None


def test_shared_controller_requires_separate_field_consent_for_both_brands(db, person, adult):
    fields = identifiers(person)
    for f in fields:
        if f["kind"] == "email":
            f["brokers"] = ["demo-cove"]
    save_profile(db, adult, person, {"identifiers": fields})
    for key in ("demo-cove", "demo-drift"):
        cases.scan(db, person, key, 1)
    assert all(
        c["preview"] is None and "approve" not in c["actions"]
        for c in cases.case_states(db, person)
    )


def test_manual_duplicate_preserves_request_and_isolates_ambiguous_urls(db, person, monkeypatch):
    monkeypatch.setattr(
        cases.operations, "broker", lambda _: {"id": "manual", "domains": ["manual.test"]}
    )
    data = {
        "name": "Avery Bennett",
        "email": "avery@example.test",
        "birth_year": "1985",
        "url": "https://Manual.test/matched",
    }
    cases.record(db, person, "manual", {"url": "https://manual.test/unknown"}, 1)
    c = cases.record(db, person, "manual", data, 2)
    assert state(db, person, "manual")["urls"] == ["https://manual.test/matched"]
    act(db, person, c, "marked_submitted", 3)
    due = cases.case_due(c)
    cases.record(db, person, "manual", data, 4)
    assert c.progress == "submitted" and cases.case_due(c) == due
    with pytest.raises(HTTPException):
        cases.record(db, person, "manual", {"url": "https://manual.test/unknown"}, 5)
    act(db, person, c, "marked_confirmed", 6)
    cases.record(db, person, "manual", data, 7)
    assert c.response == "suppression_confirmed" and c.verification == "limited"


def test_retention_does_not_resume_disputed_listing(db, person):
    c = cases.scan(db, person, "demo-atlas", 1)
    act(db, person, c, "dispute", 2)
    cases.purge(db, person, 100)
    cases.scan(db, person, "demo-atlas", 101)
    assert c.progress == "dismissed" and c.exposure == "disputed"


def test_failed_checks_cannot_refresh_url_retention(db, person, monkeypatch):
    cases.scan(db, person, "demo-atlas", 1)

    def failed(*args):
        raise directory.ChangedSite

    monkeypatch.setattr(directory, "serve", failed)
    cases.scan(db, person, "demo-atlas", 100)
    cases.purge(db, person, 50)
    assert "atlas.test" not in json.dumps(state(db, person))
