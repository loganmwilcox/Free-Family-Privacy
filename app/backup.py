"""Bounded, authenticated logical snapshots. Restore only into a clean, migrated database."""

import base64
import json
import os
import re
import secrets
import stat
from pathlib import Path
from tempfile import TemporaryDirectory

from cryptography.fernet import Fernet
from sqlalchemy import delete, select, update

from app import ai, auth, autopilot, cases, dependents, migration, notify, rights, targets  # noqa: F401
from app.config import read_key, settings
from app.crypto import seal, unseal
from app.db import Base, audit, now
from app.identity import Delegation, Profile
from app.models import Domain, Job
from app.operations import installation

MAX_BYTES = 100 * 1024 * 1024
FORMAT = "family-privacy/1"
# Columns added since 0.3.0 with the value their migration gives an existing row.
# An older archive may lack all of a table's additions, never some of them.
ADDED = {
    "mailboxes": {"spam_validity": None, "spam_cursor": 0},
    "notification_configs": {"owed": 0, "urgent": False},
}


def _box():
    key = read_key(settings.backup_key_file)
    if secrets.compare_digest(key, settings.key):
        raise ValueError("Use an independent backup key")
    return Fernet(base64.urlsafe_b64encode(key))


def tables():
    return [
        table
        for table in Base.metadata.sorted_tables
        if table.name
        not in {
            "web_sessions",
            "inspection_runs",
            "assistant_grants",
            "browser_grants",
            "dependents",
            "household_invites",
            "household_mandates",
            "mail_mandates",
        }
    ]


def snapshot(db, path: Path):
    if db.get_bind().dialect.name == "postgresql":
        db.connection(execution_options={"isolation_level": "REPEATABLE READ"})
    else:
        db.connection().exec_driver_sql("BEGIN")
    installation(db)
    rows = {}
    size = 0
    for table in tables():
        records = rows[table.name] = []
        for record in db.execute(select(table).execution_options(yield_per=100)).mappings():
            data = dict(record)
            if table.name == "mailboxes":
                # Reconnect after restore. Never archive app passwords, device
                # codes, refresh tokens or active access tokens.
                context = f"mailbox:{data['profile_id']}:{data['revision']}"
                config = unseal(data["encrypted"], context)
                data["encrypted"] = seal(
                    {k: config[k] for k in ("address", "shared_login") if k in config}, context
                )
            if table.name == "web_visits":
                # Keep duplicate holds. Never restore a live browser or bearer link.
                data["transient"] = data["storage"] = None
            if table.name == "browser_followups":
                data["handle"] = None
            size += len(json.dumps(data))
            if size > MAX_BYTES:
                raise ValueError(
                    "Use a separately encrypted native database dump for large installations"
                )
            records.append(data)
    payload = json.dumps(
        dict(format=FORMAT, demo=settings.demo, tables=rows), separators=(",", ":")
    ).encode()
    token = _box().encrypt(payload)
    if len(token) > MAX_BYTES * 2:
        raise ValueError("Snapshot too large")
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as f:
        f.write(token)
        f.flush()
        os.fsync(f.fileno())
    audit(db, None, None, "backup.completed")


def restore(db, path: Path):
    """The caller supplies a transaction. Invalid archives abort the whole restore."""
    with path.open("rb") as f:
        token = f.read(MAX_BYTES * 2 + 1)
    if len(token) > 2 * MAX_BYTES:
        raise ValueError("Archive too large")
    data = json.loads(_box().decrypt(token))
    # A pre-operations archive lacks exactly these additive, initially empty tables.
    data["tables"].setdefault("drop_filings", [])
    data["tables"].setdefault("web_visits", [])
    data["tables"].setdefault("browser_work", [])
    data["tables"].setdefault("browser_followups", [])
    additive = {"case_captures", "catalog_baselines"}
    if set(data["tables"]) == {t.name for t in tables()} - additive:
        data["tables"].update({name: [] for name in additive})
    if (
        data["format"] != FORMAT
        or data["demo"] != settings.demo
        or set(data["tables"]) != {t.name for t in tables()}
    ):
        raise ValueError("Wrong installation mode or schema")
    for table in Base.metadata.sorted_tables:
        if db.execute(select(table).limit(1)).first() is not None:
            raise ValueError("Restore requires a fresh migrated database")
    for table in tables():
        rows = data["tables"][table.name]
        added = ADDED.get(table.name, {})
        rows = [r if added.keys() & r.keys() else {**r, **added} for r in rows]
        if any(set(r) != set(table.columns.keys()) for r in rows):
            raise ValueError("Unexpected fields in backup")
        if rows:
            db.execute(table.insert(), rows)
    system = installation(db, lock=True)
    system.stopped = True
    system.last_seen = None
    db.execute(
        update(Profile).values(
            authorized=False, suspended=True, policy_version=Profile.policy_version + 1
        )
    )
    db.execute(delete(Delegation))
    db.execute(
        update(Job)
        .where(Job.status == "running")
        .values(status="dead", last_error="review_after_restore", lease=None, lease_until=None)
    )
    db.execute(update(Domain).values(lease=None, available=0))
    from app.workflows.store import upgrade_references

    upgrade_references(db, now())
    from app import browser_tasks, followups, visits

    visits.stop(db)
    followups.stop(db)
    browser_tasks.recover(db, now())
    dependents.after_restore(db)
    autopilot.after_restore(db)
    ai.after_restore(db)
    notify.after_restore(db)
    audit(db, None, None, "backup.restored")


_SCHEDULED = re.compile(r"household-([0-9]{10,12})(?:-[0-9a-f]{16})?\.fpb")


def scheduled(directory: Path, days: int = 14):
    """Publish a complete snapshot before expiring scheduler-owned files only."""
    from app import db as database

    if type(days) is not int or days < 1:
        raise ValueError("Keep at least one day of scheduled backups")
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    stamp = now()
    final = directory / f"household-{stamp}-{secrets.token_hex(8)}.fpb"
    # Same-volume hard link is atomic and refuses to overwrite even on a collision.
    # A failed snapshot or DB commit leaves existing archives and retention untouched.
    with TemporaryDirectory(dir=directory, prefix=".household-") as temp:
        pending = Path(temp) / "pending"
        with database.Sessions.begin() as db:
            snapshot(db, pending)
        os.link(pending, final, follow_symlinks=False)

    cutoff = stamp - days * 86400
    for prior in directory.iterdir():
        match = _SCHEDULED.fullmatch(prior.name)
        if not match or int(match[1]) >= cutoff:
            continue
        try:
            info = prior.lstat()
            if stat.S_ISREG(info.st_mode) and info.st_mtime < cutoff:
                prior.unlink()
        except FileNotFoundError:
            continue  # Another scheduler may have already expired the same file.
