"""Encrypted snapshots are portable only to a new, stopped installation."""

import base64
import json
import os
import secrets
import stat

import pytest
from alembic import command
from alembic.config import Config
from cryptography.fernet import InvalidToken
from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import sessionmaker

from app import auth, autopilot, backup, cases, demo, identity, operations, scheduler
from app import db as database
from app.config import settings
from app.db import Audit, now, uid
from app.identity import Delegation, Profile
from app.models import Domain, Job


@pytest.fixture()
def keys(tmp_path, monkeypatch):
    path = tmp_path / "backup.key"
    path.write_bytes(base64.b64encode(secrets.token_bytes(32)))
    monkeypatch.setattr(settings, "backup_key_file", str(path))
    return path


@pytest.fixture()
def fresh(tmp_path, monkeypatch):
    # Exercise the migration, including all non-null, FK and unique constraints.
    target = database.make_engine("sqlite:///" + str(tmp_path / "restored.sqlite3"))
    with monkeypatch.context() as patch:
        patch.setattr(database, "engine", target)
        command.upgrade(Config("alembic.ini"), "head")
    try:
        yield sessionmaker(target, expire_on_commit=False)
    finally:
        target.dispose()


def test_restore_invalidates_access_and_processing(db, tmp_path, fresh, keys):
    demo.household(db)
    demo_user = db.scalar(select(auth.User).filter_by(username="demo"))
    owner = db.scalar(select(Profile).filter_by(owner_id=demo_user.id))
    profile_id = owner.id
    version = owner.policy_version
    fields = identity.identifiers(owner)
    active = db.scalar(select(Job).where(Job.profile_id == profile_id))
    active.status = "running"
    active.lease = uid()
    active.lease_until = now() + 100
    domain = db.scalar(select(Domain))
    domain.lease = active.lease
    domain.available = active.lease_until
    db.add(
        auth.WebSession(
            id=uid(), user_id=demo_user.id, csrf=uid(), touched=now(), expires=now() + 600
        )
    )
    assert db.scalar(select(Delegation))
    assert db.scalar(select(auth.WebSession))
    original_cases = cases.case_states(db, owner)
    assert original_cases and any(case["recurring"] for case in original_cases)
    operations.installation(db).last_seen = now()
    db.commit()
    archive = tmp_path / "snapshot.fpb"
    with database.Sessions.begin() as source:
        backup.snapshot(source, archive)
    assert stat.S_IMODE(archive.stat().st_mode) == 0o600
    raw = archive.read_bytes()
    for value in (owner.vault, profile_id, demo_user.password_hash, fields[0]["value"]):
        assert value.encode() not in raw
    with fresh.begin() as restored:
        backup.restore(restored, archive)
    with fresh.begin() as restored:
        system = operations.installation(restored)
        assert system.stopped and system.last_seen is None
        assert not restored.scalar(select(auth.WebSession))
        assert not restored.scalar(select(Delegation))
        assert restored.scalar(select(Audit).filter_by(event="backup.restored"))
        assert len(restored.scalars(select(Profile)).all()) == 2
        assert all(p.suspended and not p.authorized for p in restored.scalars(select(Profile)))
        subject = restored.get(Profile, profile_id)
        assert subject.policy_version == version + 1
        assert identity.identifiers(subject) == fields
        assert restored.get(Job, active.id).status == "dead"
        assert restored.get(Job, active.id).lease is None
        assert restored.get(Domain, domain.id).lease is None
        assert not scheduler.claim(restored, now() + 365 * 86400)
        restored_cases = cases.case_states(restored, subject)
        assert len(restored_cases) == len(original_cases)
        assert not any(case["recurring"] or case["preview"] for case in restored_cases)
        with pytest.raises(HTTPException):
            operations.guard(restored, subject)
        with pytest.raises(HTTPException):
            cases.scan(restored, subject, "demo-atlas", now())
        system.stopped = False
        with pytest.raises(HTTPException):
            operations.guard(restored, subject)


@pytest.fixture()
def archive(db, adult, tmp_path, keys):
    path = tmp_path / "test.fpb"
    with database.Sessions.begin() as source:
        backup.snapshot(source, path)
    return path


def test_existing_database_and_archive_are_never_replaced(db, adult, archive):
    original = archive.read_bytes()
    with pytest.raises(FileExistsError), database.Sessions.begin() as source:
        backup.snapshot(source, archive)
    assert archive.read_bytes() == original
    with pytest.raises(ValueError, match="fresh migrated"), database.Sessions.begin() as target:
        backup.restore(target, archive)
    assert db.get(auth.User, adult.id)
    assert not operations.installation(db).stopped


@pytest.mark.parametrize(
    "problem",
    [
        "wrong_backup_key",
        "wrong_vault_key",
        "same_keys",
        "wrong_mode",
        "damaged",
        "truncated",
        "too_large",
    ],
)
def test_corrupt_or_misconfigured_restore_rolls_back(fresh, archive, problem, keys, monkeypatch):
    expected = ValueError
    if problem == "wrong_backup_key":
        keys.write_bytes(base64.b64encode(secrets.token_bytes(32)))
        expected = InvalidToken
    if problem == "wrong_vault_key":
        monkeypatch.setattr(settings, "key", secrets.token_bytes(32))
    if problem == "same_keys":
        keys.write_bytes(base64.b64encode(settings.key))
    if problem == "wrong_mode":
        monkeypatch.setattr(settings, "demo", False)
    if problem == "damaged":
        data = bytearray(archive.read_bytes())
        pos = len(data) // 2
        data[pos] = ord("A") if data[pos] != ord("A") else ord("B")
        archive.write_bytes(data)
        expected = InvalidToken
    if problem == "truncated":
        archive.write_bytes(archive.read_bytes()[:120])
        expected = InvalidToken
    if problem == "too_large":
        monkeypatch.setattr(backup, "MAX_BYTES", 1)
    with pytest.raises(expected), fresh.begin() as target:
        backup.restore(target, archive)
    with fresh() as target:
        for table in database.Base.metadata.sorted_tables:
            assert target.scalar(select(func.count()).select_from(table)) == 0


def test_scheduled_retention_bounds(db, keys, tmp_path):
    target = tmp_path / "scheduled"
    target.mkdir()
    old = target / "household-1000000000.fpb"
    manual = target / "household-before-upgrade.fpb"
    external = tmp_path / "preserve.fpb"
    for file in (old, manual, external):
        file.write_bytes(secrets.token_bytes(40))
        os.utime(file, (1, 1))
    link = target / "household-1000000001.fpb"
    link.symlink_to(external)
    backup.scheduled(target)
    assert not old.exists() and manual.exists() and link.is_symlink() and external.exists()
    assert (
        len([f for f in target.glob("household-*.fpb") if f != manual and not f.is_symlink()]) == 1
    )


def test_schedule_never_overwrites_or_expires_on_failure(db, keys, tmp_path, monkeypatch):
    target = tmp_path / "scheduled"
    monkeypatch.setattr(backup, "now", lambda: 1800000000)
    backup.scheduled(target)
    first = next(target.glob("*.fpb"))
    saved = first.read_bytes()
    backup.scheduled(target)
    assert first.read_bytes() == saved and len(list(target.glob("*.fpb"))) == 2
    monkeypatch.setattr(backup, "now", lambda: 1900000000)
    with pytest.raises(ValueError):
        backup.scheduled(target, days=0)
    keys.write_bytes(base64.b64encode(settings.key))
    with pytest.raises(ValueError):
        backup.scheduled(target)
    assert first.read_bytes() == saved and len(list(target.iterdir())) == 2


@pytest.mark.parametrize("damage", [None, "extra", "partial"])
def test_archive_from_before_additive_columns_restores(db, archive, fresh, damage):
    """Rewrites a current archive into the 0.3.0 layout: fewer tables and columns."""
    from app.crypto import seal

    payload = json.loads(backup._box().decrypt(archive.read_bytes()))
    tables = payload["tables"]
    for name in ("case_captures", "catalog_baselines", "drop_filings"):
        del tables[name]
    pid = tables["profiles"][0]["id"]
    box = dict(profile_id=pid, revision="r", status="ok", error=None, cursor=5, validity=7)
    box |= dict(retry_at=0, checked_at=None, encrypted=seal({"address": "a@b.test"}, "x"))
    if damage == "extra":
        box["surprise"] = 1
    if damage == "partial":
        box["spam_cursor"] = 0
    tables["mailboxes"] = [box]
    archive.write_bytes(backup._box().encrypt(json.dumps(payload).encode()))
    if damage:
        with pytest.raises(ValueError, match="Unexpected fields"), fresh.begin() as restored:
            backup.restore(restored, archive)
        return
    with fresh.begin() as restored:
        backup.restore(restored, archive)
    with fresh() as restored:
        row = restored.get(autopilot.Mailbox, pid)
        assert (row.spam_validity, row.spam_cursor, row.cursor) == (None, 0, 5)
        assert row.status == "failed" and row.error == "restored"


def test_household_upgrade_rollback_and_recovery(
    db, adult, profile, fresh, keys, tmp_path, monkeypatch
):
    from sqlalchemy import inspect

    from app import drop
    from app.crypto import seal
    from app.models import DropFiling, HouseholdInvite, HouseholdMandate

    peer = auth.create_user(db, "peer", secrets.token_urlsafe(24))
    manager = db.scalar(select(Profile).filter_by(owner_id=peer.id))
    db.add(HouseholdInvite(issuer_id=adult.id, digest="invite", expires_at=now() + 60))
    db.add(
        HouseholdMandate(
            profile_id=profile.id,
            manager_profile_id=manager.id,
            scope="guided_checks",
            revocation_digest="code",
            granted_at=now(),
        )
    )
    db.add(
        DropFiling(
            profile_id=profile.id,
            revision="r1",
            encrypted=seal(
                {"filed_on": "2026-08-01", "reference": "private"}, f"drop:{profile.id}:r1"
            ),
        )
    )
    db.commit()
    archive = tmp_path / "household.fpb"
    with database.Sessions.begin() as source:
        backup.snapshot(source, archive)
    payload = json.loads(backup._box().decrypt(archive.read_bytes()))
    assert {"household_mandates", "household_invites", "mail_mandates"}.isdisjoint(
        payload["tables"]
    )
    assert "private" not in str(payload["tables"]["drop_filings"])
    engine = fresh.kw["bind"]
    monkeypatch.setattr(database, "engine", engine)
    config = Config("alembic.ini")
    command.downgrade(config, "f504c0de0002")
    assert not inspect(engine).has_table("drop_filings")
    command.upgrade(config, "head")
    command.check(config)
    with fresh.begin() as restored:
        backup.restore(restored, archive)
        assert not restored.scalar(select(HouseholdInvite))
        assert not restored.scalar(select(HouseholdMandate))
        assert (
            drop.read(profile.id, restored.get(auth.User, adult.id), restored)["reference"]
            == "private"
        )
