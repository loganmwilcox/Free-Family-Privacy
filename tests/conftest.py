"""Every test starts with independent, synthetic-only state and keys."""

import os
import secrets
from pathlib import Path

import pytest

os.environ.update(
    FP_DEMO="true",
    FP_RECURRING="true",
    FP_ORIGIN="http://testserver",
    FP_SECURE_COOKIE="false",
    FP_DATABASE_URL="sqlite://",
    FP_CATALOG_FILE="/nonexistent",
)
for var in (
    "AGENTS",
    "AGENT_FORMS",
    "DB_PASSWORD_FILE",
    "MAIL_FILE",
    "KEY_FILE",
    "BACKUP_KEY_FILE",
    "EXTERNAL_REQUESTS",
    "EMAIL",
    "UPDATES",
    "AI",
    "CONFIRMATIONS",
):
    os.environ.pop("FP_" + var, None)
from app import db as database  # noqa: E402
from app.config import settings  # noqa: E402


@pytest.fixture(autouse=True)
def isolate(monkeypatch):
    monkeypatch.setattr(settings, "key", secrets.token_bytes(32))


@pytest.fixture()
def db(tmp_path, monkeypatch):
    import importlib

    for module in (
        "auth",
        "autopilot",
        "targets",
        "identity",
        "models",
        "cases",
        "dependents",
        "migration",
        "rights",
        "mail",
        "scheduler",
    ):
        if Path(f"app/{module}.py").exists():
            importlib.import_module("app." + module)
    from sqlalchemy.orm import sessionmaker

    engine = database.make_engine("sqlite:///" + str(tmp_path / "test.sqlite3"))
    sessions = sessionmaker(engine, expire_on_commit=False)
    monkeypatch.setattr(database, "engine", engine)
    monkeypatch.setattr(database, "Sessions", sessions)
    database.Base.metadata.create_all(engine)
    with sessions() as session:
        from app.operations import installation

        installation(session, create=True)
        session.commit()
        yield session
    engine.dispose()


@pytest.fixture()
def adult(db):
    from sqlalchemy import select

    from app.auth import create_user
    from app.identity import Profile

    user = create_user(db, "synthetic", secrets.token_urlsafe(24))
    db.flush()
    p = db.scalar(select(Profile).where(Profile.owner_id == user.id))
    p.authorized = True
    db.commit()
    return user


@pytest.fixture()
def profile(db, adult):
    from sqlalchemy import select

    from app.identity import Profile

    return db.scalar(select(Profile).where(Profile.owner_id == adult.id))


@pytest.fixture()
def client(db):
    from fastapi.testclient import TestClient

    from app.main import app

    db.commit()
    with TestClient(app, headers={"origin": settings.origin}) as client:
        yield client
