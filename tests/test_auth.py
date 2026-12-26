"""HTTP exercise of the account boundary with generated, ephemeral credentials."""

import secrets

import pyotp
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select

from app import auth, identity
from app.config import settings
from app.crypto import seal, unseal
from app.db import Audit, now


@pytest.fixture()
def http(db):
    app = FastAPI()
    app.include_router(auth.router)
    app.include_router(identity.router)
    with TestClient(app, base_url="https://testserver") as client:
        yield client


@pytest.fixture()
def login_data(db):
    creds = {"username": "sample.adult", "password": secrets.token_urlsafe(24)}
    auth.create_user(db, **creds)
    db.commit()
    return creds


def signin(http, login_data):
    response = http.post("/api/login", json=login_data)
    assert response.status_code == 200
    http.headers["X-CSRF-Token"] = response.json()["csrf"]
    return response


def test_envelope_separation_and_key_loss(monkeypatch):
    field = {"identifier": "example@example.invalid"}
    one = seal(field, "subject-a:identity")
    assert one != seal(field, "subject-a:identity")
    assert "example" not in one and unseal(one, "subject-a:identity") == field
    for envelope, context in [
        (one, "subject-b:identity"),
        (one, "subject-a:evidence"),
        (one[:-4] + "AAAA", "subject-a:identity"),
        ("v2." + one, "subject-a:identity"),
        ("v1.\x00", "subject-a:identity"),
    ]:
        with pytest.raises(ValueError):
            unseal(envelope, context)
    monkeypatch.setattr(settings, "key", secrets.token_bytes(32))
    with pytest.raises(ValueError):
        unseal(one, "subject-a:identity")


def test_provisioning_disallows_weak_credentials(db):
    with pytest.raises(ValueError):
        auth.create_user(db, "sample", secrets.token_hex(3))
    with pytest.raises(ValueError):
        auth.create_user(db, "sample@example.invalid", secrets.token_urlsafe(32))
    secret = secrets.token_urlsafe(32)
    first = auth.create_user(db, "sample1", secret)
    second = auth.create_user(db, "sample2", secret)
    assert first.password_hash.startswith("$argon2id$")
    assert first.password_hash != second.password_hash
    assert secret not in first.password_hash
    with pytest.raises(ValueError):
        auth.create_user(db, "SAMPLE1", secret)


def test_opaque_cookie_csrf_and_revocation(http, db, login_data, monkeypatch):
    monkeypatch.setattr(settings, "secure_cookie", True)
    res = signin(http, login_data)
    header = res.headers["set-cookie"].lower()
    for expected in ("__host-family_privacy=", "httponly", "secure", "samesite=strict", "path=/"):
        assert expected in header
    token = http.cookies.get(auth._cookie())
    stored = db.scalar(select(auth.WebSession))
    assert token not in [stored.id, stored.csrf]
    assert stored.id != res.json()["csrf"]
    assert not {"password_hash", "totp", "password", "token"}.intersection(res.json())
    for csrf in ["", "different"]:
        assert http.post("/api/logout", headers={"X-CSRF-Token": csrf}).status_code == 403
    assert http.post("/api/logout").status_code == 200
    http.cookies.set(auth._cookie(), token)
    assert http.post("/api/logout").status_code == 401


@pytest.mark.parametrize("expired", ["idle", "absolute"])
def test_session_expiry(http, db, login_data, expired):
    signin(http, login_data)
    session = db.scalar(select(auth.WebSession))
    if expired == "idle":
        session.touched = now() - auth.IDLE
    else:
        session.expires = now()
    db.commit()
    assert http.post("/api/logout").status_code == 401


def test_lockout_is_durable_and_generic(http, db, login_data, monkeypatch):
    bad = login_data | {"password": secrets.token_urlsafe(24)}
    unknown = http.post("/api/login", json=bad | {"username": "nobody"})
    for _ in range(auth.MAX_FAILURES):
        res = http.post("/api/login", json=bad)
        assert res.status_code == 401
        assert res.json() == unknown.json()
    assert http.post("/api/login", json=login_data).status_code == 429
    events = db.scalars(select(Audit.event)).all()
    assert events.count("authentication.failed") == auth.MAX_FAILURES
    assert all(bad["password"] not in event and bad["username"] not in event for event in events)
    monkeypatch.setattr(auth, "now", lambda: now() + auth.LOCKOUT + 1)
    signin(http, login_data)


def test_second_factor_requires_fresh_code_and_rotates(http, db, login_data, monkeypatch):
    at = now()
    monkeypatch.setattr(auth, "now", lambda: at)
    signin(http, login_data)
    token = http.cookies.get(auth._cookie())
    secret = http.post("/api/mfa/start", json={"password": login_data["password"]}).json()["secret"]
    pending = db.scalar(select(auth.WebSession)).pending
    assert secret not in pending
    code = pyotp.TOTP(secret)
    otp = code.at(at)
    other = TestClient(http.app, base_url="https://testserver")
    signin(other, login_data)
    assert other.post("/api/mfa/enable", json={"otp": otp}).status_code == 409
    enabled = http.post("/api/mfa/enable", json={"otp": otp})
    assert enabled.json()["mfa_enabled"]
    assert enabled.json()["csrf"] != http.headers["X-CSRF-Token"]
    assert http.cookies.get(auth._cookie()) != token
    assert other.post("/api/logout").status_code == 401
    assert secret not in db.scalar(select(auth.User)).totp
    assert http.post("/api/login", json=login_data).status_code == 401
    assert http.post("/api/login", json=login_data | {"otp": otp}).status_code == 401
    at += 30
    signin(http, login_data | {"otp": code.at(at)})
    auth_body = {"password": login_data["password"], "otp": code.at(at)}
    assert http.post("/api/mfa/disable", json=auth_body).status_code == 403
    at += 30
    res = http.post("/api/mfa/disable", json=auth_body | {"otp": code.at(at)})
    assert res.status_code == 200 and not res.json()["mfa_enabled"]
    signin(http, login_data)


def test_enrollment_expires(http, login_data, monkeypatch):
    signin(http, login_data)
    secret = http.post("/api/mfa/start", json={"password": login_data["password"]}).json()["secret"]
    monkeypatch.setattr(auth, "now", lambda: now() + 301)
    code = pyotp.TOTP(secret).at(auth.now())
    assert http.post("/api/mfa/enable", json={"otp": code}).status_code == 409


def test_password_change_revokes_sessions(http, login_data):
    other = TestClient(http.app, base_url="https://testserver")
    signin(http, login_data)
    signin(other, login_data)
    changed = secrets.token_urlsafe(32)
    result = http.post(
        "/api/password", json={"password": login_data["password"], "new_password": changed}
    )
    assert result.status_code == 200
    assert other.post("/api/logout").status_code == 401
    assert http.post("/api/login", json=login_data).status_code == 401
    signin(http, login_data | {"password": changed})


def test_demo_account_has_no_credential_changes(http, db):
    creds = {"username": "demo", "password": secrets.token_urlsafe(24)}
    auth.create_user(db, **creds)
    db.commit()
    signin(http, creds)
    assert http.post("/api/mfa/start", json={"password": creds["password"]}).status_code == 403


def test_polling_does_not_extend_idle_session(client, login_data, monkeypatch):
    start = now()
    monkeypatch.setattr(auth, "now", lambda: start)
    signin(client, login_data)
    monkeypatch.setattr(auth, "now", lambda: start + auth.IDLE - 1)
    assert client.get("/api/session").json()["user"]
    view = client.get("/api/household").json()
    pid = view["profiles"][0]["id"]
    assert client.get("/api/autopilot", params={"profile_id": pid}).status_code == 200
    assert client.get("/api/qualification", params={"profile_id": pid}).status_code == 200
    monkeypatch.setattr(auth, "now", lambda: start + auth.IDLE)
    assert client.get("/api/session").json()["user"] is None


def test_delegated_state_poll_does_not_extend_idle_session(db, client, login_data, monkeypatch):
    reader = {"username": "reader", "password": secrets.token_urlsafe(32)}
    auth.create_user(db, **reader)
    db.commit()
    signin(client, login_data)
    profile_id = client.get("/api/state").json()["profile"]["id"]
    body = {"profile_id": profile_id, "username": reader["username"], "grant": True}
    assert client.post("/api/delegate", json=body).status_code == 200
    start = now()
    monkeypatch.setattr(auth, "now", lambda: start)
    signin(client, reader)
    monkeypatch.setattr(auth, "now", lambda: start + auth.IDLE - 1)
    assert client.get("/api/state", params={"profile_id": profile_id}).status_code == 200
    monkeypatch.setattr(auth, "now", lambda: start + auth.IDLE)
    assert client.get("/api/session").json()["user"] is None


def test_main_boundary_filters_errors_before_disclosure(client, login_data):
    # Exercise application middleware and its real validation exception handlers.
    assert (
        client.post(
            "/api/login", headers={"origin": "https://cross-site.invalid"}, json=login_data
        ).status_code
        == 403
    )
    assert client.get("/api/session", headers={"host": "unexpected.invalid"}).status_code == 400
    bad = client.post("/api/login", json=login_data | {"otp": login_data["password"]})
    assert bad.status_code == 422 and login_data["password"] not in bad.text
    signin(client, login_data)
    state = client.get("/api/session")
    assert "no-store" in state.headers["cache-control"]
    assert state.headers["referrer-policy"] == "no-referrer"
    assert "frame-ancestors 'none'" in state.headers["content-security-policy"]
    assert state.headers["x-content-type-options"] == "nosniff"


def test_live_grant_redacts_and_revokes_case_access(db, client, login_data):
    peer = {"username": "reviewer", "password": secrets.token_urlsafe(24)}
    auth.create_user(db, **peer, admin=True)
    db.commit()
    signin(client, login_data)
    own = client.get("/api/state").json()["profile"]["id"]
    body = {"profile_id": own}
    edit = client.post(
        "/api/profile",
        json=body
        | {
            "identifiers": [
                {"kind": "name", "value": "Avery Bennett", "discover": True},
                {
                    "kind": "email",
                    "value": "avery@example.test",
                    "discover": True,
                    "brokers": ["demo-atlas"],
                },
                {"kind": "birth_year", "value": "1985", "discover": True},
            ]
        },
    )
    assert edit.status_code == 200
    result = client.post("/api/scan", json=body | {"broker_id": "demo-atlas"})
    assert result.status_code == 200
    case = client.get("/api/state").json()["cases"][0]
    assert case["preview"] and case["signals"] and case["urls"]
    with TestClient(client.app, headers={"origin": settings.origin}) as delegate:
        signin(delegate, peer)
        assert delegate.get("/api/state", params=body).status_code == 404
        grant = body | {"username": peer["username"], "grant": True}
        assert client.post("/api/delegate", json=grant).status_code == 200
        read = delegate.get("/api/state", params=body)
        assert read.status_code == 200
        payload = read.json()
        assert not payload["profile"]["owner"]
        assert not payload["profile"]["identifiers"]
        assert not payload["activity"] and not payload["jobs"] and not payload["messages"]
        shared = payload["cases"][0]
        assert not shared["preview"] and not shared["signals"] and not shared["urls"]
        assert not shared["actions"] and shared["exposure"] == case["exposure"]
        assert "avery@example.test" not in read.text
        assert case["preview"]["token"] not in read.text
        assert case["urls"][0] not in read.text
        for url, data in [
            ("/api/scan", {}),
            ("/api/profile", {"name": "Changed"}),
            ("/api/delegate", grant),
            ("/api/profile/delete", {"password": peer["password"]}),
            (
                "/api/cases/" + case["id"] + "/approve",
                {"options": {"token": case["preview"]["token"]}},
            ),
            ("/api/mail/preview", {"case_id": case["id"]}),
            ("/api/rights/preview", {"broker_id": "demo-atlas", "action": "access"}),
            ("/api/report", {}),
        ]:
            assert delegate.post(url, json=body | data).status_code == 404, url
        assert client.post("/api/delegate", json=grant | {"grant": False}).status_code == 200
        assert delegate.get("/api/state", params=body).status_code == 404


@pytest.fixture()
def household_mode(monkeypatch):
    """Production policy exercised on an isolated SQLite fixture, with synthetic data only."""
    monkeypatch.setattr(settings, "demo", False)
    monkeypatch.setattr(settings, "recurring", False)
    monkeypatch.setattr(settings, "discovery", False)
    monkeypatch.setattr(settings, "secure_cookie", True)
    monkeypatch.setattr(settings, "origin", "https://testserver")


@pytest.fixture()
def household(household_mode, db):
    from app.main import app

    credentials = {"username": "synthetic-admin", "password": secrets.token_urlsafe(24)}
    auth.create_user(db, **credentials, admin=True)
    db.commit()
    with TestClient(app, base_url=settings.origin, headers={"origin": settings.origin}) as client:
        yield client, credentials


def enroll(client, credentials):
    setup = client.post("/api/mfa/start", json={"password": credentials["password"]})
    assert setup.status_code == 200
    code = pyotp.TOTP(setup.json()["secret"])
    previous = client.headers["X-CSRF-Token"]
    enrolled = client.post("/api/mfa/enable", json={"otp": code.at(auth.now())})
    assert enrolled.status_code == 200
    state = enrolled.json()
    assert state["mfa_enabled"] and not state["mfa_required"]
    assert previous != state["csrf"]
    client.headers["X-CSRF-Token"] = state["csrf"]
    return code


def test_pending_household_mfa_is_a_restricted_session(household, monkeypatch):
    client, credentials = household
    at = now()
    monkeypatch.setattr(auth, "now", lambda: at)
    assert client.post("/api/demo", json={}).status_code == 404
    initial = signin(client, credentials).json()
    assert initial["mfa_required"] and not initial["mfa_enabled"]
    assert client.get("/api/session").json()["user"]["mfa_required"]
    assert client.get("/api/state?vault=true").status_code == 403
    assert client.get("/api/brokers/any").status_code == 403
    ref = {"profile_id": identity.uid()}
    for endpoint, body in (
        ("profile", ref | {"authorized": True}),
        ("scan", ref),
        ("report", ref),
        ("delegate", ref | {"username": "other", "grant": True}),
        ("sessions/revoke", {"password": credentials["password"]}),
        ("mfa/disable", {"password": credentials["password"]}),
    ):
        assert client.post("/api/" + endpoint, json=body).status_code == 403
    assert client.post("/api/stop", json={"stopped": True}).status_code == 200
    assert client.post("/api/stop", json={"stopped": False}).status_code == 403
    assert client.post("/api/logout").status_code == 200
    signin(client, credentials)
    replacement = secrets.token_urlsafe(24)
    changed = client.post(
        "/api/password", json={"password": credentials["password"], "new_password": replacement}
    )
    assert changed.json()["mfa_required"]
    credentials["password"] = replacement
    client.headers["X-CSRF-Token"] = changed.json()["csrf"]
    assert client.get("/api/state").status_code == 403
    code = enroll(client, credentials)
    assert client.post("/api/stop", json={"stopped": False}).status_code == 200
    assert client.get("/api/state").status_code == 200
    at += 30
    assert (
        client.post(
            "/api/mfa/disable", json={"password": replacement, "otp": code.at(at)}
        ).status_code
        == 403
    )
    assert client.post("/api/logout").status_code == 200
    assert client.post("/api/login", json=credentials).status_code == 401
    assert signin(client, credentials | {"otp": code.at(at)}).json()["mfa_enabled"]


def test_household_stale_vault_write_and_default_minimization(household):
    client, credentials = household
    signin(client, credentials)
    enroll(client, credentials)
    profile = client.get("/api/state").json()["profile"]
    assert not profile["vault_loaded"] and not profile["identifiers"]
    body = {
        "profile_id": profile["id"],
        "identifiers": [{"kind": "email", "value": "private@example.test"}],
    }
    assert client.post("/api/profile", json=body).status_code == 422
    body["policy_version"] = profile["policy_version"]
    saved = client.post("/api/profile", json=body)
    assert saved.status_code == 200
    assert saved.json()["policy_version"] == profile["policy_version"] + 1
    assert "private@example.test" not in saved.text
    stale = client.post("/api/profile", json=body | {"identifiers": []})
    assert stale.status_code == 409
    assert "private@example.test" not in client.get("/api/state").text
    revealed = client.get("/api/state?vault=true").json()["profile"]
    assert (
        revealed["vault_loaded"] and revealed["identifiers"][0]["value"] == "private@example.test"
    )
    updated = client.post(
        "/api/profile",
        json=body | {"identifiers": [], "policy_version": revealed["policy_version"]},
    )
    assert updated.status_code == 200
    assert not client.get("/api/state?vault=true").json()["profile"]["identifiers"]


def test_stopped_operator_recovery_revokes_and_requires_new_factor(household, monkeypatch):
    from app import cli

    client, credentials = household
    signin(client, credentials)
    enroll(client, credentials)
    replacement = secrets.token_urlsafe(24)
    monkeypatch.setattr(cli.sys, "argv", ["app.cli", "reset-access", credentials["username"]])
    monkeypatch.setattr(cli.sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(cli.getpass, "getpass", lambda _: replacement)
    with pytest.raises(ValueError):
        cli.main()
    assert client.post("/api/stop", json={"stopped": True}).status_code == 200
    cli.main()
    assert client.get("/api/session").json()["user"] is None
    credentials["password"] = replacement
    assert signin(client, credentials).json()["mfa_required"]
    assert client.get("/api/state").status_code == 403
    assert client.post("/api/stop", json={"stopped": False}).status_code == 403
    enroll(client, credentials)
    assert client.get("/api/state").json()["stopped"]
