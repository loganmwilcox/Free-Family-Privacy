"""Two isolated, synthetic, enrolled adults and a signed-out browser."""

import hashlib
import secrets
from concurrent.futures import ThreadPoolExecutor

import pyotp
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app import auth, invites, mandates, operations
from app.autopilot import GuidedCheck
from app.config import settings
from app.crypto import seal
from app.db import Audit, now
from app.identity import Profile
from app.main import app
from app.models import HouseholdInvite, HouseholdMandate
from tests import test_auth

household_mode = test_auth.household_mode


def browser():
    return TestClient(app, base_url=settings.origin, headers={"origin": settings.origin})


@pytest.fixture
def adults(household_mode, db, monkeypatch):
    at = now()
    monkeypatch.setattr(auth, "now", lambda: at)

    def login(client, handle, administrator):
        password = secrets.token_urlsafe(24)
        user = auth.create_user(db, handle, password, admin=administrator)
        secret = pyotp.random_base32()
        user.totp = seal(secret, f"totp:{user.id}")
        profile = db.scalar(select(Profile).filter_by(owner_id=user.id))
        profile.authorized = True
        db.commit()
        check = pyotp.TOTP(secret)
        test_auth.signin(client, dict(username=handle, password=password, otp=check.at(at)))
        return profile, dict(password=password, otp=check.at(at + 30))

    with browser() as owner, browser() as manager:
        profile, proof = login(owner, "owner", False)
        _, admin_proof = login(manager, "manager", True)
        yield owner, manager, profile, proof, admin_proof


def issue(admin, proof):
    response = admin.post("/api/auth/invites", json=proof)
    assert response.status_code == 200, response.text
    return response.json()


def pairing(guest, invitation):
    body = {"username": "joined", "token": invitation["token"]}
    response = guest.post("/api/auth/invites/start", json=body)
    assert response.status_code == 200
    setup = response.json()
    return {
        **body,
        "enrollment": setup["enrollment"],
        "password": secrets.token_urlsafe(24),
        "otp": pyotp.TOTP(setup["secret"]).at(auth.now()),
    }


def test_invite_requires_admin_and_fresh_mfa_then_creates_only_one_independent_adult(
    adults, db, monkeypatch
):
    owner, admin, _, proof, verification = adults
    assert owner.get("/api/auth/invites").status_code == 403
    assert owner.post("/api/auth/invites", json=proof).status_code == 403
    assert (
        admin.post("/api/auth/invites", json={"password": verification["password"]}).status_code
        == 403
    )
    invitation = issue(admin, verification)
    assert admin.post("/api/auth/invites", json=verification).status_code == 403
    pending = admin.get("/api/auth/invites").json()
    assert pending == [{"id": invitation["id"], "expires_at": invitation["expires_at"]}]
    row = db.get(HouseholdInvite, invitation["id"])
    assert row.digest == hashlib.sha256(invitation["token"].encode()).hexdigest()
    url = "/api/auth/invites/redeem"
    with browser() as guest:
        data = pairing(guest, invitation)
        assert guest.post(url, json=data | {"username": "swapped"}).status_code == 409
        assert guest.post(url, json=data | {"admin": True}).status_code == 422
        with monkeypatch.context() as patch:
            patch.setattr(auth, "matching_step", lambda *_: None)
            assert guest.post(url, json=data).status_code == 409
        assert (
            guest.post(url, json=data, headers={"origin": "https://other.test"}).status_code == 403
        )
        assert db.scalar(select(auth.User).filter_by(username="joined")) is None
        result = guest.post(url, json=data)
        assert (
            result.status_code == 200
            and result.json()["mfa_enabled"]
            and not result.json()["admin"]
        )
        state = guest.get("/api/state").json()
        assert len(state["profiles"]) == 1 and not state["profile"]["authorized"]
        assert state["profile"]["delegates"] == [] and state["mandates"]["received"] == []
        assert guest.get("/api/auth/invites").status_code == 403
    assert not admin.get("/api/auth/invites").json()
    with browser() as outsider:
        assert outsider.post(url, json=data).status_code == 404
        assert (
            outsider.post(
                "/api/login", json={k: data[k] for k in ("username", "otp", "password")}
            ).status_code
            == 401
        )
    assert all(data["token"] not in str(a.target) for a in db.scalars(select(Audit)))


@pytest.mark.parametrize("action", ["expire", "revoke", "timeout"])
def test_invite_check_repeated_at_redemption(adults, monkeypatch, action):
    _, admin, _, _, proof = adults
    invitation = issue(admin, proof)
    with browser() as guest:
        data = pairing(guest, invitation)
        if action == "revoke":
            assert (
                admin.post("/api/auth/invites/revoke", json={"id": invitation["id"]}).status_code
                == 200
            )
        else:
            # Auth time is frozen before enrollment. Expiry starts at issue or pairing.
            expired = invitation["expires_at"] if action == "expire" else invites.now() + 300
            monkeypatch.setattr(invites, "now", lambda: expired)
        response = guest.post("/api/auth/invites/redeem", json=data)
        assert response.status_code == (409 if action == "timeout" else 404)
        assert not guest.get("/api/session").json()["user"]


def test_concurrent_redeem_consumes_once(adults):
    _, admin, _, _, proof = adults
    invitation = issue(admin, proof)
    with browser() as first, browser() as second:
        data = pairing(first, invitation)

        def redeem(client):
            return client.post("/api/auth/invites/redeem", json=data).status_code

        with ThreadPoolExecutor(max_workers=2) as pool:
            assert sorted(pool.map(redeem, [first, second])) == [200, 404]


def grant(adults):
    owner, manager, profile, proof, _ = adults
    body = dict(
        profile_id=profile.id, username="manager", verification=proof, scope="guided_checks"
    )
    response = owner.post("/api/mandates", json=body)
    assert response.status_code == 200, response.text
    return response.json()


def test_grant_is_narrow_and_stop_code_ends_stale_access(adults, db):
    owner, manager, profile, proof, _ = adults
    body = dict(
        profile_id=profile.id, username="manager", verification=proof, scope="guided_checks"
    )
    assert owner.post("/api/mandates", json=body | {"username": "owner"}).status_code == 404
    assert owner.post("/api/mandates", json=body | {"scope": "manage_removals"}).status_code == 422
    assert (
        owner.post(
            "/api/mandates", json=body | {"verification": {"password": proof["password"]}}
        ).status_code
        == 403
    )
    result = grant(adults)
    state = manager.get("/api/state").json()
    assert len(state["profiles"]) == 1
    assert state["mandates"]["received"][0]["id"] == result["id"]
    assert result["code"] not in str(state)
    assert (
        db.get(HouseholdMandate, result["id"]).revocation_digest
        == hashlib.sha256(result["code"].encode()).hexdigest()
    )
    query = {"profile_id": profile.id}
    for endpoint in ("state?vault=true", "autopilot", "visits", "dependents", "drop"):
        assert manager.get("/api/" + endpoint, params=query).status_code == 404
    guided = dict(**query, broker_id="spokeo", done=True)
    assert manager.post("/api/autopilot/guided", json=guided).status_code == 404
    url = "/api/mandates/guided"
    data = guided | {"mandate_id": result["id"]}
    assert manager.post(url, json=data | {"broker_id": "ca-drop"}).status_code == 404
    assert manager.post(url, json=data).status_code == 200
    checks = manager.get(url, params=query).json()
    assert next(s for s in checks if s["id"] == "spokeo")["done_at"]
    assert (
        db.scalar(select(Audit).filter_by(profile_id=profile.id, event="guided.done")).actor_id
        == state["user"]["id"]
    )
    with browser() as guest:
        for code in (secrets.token_urlsafe(32), result["code"], result["code"]):
            assert guest.post("/api/mandates/revoke-by-code", json={"code": code}).json() == {
                "ok": True
            }
    assert manager.get(url, params=query).status_code == 404
    assert manager.post(url, json=data | {"done": False}).status_code == 404
    assert db.get(GuidedCheck, (profile.id, "spokeo"))
    assert not owner.get("/api/household").json()["mandates"]["given"]


def test_checklist_stops_expiry_and_owner_revocation(adults, db, monkeypatch):
    owner, manager, profile, _, _ = adults
    result = grant(adults)
    url = "/api/mandates/guided"
    body = dict(profile_id=profile.id, mandate_id=result["id"], broker_id="spokeo", done=True)
    system = operations.installation(db)
    for item, key, value in [
        (system, "paused", '["spokeo"]'),
        (system, "stopped", True),
        (profile, "suspended", True),
        (profile, "authorized", False),
    ]:
        old = getattr(item, key)
        setattr(item, key, value)
        db.commit()
        assert manager.post(url, json=body).status_code == 409
        setattr(item, key, old)
    db.commit()
    with monkeypatch.context() as patch:
        patch.setattr(mandates, "now", lambda: now() + mandates.TERM)
        assert manager.post(url, json=body).status_code == 404
    assert (
        owner.post(
            "/api/mandates/revoke", json={"profile_id": profile.id, "mandate_id": result["id"]}
        ).status_code
        == 200
    )
    assert manager.post(url, json=body).status_code == 404
    assert db.get(GuidedCheck, (profile.id, "spokeo")) is None


def test_withdrawn_consent_cannot_revive_checklist_access(adults):
    owner, manager, profile, _, _ = adults
    grant(adults)
    for authorized in (False, True):
        response = owner.post(
            "/api/profile", json={"profile_id": profile.id, "authorized": authorized}
        )
        assert response.status_code == 200
    assert not owner.get("/api/household").json()["mandates"]["given"]
    assert manager.get("/api/mandates/guided", params={"profile_id": profile.id}).status_code == 404


def test_reset_access_closes_pending_invite_and_checklist_access(adults, db, monkeypatch):
    from app import cli

    _, manager, _, _, proof = adults
    mandate = grant(adults)
    invitation = issue(manager, proof)
    assert manager.post("/api/stop", json={"stopped": True}).status_code == 200
    replacement = secrets.token_urlsafe(24)
    monkeypatch.setattr(cli.sys, "argv", ["app.cli", "reset-access", "manager"])
    monkeypatch.setattr(cli.sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(cli.getpass, "getpass", lambda _: replacement)
    cli.main()
    assert not db.get(HouseholdMandate, mandate["id"])
    assert not db.get(HouseholdInvite, invitation["id"])
    assert manager.get("/api/session").json()["user"] is None
