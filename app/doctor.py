"""Read-only, fixed-vocabulary installation diagnostics. No network probes."""

import shutil
from datetime import UTC
from pathlib import Path

from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import func, select

from app import db as database
from app import operations as ops
from app.bootstrap import _check
from app.config import settings
from app.db import Audit, now


def _schema_current(db):
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    expected = ScriptDirectory.from_config(config).get_heads()
    actual = MigrationContext.configure(db.connection()).get_current_heads()
    return set(actual) == set(expected)


def report(db):
    if not _schema_current(db):
        yield "FAIL", "Database schema differs from the installed version. Check migrations."
        return
    yield "PASS", "Database migrations are current."
    system = ops.installation(db)
    stamp = now()
    if system.stopped:
        yield "WARN", "Emergency stop is active. Review before resuming."
    if system.last_seen and 0 <= stamp - system.last_seen < 120:
        yield "PASS", "Worker heartbeat is recent."
    else:
        yield "FAIL", "Worker heartbeat is missing or stale. Check the worker."
    backup = db.scalar(select(func.max(Audit.at)).where(Audit.event == "backup.completed"))
    if backup and 0 <= stamp - backup <= 2 * ops.DAY:
        yield "PASS", "A backup ran in the last 48 hours. Verify the archive separately."
    else:
        yield "WARN", "No recent backup recorded. Check backup scheduling."
    clock = db.scalar(select(func.current_timestamp()))
    if clock.tzinfo is None:
        clock = clock.replace(tzinfo=UTC)
    if abs(clock.timestamp() - now()) > 10:
        yield "WARN", "Database and app clocks differ. Check time sync before using MFA."
    else:
        yield "PASS", "Database and app clocks agree within ten seconds."
    if shutil.disk_usage(Path.cwd()).free < 1024**3:
        yield "WARN", "Less than 1 GiB free on the application filesystem."
    else:
        yield "PASS", "At least 1 GiB free on the application filesystem."


def run():
    try:
        key = Path(settings.key_file)
        if key.parent.name == ".private":
            _check(key.parent, directory=True)
        _check(key)
        settings.validate()
    except (ValueError, OSError, RuntimeError):
        print("FAIL  Check configuration and private key permissions.")
        return 1
    print("PASS  Vault key and configuration are readable with private permissions.")
    failed = False
    try:
        with database.Sessions() as db:
            for level, message in report(db):
                print(f"{level}  {message}")
                failed |= level == "FAIL"
    except Exception:
        print("FAIL  Cannot verify installation. Check database access, keys and migrations.")
        return 1
    return int(failed)
