"""Only an authorized guardian can record a concern. No external path receives it."""

import secrets
from datetime import UTC, datetime

import pyotp
import pytest
from sqlalchemy import select

from app import auth, identity, operations
from app.config import settings
from app.crypto import seal
from app.db import Audit, now
from app.models import Installation, Task

YEAR = datetime.now(UTC).year
BASE = "/api/dependents"


def _login(client, username, password):
    result = client.post("/api/login", json={"username": username, "password": password})
    assert result.status_code == 200
    client.headers["X-CSRF-Token"] = result.json()["csrf"]


@pytest.fixture
def guardian(client, db):
    password = secrets.token_urlsafe(24)
    user = auth.create_user(db, "synthetic-guardian", password)
    db.commit()
    _login(client, user.username, password)
    profile = db.scalar(select(identity.Profile).filter_by(owner_id=user.id))
    return user, profile, password


def _declaration(profile, **changes):
    return {
        "profile_id": profile.id,
        "relationship": "parent",
        "label": "Clover",
        "birth_year": YEAR - 8,
        "authority_confirmed": True,
        **changes,
    }


def _enroll(client, profile, **changes):
    result = client.post(BASE, json=_declaration(profile, **changes))
    assert result.status_code == 200, result.text
    return {"profile_id": profile.id, "dependent_id": result.json()["id"]}


def _entries(client, profile):
    result = client.get(BASE, params={"profile_id": profile.id})
    assert result.status_code == 200
    return result.json()["entries"]


def _observe(client, scope, **changes):
    body = {**scope, "broker_id": "spokeo", "outcome": "possible", **changes}
    return client.post(BASE + "/observe", json=body)


def test_local_observation_has_no_adult_identity_or_dispatch_path(client, db, guardian):
    from app.autopilot import Outreach
    from app.cases import Case

    _, profile, _ = guardian
    scope = _enroll(client, profile)
    observation = _observe(client, scope)
    assert observation.status_code == 200
    assert observation.json()["state"] == "review"
    (entry,) = _entries(client, profile)
    assert entry["label"] == "Clover" and entry["age_band"] == "child"
    assert entry["observations"] == [observation.json()]
    assert "birth_year" not in entry and entry["review_removal"] is False

    from app.dependents import Dependent

    row = db.get(Dependent, scope["dependent_id"])
    assert "Clover" not in row.encrypted and "spokeo" not in row.encrypted
    assert identity.identifiers(profile) == []
    assert list(db.scalars(select(identity.Profile))) == [profile]
    assert db.scalar(select(Case)) is None and db.scalar(select(Outreach)) is None
    assert all(
        a.target is None for a in db.scalars(select(Audit).where(Audit.event.like("dependent.%")))
    )
    state = client.get("/api/state?vault=true")
    assert state.status_code == 200 and "Clover" not in state.text
    assert scope["dependent_id"] not in state.text
    (task,) = state.json()["tasks"]
    assert (
        task["kind"] == "guardian_review" and task["broker_id"] is None and task["case_id"] is None
    )
    assert (
        client.post(
            f"/api/tasks/{task['id']}/complete", json={"profile_id": profile.id}
        ).status_code
        == 409
    )
    assert client.get("/api/state", params={"profile_id": scope["dependent_id"]}).status_code == 404


def test_enrollment_rejects_secrets_implicit_authority_and_inappropriate_age(client, guardian):
    _, profile, _ = guardian
    for bad in [
        {"authority_confirmed": False},
        {"authority_confirmed": 1},
        {"relationship": "relative"},
        {"birth_year": YEAR + 1},
        {"birth_year": YEAR - 18, "agreement": True},
        {"birth_year": YEAR - 13},
        {"relationship": "adult_guardian", "birth_year": None},
        {"relationship": "adult_guardian", "agreement": True},
        {"label": "XXX-XX-XXXX"},
        {"label": "someone@example.test"},
        {"name": "Synthetic private"},
        {"days": 91},
        {"disclose": True},
    ]:
        result = client.post(BASE, json=_declaration(profile, **bad))
        assert result.status_code == 422, bad
        assert "Synthetic private" not in result.text
    assert _entries(client, profile) == []
    _enroll(client, profile, birth_year=YEAR - 13, agreement=True)
    assert client.post(BASE, json=_declaration(profile)).status_code == 409
    _enroll(
        client,
        profile,
        label="Fern",
        relationship="adult_guardian",
        birth_year=None,
        agreement=True,
    )
    assert {entry["age_band"] for entry in _entries(client, profile)} == {"teen", "adult"}


def test_household_declaration_requires_fresh_account_verification(
    client, db, guardian, monkeypatch
):
    user, profile, password = guardian
    monkeypatch.setattr(settings, "demo", False)
    db.get(Installation, 1).sentinel = seal({"demo": False}, "installation")
    profile.synthetic = False
    db.commit()
    assert client.post(BASE, json=_declaration(profile)).status_code == 403
    secret = pyotp.random_base32()
    user.totp = seal(secret, f"totp:{user.id}")
    db.commit()
    assert client.post(BASE, json=_declaration(profile)).status_code == 403
    assert (
        client.post(
            BASE, json=_declaration(profile, verification={"password": password})
        ).status_code
        == 403
    )
    otp = {"password": password, "otp": pyotp.TOTP(secret).now()}
    _enroll(client, profile, verification=otp)
    replay = client.post(BASE, json=_declaration(profile, label="Fern", verification=otp))
    assert replay.status_code == 403
    assert password not in replay.text and len(_entries(client, profile)) == 1


def test_admin_and_delegate_cannot_inspect_or_use_another_guardians_scope(client, db, guardian):
    _, victim, _ = guardian
    scope = _enroll(client, victim)
    observation = _observe(client, scope).json()
    password = secrets.token_urlsafe(24)
    user = auth.create_user(db, "synthetic-admin", password, admin=True)
    own = db.scalar(select(identity.Profile).filter_by(owner_id=user.id))
    db.add(identity.Delegation(profile_id=victim.id, user_id=user.id))
    db.commit()
    _login(client, user.username, password)
    assert client.get(BASE, params={"profile_id": victim.id}).status_code == 404
    assert _entries(client, own) == []
    delegated = client.get("/api/state", params={"profile_id": victim.id, "vault": True})
    assert "Clover" not in delegated.text and "guardian_review" not in delegated.text
    for pid in (own.id, victim.id):
        forged = {**scope, "profile_id": pid}
        assert _observe(client, forged).status_code == 404
        body = {
            **forged,
            "observation_id": observation["id"],
            "broker_id": "spokeo",
            "decision": "hold",
        }
        assert client.post(BASE + "/review", json=body).status_code == 404
        assert client.post(BASE + "/revoke", json=forged).status_code == 404
    assert db.scalar(select(Task)).completed_at is None


def test_policy_gate_cannot_upgrade_ambiguous_findings_or_replay_a_decision(client, db, guardian):
    _, profile, _ = guardian
    scope = _enroll(client, profile, review_removal=True)
    observed = _observe(client, scope).json()
    assert _observe(client, scope, outcome="not_seen").status_code == 409
    review = {
        **scope,
        "broker_id": "spokeo",
        "observation_id": observed["id"],
        "decision": "assess",
        "corroborated": True,
        "provider_accepts_guardian": True,
        "authority_checked": True,
        "eligibility_checked": True,
    }
    assert (
        client.post(BASE + "/review", json={**review, "broker_id": "demo-atlas"}).status_code == 409
    )
    assert client.post(BASE + "/review", json={**review, "submit": True}).status_code == 422
    assert (
        client.post(BASE + "/review", json={**review, "corroborated": False}).json()["state"]
        == "held"
    )
    assert client.post(BASE + "/review", json=review).status_code == 409
    assert db.scalar(select(Task)).completed_at is not None
    candidate = _observe(client, scope).json()
    review["observation_id"] = candidate["id"]
    result = client.post(BASE + "/review", json=review)
    assert result.json()["state"] == "manual_only"
    assert not db.scalar(select(Task).filter_by(completed_at=None))
    assert _observe(client, scope, outcome="unknown").json()["state"] == "unknown"
    assert _observe(client, scope, outcome="not_seen").json()["state"] == "unverified"
    assert _observe(client, scope, outcome="verified").status_code == 422
    assert _observe(client, scope, url="https://private.test/").status_code == 422
    assert _observe(client, scope, broker_id="unknown-provider").status_code == 404


def test_default_scope_allows_holding_only_and_stops_do_not_block_revocation(client, db, guardian):
    _, profile, _ = guardian
    scope = _enroll(client, profile)
    observed = _observe(client, scope).json()
    review = {
        **scope,
        "broker_id": "spokeo",
        "observation_id": observed["id"],
        "decision": "assess",
    }
    assert client.post(BASE + "/review", json=review).status_code == 403
    review["decision"] = "hold"
    system = db.get(Installation, 1)
    for row, key, stopped in [
        (system, "paused", '["spokeo"]'),
        (profile, "suspended", True),
        (profile, "authorized", False),
        (system, "stopped", True),
    ]:
        prior = getattr(row, key)
        setattr(row, key, stopped)
        db.commit()
        assert client.post(BASE + "/review", json=review).status_code == 409
        setattr(row, key, prior)
    system.stopped = True
    db.commit()
    assert client.post(BASE + "/revoke", json=scope).status_code == 200
    assert _entries(client, profile) == []
    assert db.scalar(select(Task).filter_by(completed_at=None)) is None
    system.stopped = False
    db.commit()
    assert _observe(client, scope).status_code == 404
    assert client.post(BASE + "/review", json=review).status_code == 404


@pytest.mark.parametrize("turning", [13, 18])
def test_age_transition_denies_access_even_without_a_worker_then_purges(
    client, db, guardian, monkeypatch, turning
):
    _, profile, _ = guardian
    from app import dependents

    cutoff = int(datetime(YEAR + 1, 1, 1, tzinfo=UTC).timestamp())
    monkeypatch.setattr(dependents, "now", lambda: cutoff - 3600)
    scope = _enroll(client, profile, birth_year=YEAR + 1 - turning, agreement=turning == 18)
    _observe(client, scope)
    assert _entries(client, profile)[0]["expires"] == cutoff
    monkeypatch.setattr(dependents, "now", lambda: cutoff)
    assert _entries(client, profile) == []
    assert _observe(client, scope).status_code == 409
    operations.purge(db, profile)
    db.commit()
    assert db.get(dependents.Dependent, scope["dependent_id"]) is None
    assert db.scalar(select(Task).filter_by(completed_at=None)) is None


def test_retention_and_grant_expiry_are_independent(client, db, guardian, monkeypatch):
    _, profile, _ = guardian
    from app import dependents

    start = now()
    profile.retention_days = 1
    db.commit()
    monkeypatch.setattr(dependents, "now", lambda: start)
    scope = _enroll(client, profile, days=3)
    _observe(client, scope)
    monkeypatch.setattr(dependents, "now", lambda: start + 2 * operations.DAY)
    monkeypatch.setattr(operations, "now", dependents.now)
    operations.purge(db, profile)
    db.commit()
    assert _entries(client, profile)[0]["observations"] == []
    assert db.scalar(select(Task).filter_by(completed_at=None)) is None
    monkeypatch.setattr(dependents, "now", lambda: start + 3 * operations.DAY)
    assert _observe(client, scope).status_code == 409


def test_context_binding_and_owner_delete(client, db, guardian):
    from app.dependents import Dependent

    _, profile, password = guardian
    first = _enroll(client, profile)
    second = _enroll(client, profile, label="Fern")
    a, b = [db.get(Dependent, scope["dependent_id"]) for scope in (first, second)]
    a.encrypted = b.encrypted
    db.commit()
    rejected = client.get(BASE, params={"profile_id": profile.id})
    assert rejected.status_code == 500 and "Fern" not in rejected.text
    result = client.post(
        "/api/profile/delete", json={"profile_id": profile.id, "password": password}
    )
    assert result.status_code == 200
    assert db.scalar(select(Dependent)) is None


def test_upgrade_downgrade_and_restore_never_reinstate_authority(
    client, db, guardian, tmp_path, monkeypatch
):
    import base64
    import json

    from alembic import command
    from alembic.config import Config
    from sqlalchemy import inspect
    from sqlalchemy.orm import sessionmaker

    from app import backup
    from app import db as database

    _, profile, _ = guardian
    _observe(client, _enroll(client, profile))
    key = tmp_path / "key"
    key.write_bytes(base64.b64encode(secrets.token_bytes(32)))
    monkeypatch.setattr(settings, "backup_key_file", str(key))
    archive = tmp_path / "snapshot.fpb"
    with database.Sessions.begin() as source:
        backup.snapshot(source, archive)
    assert "dependents" not in json.loads(backup._box().decrypt(archive.read_bytes()))["tables"]
    target = database.make_engine("sqlite:///" + str(tmp_path / "target.sqlite3"))
    monkeypatch.setattr(database, "engine", target)
    config = Config("alembic.ini")
    try:
        command.upgrade(config, "f501a1b2c3d4")
        assert inspect(target).has_table("dependents")
        command.downgrade(config, "e8b2f6a9c4d3")
        assert not inspect(target).has_table("dependents")
        command.upgrade(config, "head")
        from app.dependents import Dependent

        with sessionmaker(target).begin() as restored:
            backup.restore(restored, archive)
            assert restored.scalar(select(Dependent)) is None
            assert restored.scalar(select(Task).filter_by(kind="guardian_review")) is None
    finally:
        target.dispose()


def test_expired_observation_never_blocks_a_fresh_one_while_retention_worker_offline(
    client, db, guardian, monkeypatch
):
    from app import dependents

    _, profile, _ = guardian
    profile.retention_days = 1
    db.commit()
    start = now()
    monkeypatch.setattr(dependents, "now", lambda: start)
    scope = _enroll(client, profile)
    initial = _observe(client, scope).json()["id"]
    monkeypatch.setattr(dependents, "now", lambda: start + 2 * operations.DAY)
    assert not _entries(client, profile)[0]["observations"]
    result = _observe(client, scope)
    assert result.status_code == 200
    assert result.json()["id"] != initial
    assert db.get(Task, initial) is None


def test_catalog_restrictions_override_positive_guardian_assessment(client, guardian):
    _, profile, _ = guardian
    scope = _enroll(client, profile, review_removal=True)
    assert _observe(client, scope, broker_id="radaris").status_code == 409
    for broker in ("truepeoplesearch", "delistd-search4faces"):
        candidate = _observe(client, scope, broker_id=broker).json()
        result = client.post(
            BASE + "/review",
            json={
                **scope,
                "broker_id": broker,
                "observation_id": candidate["id"],
                "decision": "assess",
                "corroborated": True,
                "provider_accepts_guardian": True,
                "authority_checked": True,
                "eligibility_checked": True,
            },
        )
        assert result.json()["state"] == "restricted"


def test_private_guardian_draft_needs_latest_review_and_manual_confirmation(client, db, guardian):
    from app.autopilot import Outreach
    from app.cases import Case

    _, profile, _ = guardian
    subject = _enroll(client, profile, review_removal=True)
    obs = _observe(client, subject).json()
    target = {**subject, "broker_id": "spokeo", "observation_id": obs["id"]}
    body = {**target, "action": "draft", "confirmed_listing": True}
    path = BASE + "/draft"
    assert client.post(path, json=body).status_code == 409
    checks = dict(
        decision="assess",
        corroborated=True,
        provider_accepts_guardian=True,
        authority_checked=True,
        eligibility_checked=True,
    )
    assert client.post(BASE + "/review", json=target | checks).json()["state"] == "manual_only"
    for change in (
        {"confirmed_listing": False},
        {"broker_id": "whitepages"},
        {"action": "record_sent", "sent_manually": True},
    ):
        assert client.post(path, json=body | change).status_code == 409
    assert client.post(path, json=body | {"url": "https://example.test"}).status_code == 422
    result = client.post(path, json=body).json()["draft"]
    assert "Spokeo" in result and "Clover" not in result and "[exact listing URL]" in result
    assert not db.scalar(select(Outreach)) and not db.scalar(select(Case))
    assert "drafted_at" not in client.get("/api/state").text
    record = body | {"action": "record_sent"}
    assert client.post(path, json=record).status_code == 409
    record["sent_manually"] = True
    assert client.post(path, json=record).json() == {"recorded": True}
    assert client.post(path, json=record).status_code == 409
    assert _entries(client, profile)[0]["observations"][0]["requested_at"]
    newer = _observe(client, subject).json()
    target["observation_id"] = newer["id"]
    assert client.post(BASE + "/review", json=target | checks).json()["state"] == "manual_only"
    assert _observe(client, subject, outcome="not_seen").status_code == 200
    assert client.post(path, json=body | target).status_code == 409
    assert client.post(BASE + "/revoke", json=subject).status_code == 200
    assert client.post(path, json=body | target).status_code == 404
