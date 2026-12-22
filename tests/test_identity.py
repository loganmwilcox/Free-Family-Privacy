import secrets

import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import select

from app.auth import User, create_user
from app.config import settings
from app.db import Audit
from app.identity import (
    Delegate,
    Delegation,
    Erase,
    Identifier,
    Profile,
    access,
    delegate,
    erase_profile,
    identifiers,
    profile_state,
    save_profile,
    visible_profiles,
)
from app.models import Report


def other_account(db):
    return create_user(db, "other-adult", secrets.token_urlsafe(32), admin=True)


def test_no_implied_consent_for_household(db, monkeypatch):
    monkeypatch.setattr(settings, "demo", False)
    user = other_account(db)
    p = db.scalar(select(Profile).where(Profile.owner_id == user.id))
    assert not p.authorized and not p.synthetic
    assert identifiers(p) == []
    monkeypatch.setattr(settings, "demo", True)
    assert visible_profiles(db, user) == []
    with pytest.raises(HTTPException):
        access(db, user, p.id)


def test_vault_binding_and_policy_changes(db, adult, profile):
    original = profile.policy_version
    fields = [
        {"kind": "name", "value": "Example Adult", "discover": True},
        {
            "kind": "email",
            "value": "sample@example.invalid",
            "discover": True,
            "brokers": ["demo-atlas"],
        },
        {
            "kind": "address",
            "value": "100 Fiction Lane",
            "from_year": 2003,
            "to_year": 2009,
            "discover": True,
        },
        {"kind": "alias", "value": "Not for sharing"},
    ]
    save_profile(
        db,
        adult,
        profile,
        {
            "identifiers": fields,
            "name": "Private label",
            "frequency": "weekly",
            "retention_days": 31,
        },
    )
    assert profile.policy_version == original + 1
    assert not any(f["value"] in profile.vault for f in fields)
    assert "Private label" not in profile.vault
    state = profile_state(db, adult, profile)
    assert state["completeness"] == 100 and not state["suggestions"]
    assert state["retention_days"] == 31 and state["frequency"] == "weekly"
    values = state["identifiers"]
    assert values[2]["to_year"] == 2009
    assert values[1]["brokers"] == ["demo-atlas"]
    assert not values[3]["discover"] and not values[3]["brokers"]
    assert len({x["id"] for x in values}) == len(fields)
    save_profile(db, adult, profile, {"identifiers": values})
    assert profile.policy_version == original + 1
    values[1]["brokers"] = []
    save_profile(db, adult, profile, {"identifiers": values})
    assert profile.policy_version == original + 2
    save_profile(db, adult, profile, {"suspended": True, "authorized": False})
    assert profile.policy_version == original + 3 and profile.suspended and not profile.authorized
    save_profile(db, adult, profile, {"identifiers": []})
    assert profile_state(db, adult, profile)["completeness"] == 0


def test_admin_has_no_implicit_access_even_with_shared_address(db, adult, profile):
    other = other_account(db)
    other_profile = db.scalar(select(Profile).where(Profile.owner_id == other.id))
    shared = {"identifiers": [{"kind": "address", "value": "100 Fiction Lane"}]}
    save_profile(db, adult, profile, shared)
    save_profile(db, other, other_profile, shared)
    assert visible_profiles(db, other)[0]["id"] == other_profile.id
    assert len(visible_profiles(db, other)) == 1
    with pytest.raises(HTTPException):
        profile_state(db, other, profile)
    with pytest.raises(HTTPException):
        access(db, other, profile.id)
    with pytest.raises(HTTPException):
        save_profile(db, other, profile, {"authorized": False})
    with pytest.raises(HTTPException):
        save_profile(db, other, other_profile, {"identifiers": identifiers(profile)})
    with pytest.raises(ValueError):
        other_profile.vault = profile.vault
        identifiers(other_profile)


def test_delegation_revoked_without_new_session(db, adult, profile):
    reader = other_account(db)
    save_profile(
        db, adult, profile, {"identifiers": [{"kind": "email", "value": "sample@example.invalid"}]}
    )
    grant = Delegate(profile_id=profile.id, username=reader.username, grant=True)
    with pytest.raises(HTTPException):
        delegate(grant, reader, db)
    delegate(grant, adult, db)
    delegate(grant, adult, db)
    assert len(visible_profiles(db, reader)) == 2
    assert profile_state(db, adult, profile)["delegates"] == [reader.username]
    view = profile_state(db, reader, profile)
    assert not view["owner"] and not view["identifiers"] and not view["delegates"]
    assert "sample@example.invalid" not in str(view)
    with pytest.raises(HTTPException):
        access(db, reader, profile.id, owner_only=True)
    with pytest.raises(HTTPException):
        save_profile(db, reader, profile, {"authorized": False})
    grant.grant = False
    delegate(grant, adult, db)
    assert len(visible_profiles(db, reader)) == 1
    with pytest.raises(HTTPException):
        access(db, reader, profile.id)


def test_deletion_cascades_profile_data_only(db, adult):
    password = secrets.token_urlsafe(24)
    user = create_user(db, "removed", password)
    p = db.scalar(select(Profile).where(Profile.owner_id == user.id))
    delegate(Delegate(profile_id=p.id, username=adult.username, grant=True), user, db)
    db.add(Report(profile_id=p.id, encrypted=p.vault))
    db.commit()
    with pytest.raises(HTTPException):
        erase_profile(Erase(profile_id=p.id, password=secrets.token_urlsafe(24)), user, db)
    assert db.get(Profile, p.id) is not None
    result = erase_profile(Erase(profile_id=p.id, password=password), user, db)
    db.commit()
    assert db.get(Profile, p.id) is None
    replacement = db.get(Profile, result["profile_id"])
    assert not replacement.authorized and not identifiers(replacement)
    assert db.get(User, user.id)
    assert not db.scalar(select(Report))
    assert not db.scalar(select(Delegation))
    assert db.scalar(select(Audit).where(Audit.event == "profile.erased"))
    assert len(visible_profiles(db, adult)) == 1


@pytest.mark.parametrize(
    "field",
    [
        {"kind": "phone", "value": "abc"},
        {"kind": "email", "value": "invalid"},
        {"kind": "email", "value": "nobody@example.invalid\nBCC: bad"},
        {"kind": "exposed_identifier", "value": "000-00-0000"},
        {"kind": "exposed_identifier", "value": "0000 0000 0000 0000"},
        {"kind": "ssn", "value": "unwanted"},
        {"kind": "alias", "value": "untrusted", "brokers": ["*"]},
        {"kind": "alias", "value": "untrusted", "discover": "true"},
        {"kind": "alias", "value": "untrusted", "from_year": 2007, "to_year": 2006},
        {"kind": "birth_date", "value": "2000-13-06"},
        {"kind": "profile_url", "value": "https://127.0.0.1/path"},
        {"kind": "profile_url", "value": "https://user:secret@sample.invalid/"},
        {"kind": "profile_url", "value": "file:///private"},
    ],
)
def test_reject_invalid_identity_fields(field):
    with pytest.raises(ValidationError):
        Identifier.model_validate(field)


def test_shared_address_and_phone_are_incomplete_for_discovery(db, adult, profile):
    fields = [
        dict(kind=k, value=v, discover=True)
        for k, v in [
            ("name", "Test Member"),
            ("phone", "2025550102"),
            ("address", "1 Example Street"),
        ]
    ]
    save_profile(db, adult, profile, {"identifiers": fields})
    assert profile_state(db, adult, profile)["completeness"] < 100
    fields.append(dict(kind="birth_year", value="1982", discover=True))
    save_profile(db, adult, profile, {"identifiers": fields})
    assert profile_state(db, adult, profile)["completeness"] == 100
