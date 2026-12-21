"""A security-sensitive write must commit before a success response reaches the browser."""

import secrets
from contextlib import contextmanager

from sqlalchemy import event, select

from app import auth
from app import db as database
from app.models import Installation


@contextmanager
def failing_commit():
    """Fail after SQL writes but before durability. Only the test's session factory is affected."""
    attempts = []

    def fail(session):
        session.flush()
        attempts.append(True)
        raise RuntimeError("synthetic commit failure")

    factory = database.Sessions
    event.listen(factory, "before_commit", fail)
    try:
        yield
    finally:
        event.remove(factory, "before_commit", fail)
    assert attempts


def test_stop_requires_durable_commit(client, db):
    user = "synthetic-operator"
    password = secrets.token_urlsafe(32)
    auth.create_user(db, user, password)
    db.commit()
    response = client.post("/api/login", json={"username": user, "password": password})
    assert response.status_code == 200
    client.headers["X-CSRF-Token"] = response.json()["csrf"]

    with failing_commit():
        failed = client.post("/api/stop", json={"stopped": True})
    assert failed.status_code == 500
    assert "synthetic commit failure" not in failed.text
    with database.Sessions() as check:
        assert check.get(Installation, 1).stopped is False
    accepted = client.post("/api/stop", json={"stopped": True})
    assert accepted.status_code == 200
    with database.Sessions() as check:
        assert check.get(Installation, 1).stopped is True


def test_failed_login_commit_never_issues_a_browser_session(client, db):
    credentials = {"username": "synthetic-member", "password": secrets.token_urlsafe(32)}
    auth.create_user(db, **credentials)
    db.commit()
    with failing_commit():
        failed = client.post("/api/login", json=credentials)
    assert failed.status_code == 500
    assert "set-cookie" not in failed.headers
    assert "csrf" not in failed.text
    assert client.get("/api/session").json()["user"] is None
    with database.Sessions() as check:
        assert check.scalar(select(auth.WebSession.id)) is None
