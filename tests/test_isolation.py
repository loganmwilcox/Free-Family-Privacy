"""Every route that names a profile, tried by another adult. New routes must be added here."""

import secrets
from datetime import UTC, datetime

import pyotp
import pytest
from sqlalchemy import select

from app import auth, autopilot, cases, identity, targets
from app import operations as ops
from app.config import settings
from app.crypto import seal
from app.db import now, uid
from app.models import Capture, Job, Task

READING = {"method": "fresh_search", "outcome": "explicit_empty", "complete": True}
PLAN = {"fields": ["x"], "groups": ["filed"]}
IMAGE = {"width": 1, "height": 1, "gray8": "AA=="}
MAPPING = {"import_id": "x", "mapping": {"broker": "Broker"}}

# Path templates use the victim's own rows. Bodies are valid, so 422 cannot hide a gap.
BROWSER_PLAN = {
    "method": "local",
    "mode": "review",
    "audience": "test",
    "capabilities": ["navigate", "report"],
    "attempts": 1,
    "minutes": 5,
    "targets": [{"broker_id": "spokeo", "purpose": "research"}],
}
OFFER = dict(fields=["x"], groups=["filed"], manager="another", agent_name="Test Agent")
PROOF = dict(token="a" * 64, verification={"password": "fake"})
ROUTES = {
    "POST /api/mandates/mail/preview": OFFER,
    "POST /api/mandates/mail": OFFER | PROOF | {"authorize_agent": True},
    "POST /api/mandates/mail/review": {"mandate_id": "x"},
    "POST /api/mandates/mail/accept": PROOF | {"mandate_id": "x", "confirm_identity": True},
    "GET /api/mandates/guided": {},
    "POST /api/mandates/guided": {"mandate_id": "x", "broker_id": "spokeo", "done": True},
    "POST /api/mandates": {
        "username": "attacker",
        "scope": "guided_checks",
        "verification": {"password": "fake"},
    },
    "POST /api/mandates/revoke": {"mandate_id": "x"},
    "GET /api/drop": {},
    "POST /api/drop": {"filed_on": "2026-10-01", "confirmed_ca_filing": True},
    "POST /api/drop/remove": {"revision": "x"},
    "POST /api/drop/complaint": {"broker_id": "spokeo", "revision": "x", "still_visible": True},
    "GET /api/qualification": {},
    "POST /api/qualification": {"action": "inspect"},
    "POST /api/qualification/commission": {
        "session": "x",
        "verification": {"password": "fake"},
        "listings": [{"site": "spokeo", "digest": "x", "details": {}, "mine": True}],
    },
    "GET /api/visits": {},
    "POST /api/visits/client": {"site": "intelius", "ticket": "invalid", "action": "start"},
    "POST /api/visits/approve": {
        "site": "intelius",
        "verification": {"password": "fake"},
        "digest": "bad",
        "details": {},
        "agree": True,
    },
    "POST /api/visits/input": {"site": "intelius", "attempt": "x"},
    "POST /api/visits/receipt": {"site": "intelius", "attempt": "x", "received": True},
    "POST /api/visits/stop": {"site": "intelius"},
    "POST /api/autopilot/setup": {"action": "finish"},
    "GET /api/dependents": {},
    "POST /api/dependents": {
        "label": "Clover",
        "birth_year": datetime.now(UTC).year - 8,
        "relationship": "parent",
        "authority_confirmed": True,
        "verification": {"password": "fake"},
    },
    "POST /api/dependents/observe": {
        "dependent_id": "x",
        "broker_id": "spokeo",
        "outcome": "possible",
    },
    "POST /api/dependents/review": {
        "dependent_id": "x",
        "broker_id": "spokeo",
        "observation_id": "y",
        "decision": "hold",
    },
    "POST /api/dependents/draft": {
        "dependent_id": "x",
        "broker_id": "spokeo",
        "observation_id": "x",
        "action": "draft",
        "confirmed_listing": True,
    },
    "POST /api/dependents/revoke": {"dependent_id": "x"},
    "GET /api/browser": {},
    "GET /api/browser/options": {},
    "POST /api/browser/preview": BROWSER_PLAN,
    "POST /api/browser/start": BROWSER_PLAN | {"token": "a" * 64, "acknowledged": True},
    "POST /api/browser/step": {"action": "claim"},
    "POST /api/browser/decision": {"task_id": "x", "decision": "cancel"},
    "POST /api/browser/revoke": {},
    "POST /api/browser/reconnect": {"grant_id": "x"},
    "POST /api/discovery/import": {
        "broker_id": "spokeo",
        "policy_version": 1,
        "authorized": True,
        "format": "csv",
        "evidence": "name,url,email\n",
    },
    "GET /api/ai": {},
    "GET /api/autopilot": {},
    "GET /api/notifications": {},
    "GET /api/state": {},
    "GET /api/planner": {},
    "POST /api/ai": {"provider": "ollama", "model": "m"},
    "POST /api/ai/disable": {},
    "POST /api/assistant/issue": {"password": "PASSWORD", "otp": "OTP"},
    "POST /api/assistant/revoke": {},
    "POST /api/autopilot/mailbox": {"address": "a@gmail.com", "password": "abcdefgh"},
    "POST /api/autopilot/mailbox/remove": {},
    "POST /api/autopilot/preview": PLAN,
    "POST /api/autopilot/enable": PLAN | {"token": "a" * 64},
    "POST /api/autopilot/switch": {"enabled": True},
    "POST /api/autopilot/requests/{rid}": {"action": "resolve"},
    "POST /api/autopilot/requests/{rid}/escalate": {},
    "POST /api/autopilot/guided": {"broker_id": "spokeo", "done": True},
    "POST /api/discovery/plan": {"broker_id": "spokeo", "options": {}},
    "POST /api/discovery/watch": {"broker_id": "spokeo", "frequency": "off"},
    "POST /api/discovery/check": {
        "broker_id": "spokeo",
        "policy_version": 1,
        "reading": READING,
    },
    "POST /api/discovery/confirm": {
        "broker_id": "spokeo",
        "policy_version": 1,
        "url": "https://www.spokeo.com/a",
        "shown": ["x"],
        "checked": True,
    },
    "POST /api/discovery/{cid}/capture": {"phase": "after", "image": IMAGE, "redacted": True},
    "POST /api/discovery/{cid}/view": {"phase": "before"},
    "POST /api/discovery/{cid}/erase": {"phase": "before"},
    "POST /api/profile": {"name": "Changed"},
    "POST /api/delegate": {"username": "attacker", "grant": True},
    "POST /api/profile/delete": {"password": "PASSWORD", "otp": "OTP"},
    "POST /api/notifications": {"provider": "ntfy", "topic": "synthetic-topic"},
    "POST /api/notifications/remove": {},
    "POST /api/rights/preview": {"broker_id": "spokeo", "action": "access"},
    "POST /api/rights/track": {"broker_id": "spokeo", "action": "access"},
    "POST /api/rights/update": {"id": "x", "action": "close"},
    "POST /api/import/stage": {"file": b"Broker\nSpokeo\n"},
    "POST /api/import/preview": MAPPING,
    "POST /api/import/commit": MAPPING,
    "POST /api/import/rollback": {"import_id": "x"},
    "POST /api/import/evidence": {"import_id": "x", "row": 1},
    "POST /api/import/provenance": {"import_id": "x"},
    "POST /api/targets": {
        "category": "directory",
        "label": "Sample",
        "url": "https://example.com/a",
        "request": "deletion",
    },
    "POST /api/targets/{target_id}/update": {"previous": "review", "status": "closed"},
    "POST /api/targets/{target_id}/research": {},
    "POST /api/targets/{target_id}/check": {"surface": "source", "outcome": "visible"},
    "POST /api/targets/{target_id}/delete": {},
    "POST /api/scan": {"broker_id": "spokeo"},
    "POST /api/observations": {
        "broker_id": "spokeo",
        "observation": {"url": "https://spokeo.com/a"},
    },
    "POST /api/cases/{case_id}/{action}": {},
    "POST /api/jobs/{jid}/retry": {},
    "POST /api/tasks": {"broker_id": "spokeo", "kind": "research"},
    "POST /api/tasks/{tid}/complete": {},
    "POST /api/report/summary": {},
    "POST /api/report": {},
    "POST /api/mail/preview": {"case_id": "x"},
    "POST /api/mail/ingest": {"case_id": "x", "file": b"From: a@b.test\n\nx"},
}
# No profile in the request: public, own session, shared catalog, or a household-wide stop.
UNSCOPED = {
    "GET /invite",
    "POST /api/mandates/revoke-by-code",
    "GET /api/auth/invites",
    "POST /api/auth/invites",
    "POST /api/auth/invites/start",
    "POST /api/auth/invites/redeem",
    "POST /api/auth/invites/revoke",
    "GET /",
    "GET /healthz",
    "GET /api/session",
    "GET /api/household",
    "GET /api/brokers/{bid}",
    "POST /api/demo",
    "POST /api/login",
    "POST /api/logout",
    "POST /api/mfa/start",
    "POST /api/mfa/enable",
    "POST /api/mfa/disable",
    "POST /api/password",
    "POST /api/sessions/revoke",
    "POST /api/stop",
    "POST /api/brokers/{bid}/pause",
}


def _tables(db):
    db.expire_all()
    return {
        t.name: sorted(map(repr, db.execute(t.select()).all()))
        for t in identity.Base.metadata.sorted_tables
        if t.name not in {"audit", "web_sessions", "users"}
    }


@pytest.fixture()
def household(client, db, adult, profile, monkeypatch):
    """The victim owns one row of each kind. The attacker is the administrator."""
    password = secrets.token_urlsafe(24)
    attacker = auth.create_user(db, "attacker", password, admin=True)
    db.commit()
    login = client.post("/api/login", json={"username": "attacker", "password": password})
    client.headers["X-CSRF-Token"] = login.json()["csrf"]
    for name, value in (("demo", False), ("email", True), ("mcp", True)):
        monkeypatch.setattr(settings, name, value)
    db.get(ops.Installation, 1).sentinel = seal({"demo": False}, "installation")
    secret = pyotp.random_base32()
    attacker.totp = seal(secret, f"totp:{attacker.id}")
    own = db.scalar(select(identity.Profile).filter_by(owner_id=attacker.id))
    for person in (own, profile):
        person.synthetic, person.authorized = False, True
    c = cases.record(db, profile, "spokeo", {"url": "https://spokeo.com/private"}, now())
    image = Capture(case_id=c.id, phase="before", at=now(), encrypted="sealed")
    row = autopilot.Outreach(
        id=uid(), profile_id=profile.id, route_id="r", created_at=1, due_at=1, state="needs_you"
    )
    details = {"brokers": ["spokeo"], "names": ["Private Broker"], "reply": None}
    row.encrypted = seal(details, row.context)
    task = Task(profile_id=profile.id, kind="research", reason="research", active_key="k")
    job = Job(key="k", profile_id=profile.id, kind="report", interval=1, due_at=1, status="dead")
    db.add_all([image, row, task, job])
    target = targets.create(
        targets.Intake(profile_id=profile.id, **ROUTES["POST /api/targets"]), adult, db
    )
    db.commit()
    ids = dict(rid=row.id, cid=c.id, case_id=c.id, action="marked_submitted", tid=task.id)
    ids |= dict(jid=job.id, target_id=target["id"])
    return profile, own, ids, {"PASSWORD": password, "OTP": lambda: pyotp.TOTP(secret).now()}


def _call(client, route, pid, ids, secret):
    method, path = route.split()
    path = path.format(**ids)
    if method == "GET":
        return client.get(path, params={"profile_id": pid})
    body = {}
    for key, value in ROUTES[route].items():
        known = secret.get(value) if isinstance(value, str) else None
        body[key] = known() if callable(known) else known or value
    if file := body.pop("file", None):
        files = {"file": ("sample.csv", file)}
        return client.post(path, data={**body, "profile_id": pid}, files=files)
    return client.post(path, json={**body, "profile_id": pid})


def test_every_route_is_classified():
    from app.main import app

    found = {f"{m.upper()} {p}" for p, ops_ in app.openapi()["paths"].items() for m in ops_}
    assert found == set(ROUTES) | UNSCOPED


@pytest.mark.parametrize("delegated", [False, True])
def test_no_route_serves_or_changes_another_adults_profile(client, db, household, delegated):
    victim, _, ids, secret = household
    if delegated:
        attacker = db.scalar(select(auth.User).filter_by(username="attacker"))
        db.add(identity.Delegation(profile_id=victim.id, user_id=attacker.id))
        db.commit()
    before = _tables(db)
    for route in ROUTES:
        result = _call(client, route, victim.id, ids, secret)
        if delegated and route == "GET /api/state":
            assert result.status_code == 200
            assert "spokeo.com/private" not in result.text and "Private Broker" not in result.text
            continue
        assert result.status_code == 404, (route, result.status_code, result.text)
    assert _tables(db) == before


def test_own_profile_cannot_reach_another_adults_rows(client, db, household):
    victim, own, ids, secret = household
    before = _tables(db)
    checked = 0
    for route in ROUTES:
        if "{" not in route:
            continue
        result = _call(client, route, own.id, ids, secret)
        assert result.status_code == 404 or (
            # Retry gives one answer for unknown and foreign jobs.
            route == "POST /api/jobs/{jid}/retry" and result.status_code == 409
        ), (route, result.status_code, result.text)
        checked += 1
    assert checked == 12 and _tables(db) == before
