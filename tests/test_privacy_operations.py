"""End-to-end local operations, private reports and revocable stdio tools."""

import base64
import io
import json
import secrets
import socket

import pyotp
import pytest
from pypdf import PdfReader
from sqlalchemy import select

from app import assistant, auth, backup, cases, identity, reporting, targets
from app import operations as ops
from app.config import settings
from app.crypto import seal
from app.db import Audit, now
from app.models import AssistantGrant


@pytest.fixture
def signed_in(client, db):
    password = secrets.token_urlsafe(24)
    adult = auth.create_user(db, "sample", password)
    profile = db.scalar(select(identity.Profile).filter_by(owner_id=adult.id))
    db.commit()
    session = client.post("/api/login", json={"username": "sample", "password": password}).json()
    client.headers["X-CSRF-Token"] = session["csrf"]
    return adult, profile, password


def test_encrypted_research_and_separate_index_checks(client, signed_in, db, monkeypatch):
    _, p, _ = signed_in
    monkeypatch.setattr(socket, "getaddrinfo", lambda *args: pytest.fail("unexpected destination"))
    subject = dict(profile_id=p.id)
    body = dict(
        **subject,
        category="search_result",
        label="Google",
        url="https://publisher.test/page",
        request="deindex",
    )
    key = client.post("/api/targets", json=body).json()["id"]
    prefix = "/api/targets/" + key
    research = dict(
        **subject,
        controller="Synthetic Media",
        policy="https://publisher.test/privacy",
        channel="form",
        jurisdiction="TN",
    )
    assert client.post(prefix + "/research", json=research).status_code == 422
    assert client.post(prefix + "/research", json=dict(research, eligible=True)).is_success
    assert (
        client.post(
            prefix + "/research", json=dict(research, eligible=True, policy="https://localhost")
        ).status_code
        == 422
    )
    assert client.post(
        prefix + "/update", json=dict(**subject, previous="review", status="submitted")
    ).is_success
    first = targets.target_state(db, p)[0]
    for surface, outcome in [
        ("index", "not_observed"),
        ("source", "visible"),
        ("index", "inaccessible"),
    ]:
        assert client.post(
            prefix + "/check", json=dict(**subject, surface=surface, outcome=outcome)
        ).is_success
    db.expire_all()
    current = targets.target_state(db, p)[0]
    assert current["status"] == "submitted" and current["due_at"] == first["due_at"]
    assert "publisher" not in db.get(targets.Target, key).payload
    assert client.post(
        prefix + "/check", json=dict(**subject, surface="index", outcome="visible")
    ).is_success
    db.expire_all()
    assert targets.target_state(db, p)[0]["history"][-1]["status"] == "returned"
    assert not db.scalar(select(cases.Case))
    assert client.post(
        prefix + "/update", json=dict(**subject, previous="submitted", status="escalated")
    ).is_success


def test_reports_limit_fields_and_profile_scope(db, client, signed_in):
    user, p, _ = signed_in
    other = auth.create_user(db, "other", secrets.token_urlsafe(22))
    q = db.scalar(select(identity.Profile).filter_by(owner_id=other.id))
    cases.record(db, p, "spokeo", {"url": "https://spokeo.com/private"}, now())
    cases.record(db, q, "whitepages", {"url": "https://whitepages.com/sensitive"}, now())
    db.commit()
    assert client.get("/api/state").json()["household"] == []
    db.add(identity.Delegation(profile_id=q.id, user_id=user.id))
    db.commit()
    assert len(client.get("/api/state").json()["household"]) == 2
    assert len(client.get("/api/household").json()["household"]) == 2
    db.delete(db.scalar(select(identity.Delegation).filter_by(profile_id=q.id, user_id=user.id)))
    db.commit()
    assert q.id not in client.get("/api/household").text
    db.add(identity.Delegation(profile_id=q.id, user_id=user.id))
    db.commit()
    assert client.post("/api/report/summary", json={"profile_id": q.id}).status_code == 404
    for days in (30, 90):
        response = client.post("/api/report/summary", json={"profile_id": p.id, "days": days})
        assert response.is_success
        summary = response.json()["summary"]
        assert summary["days"] == days and summary["total"] == 1 and summary["verified"] == 0
        pdf = base64.b64decode(response.json()["pdf"])
        page = PdfReader(io.BytesIO(pdf), strict=True).pages[0]
        assert "Privacy progress" in page.extract_text()
        for text in ("spokeo", "whitepages", p.id, q.id, "sample"):
            assert text not in json.dumps(summary) and text.encode() not in pdf
        assert client.post("/api/report", json={"profile_id": p.id, "days": days}).is_success
    assert len(ops.reports(db, p.id)) == 2
    assert client.post("/api/report", json={"profile_id": p.id, "days": 1}).status_code == 422


def test_failed_verification_not_fresh(db, profile):
    rows = [
        dict(
            id="one",
            exposure="absent",
            verification="verified",
            severity="low",
            progress="completed",
            health="failed",
            response="none",
            last_valid_at=now(),
            history=[],
        )
    ]
    report = reporting.summary(db, profile, rows, 30)
    assert report["verified"] == 1 and not report["recent_verified"] and report["check_issues"] == 1


@pytest.fixture
def grant(db, client, monkeypatch, signed_in):
    user, profile, password = signed_in
    monkeypatch.setattr(settings, "demo", False)
    user.totp = seal(secret := pyotp.random_base32(), f"totp:{user.id}")
    profile.synthetic = False
    db.get(ops.Installation, 1).sentinel = seal({"demo": False}, "installation")
    cases.record(db, profile, "spokeo", dict(url="https://spokeo.com/private"), now())
    db.commit()
    body = {
        "profile_id": profile.id,
        "password": password,
        "otp": pyotp.TOTP(secret).now(),
        "cases": True,
    }
    assert client.post("/api/assistant/issue", json=body).status_code == 409
    monkeypatch.setattr(settings, "mcp", True)
    result = client.post("/api/assistant/issue", json=body)
    assert result.status_code == 200
    return profile, result.json()["token"]


def rpc(method, **params):
    request = {"jsonrpc": "2.0", "method": method, "params": params}
    if not method.startswith("notifications/"):
        request["id"] = 1
    return request


def conversation(token, requests):
    stream = io.BytesIO(b"".join((json.dumps(r) + "\n").encode() for r in requests))
    out = io.StringIO()
    assistant.serve(stream, out, token)
    return [json.loads(line) for line in out.getvalue().splitlines()]


def test_local_tools_minimized_and_no_dispatch(db, client, grant, monkeypatch):
    profile, token = grant
    monkeypatch.setattr(socket, "create_connection", lambda *a: pytest.fail("network"))
    startup = [
        rpc("initialize", protocolVersion="2025-06-18"),
        rpc("notifications/initialized"),
        rpc("tools/list"),
    ]
    assert "error" in conversation("x" * 43, startup)[0]
    results = conversation(
        token,
        startup
        + [rpc("tools/call", name=n, arguments={}) for n in assistant.TOOLS]
        + [
            rpc("tools/call", name="privacy_status", arguments={"profile_id": "other"}),
            rpc("tools/call", name="fetch", arguments={"url": "https://invalid.test"}),
            rpc("tools/call", name="submit"),
        ],
    )
    assert results[0]["result"]["protocolVersion"] == "2025-06-18"
    assert len(results[1]["result"]["tools"]) == 8
    assert all("result" in r for r in results[:-3])
    assert all("error" in r for r in results[-3:])
    assert "possible" in str(results)
    for text in (profile.id, "spokeo", "sample", token, "invalid.test", "https://"):
        assert text not in str(results)
    assert db.scalar(select(Audit).filter_by(event="assistant.prepare_draft"))
    assert "assistant_grants" not in {t.name for t in backup.tables()}
    assert client.post("/api/assistant/revoke", json={"profile_id": profile.id}).is_success
    assert "error" in conversation(token, startup)[0]


@pytest.mark.parametrize(
    "invalidate", ["consent", "policy", "expiry", "logout", "stop", "session_idle", "off"]
)
def test_recheck_each_message(db, client, grant, monkeypatch, invalidate):
    profile, token = grant
    state = {}
    assert assistant.handle(db, token, rpc("initialize"), state)["result"]
    assistant.handle(db, token, rpc("notifications/initialized"), state)
    db.commit()
    if invalidate == "consent":
        profile.authorized = False
    if invalidate == "policy":
        profile.policy_version += 1
    if invalidate == "expiry":
        monkeypatch.setattr(assistant, "now", lambda: now() + 901)
    if invalidate == "logout":
        assert client.post("/api/logout").is_success
    if invalidate == "stop":
        ops.installation(db).stopped = True
    if invalidate == "session_idle":
        db.scalar(select(auth.WebSession)).touched = now() - auth.IDLE
    if invalidate == "off":
        monkeypatch.setattr(settings, "mcp", False)
    db.commit()
    db.expire_all()
    assert "error" in assistant.handle(db, token, rpc("tools/call", name="privacy_status"), state)
    if invalidate == "logout":
        assert db.get(AssistantGrant, profile.id) is None
