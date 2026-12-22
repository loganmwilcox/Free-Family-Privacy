"""Offline operator diagnostics must never print a household value or exception detail."""

import os
import subprocess
from pathlib import Path

import pytest

from app import bootstrap, doctor, operations
from app import db as database
from app.config import read_key, settings
from app.db import audit, now
from tests import test_backup

fresh = test_backup.fresh
SCRIPT = Path(__file__).resolve().parents[1] / "tools/doctor.sh"


@pytest.fixture
def directory(tmp_path, monkeypatch):
    path = tmp_path / ".private"
    bootstrap.initialize(path)
    monkeypatch.setattr(settings, "key_file", str(path / "vault.key"))
    monkeypatch.setattr(settings, "key", read_key(settings.key_file))
    return path


def test_health_uses_current_migration_and_durable_audit(fresh, directory, monkeypatch, capsys):
    monkeypatch.setattr(database, "Sessions", fresh)
    with fresh.begin() as db:
        operations.installation(db, create=True).last_seen = now()
        audit(db, None, None, "backup.completed", "synthetic-private-target")
    assert doctor.run() == 0
    output = capsys.readouterr().out
    assert "migrations are current" in output and "heartbeat is recent" in output
    assert "last 48 hours" in output and "synthetic-private-target" not in output
    with fresh.begin() as db:
        system = operations.installation(db)
        system.last_seen = now() - 180
        system.stopped = True
        db.query(database.Audit).delete()
    assert doctor.run() == 1
    output = capsys.readouterr().out
    assert "FAIL  Worker" in output and "Emergency stop" in output and "No recent backup" in output


def test_doctor_rejects_unmigrated_and_exposed_installations(db, directory, capsys):
    assert doctor.run() == 1
    assert "schema differs" in capsys.readouterr().out
    (directory / "vault.key").chmod(0o640)
    assert doctor.run() == 1
    assert "key permissions" in capsys.readouterr().out


def test_database_failure_does_not_leak_details(directory, monkeypatch, capsys):
    def unavailable():
        raise RuntimeError("synthetic-private-error")

    monkeypatch.setattr(database, "Sessions", unavailable)
    assert doctor.run() == 1
    output = capsys.readouterr()
    assert "Check database access" in output.out
    assert "synthetic-private-error" not in output.out and not output.err


def test_host_checks_service_health_and_all_keys(tmp_path, directory):
    client = tmp_path / "docker"
    client.write_text(
        """#!/bin/sh
echo synthetic-private-error >&2
case "$2" in
  config) printf 'api\\nworker\\n' ;;
  ps) printf 'api running healthy\\nworker running %s\\n' "$HEALTH" ;;
  exec) test "$*" = "compose exec -T api python -m app.cli doctor" ;;
  *) exit 1 ;;
esac
"""
    )
    client.chmod(0o700)

    def run(status):
        result = subprocess.run(
            [SCRIPT],
            cwd=tmp_path,
            env={"PATH": f"{tmp_path}:{os.environ['PATH']}", "HEALTH": status},
            capture_output=True,
            text=True,
        )
        assert not result.stderr and "synthetic-private-error" not in result.stdout
        return result

    assert run("healthy").returncode == 0
    failure = run("unhealthy")
    assert failure.returncode == 1 and "FAIL  worker" in failure.stdout
    (directory / "backup.key").chmod(0o644)
    failure = run("healthy")
    assert failure.returncode == 1 and "FAIL  Check ownership" in failure.stdout
