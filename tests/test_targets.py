"""Custom targets remain private references without external transports."""

import json
import secrets
import socket

import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import select

from app import auth, targets
from app.cases import Case
from app.db import Audit, now
from app.identity import Delegation, Profile
from app.models import Task

EXAMPLE = {
    "category": "public_document",
    "label": "Example publisher",
    "url": "https://Archive.Test/sample.pdf",
    "request": "redaction",
}


@pytest.mark.parametrize(
    "url",
    [
        "file:///secret",
        "javascript:alert(1)",
        "https://127.0.0.1",
        "https://[::1]/",
        "https://169.254.169.254/",
        "https://metadata.google.internal/latest",
        "https://localhost/",
        "https://secret@archive.test/",
        "https://archive.test:123/f",
        "https://archive.test/../data",
        "https://archive.test/?token=x",
        "https://archive.test/#access",
        "https://archive.test/%00",
        "http://archive.test/",
        "https://archive.test/000-00-0000",
        "https://archive.test/a\nb",
    ],
)
def test_reject_unsafe_references(url):
    with pytest.raises(ValidationError):
        targets.Intake.model_validate({**EXAMPLE, "profile_id": "sample", "url": url})


def test_owner_routes_deadlines_history_and_erasure(client, db, monkeypatch):
    def unexpected_network(*args, **kwargs):
        pytest.fail("Target handling must never resolve a hostname")

    monkeypatch.setattr(socket, "getaddrinfo", unexpected_network)
    credentials = {"username": "household", "password": secrets.token_urlsafe(24)}
    user = auth.create_user(db, **credentials)
    db.commit()
    actor = client.post("/api/login", json=credentials)
    assert actor.status_code == 200
    state = client.get("/api/state").json()
    pid = state["profile"]["id"]
    body = {**EXAMPLE, "profile_id": pid}
    assert client.post("/api/targets", json=body).status_code == 403
    client.headers["X-CSRF-Token"] = actor.json()["csrf"]
    created = client.post("/api/targets", json=body)
    assert created.status_code == 200
    key = created.json()["id"]
    row = db.get(targets.Target, key)
    assert "archive.test" not in row.payload and "publisher" not in row.payload
    assert not any("publisher" in (a.target or "") for a in db.scalars(select(Audit)))
    assert client.post("/api/targets", json={**body, "url": body["url"].lower()}).status_code == 409
    previous = "review"
    for status in (
        "submitted",
        "acknowledged",
        "denied",
        "review",
        "submitted",
        "claimed_suppressed",
        "closed",
    ):
        values = {"profile_id": pid, "previous": previous, "status": status}
        url = "/api/targets/" + key + "/update"
        assert client.post(url, json=values).status_code == 200
        assert client.post(url, json=values).status_code == 409
        previous = status
    refreshed = client.get("/api/state").json()
    target = refreshed["targets"][0]
    assert target["status"] == "closed" and target["due_at"] is None
    assert target["url"] == "https://archive.test/sample.pdf"
    assert len(target["history"]) == 8
    assert not [t for t in refreshed["tasks"] if t["status"] == "open"]
    assert refreshed["brokers"] == state["brokers"]
    assert refreshed["cases"] == [] and db.scalar(select(Case)) is None
    assert (
        client.post(
            url, json={"profile_id": pid, "previous": "closed", "status": "verified"}
        ).status_code
        == 422
    )
    assert (
        client.post("/api/targets/" + key + "/delete", json={"profile_id": pid}).status_code == 200
    )
    db.expire_all()
    assert db.get(targets.Target, key) is None and db.scalar(select(Task)) is None
    assert user.id == actor.json()["id"]


def test_delegation_does_not_grant_target_access(client, db, adult, profile):
    credentials = {"username": "second", "password": secrets.token_urlsafe(24)}
    other = auth.create_user(db, **credentials)
    theirs = db.scalar(select(Profile).filter_by(owner_id=other.id))
    db.add(Delegation(profile_id=profile.id, user_id=other.id))
    row = targets.create(targets.Intake(**EXAMPLE, profile_id=profile.id), adult, db)
    db.commit()
    actor = client.post("/api/login", json=credentials)
    client.headers["X-CSRF-Token"] = actor.json()["csrf"]
    response = client.get("/api/state", params={"profile_id": profile.id})
    assert response.status_code == 200
    state = response.json()
    assert state["targets"] == [] and "sample.pdf" not in json.dumps(state)
    assert (
        client.post("/api/targets", json={**EXAMPLE, "profile_id": profile.id}).status_code == 404
    )
    for owner in (theirs, profile):
        assert (
            client.post(
                f"/api/targets/{row['id']}/delete", json={"profile_id": owner.id}
            ).status_code
            == 404
        )


def test_purge_and_pause(db, adult, profile):
    target = targets.Intake(**EXAMPLE, profile_id=profile.id)
    targets.create(target, adult, db)
    item = targets.target_state(db, profile)[0]
    assert item["due_at"] == item["created_at"] + 7 * 86400
    profile.suspended = True
    db.flush()
    with pytest.raises(HTTPException):
        targets.create(target, adult, db)
    targets.purge(db, profile, now() + 1)
    db.flush()
    assert targets.target_state(db, profile) == [] and db.scalar(select(Task)) is None


def test_search_references_separate_providers_and_clear_completed_reminders(db, adult, profile):
    values = {
        **EXAMPLE,
        "category": "search_result",
        "profile_id": profile.id,
        "request": "deindex",
    }
    for engine in ["First Example", "Second Example"]:
        targets.create(targets.Intake(**{**values, "label": engine}), adult, db)
    with pytest.raises(HTTPException):
        targets.create(targets.Intake(**{**values, "label": "first example"}), adult, db)
    rows = targets.target_state(db, profile)
    assert len(rows) == 2
    task = db.get(Task, rows[0]["task_id"])
    task.completed_at = now()
    task.active_key = None
    refreshed = targets.target_state(db, profile)
    assert refreshed[0]["due_at"] is None
    assert refreshed[0]["status"] == "review"
    assert refreshed[1]["due_at"] is not None
