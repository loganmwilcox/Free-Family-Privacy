"""Operator script safety checks with a non-networking Docker double."""

import os
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("mode", ["retained", "inventory_error", "containers_error", "bind_mount"])
def test_refuse_restore_before_postgres_startup(tmp_path, mode):
    docker = tmp_path / "docker"
    docker.write_text(
        """#!/bin/sh
case "$1 $2" in
  'compose ps')
    if [ "$MODE" = containers_error ]; then exit 1; fi ;;
  'compose config')
    type=volume
    if [ "$MODE" = bind_mount ]; then type=bind; fi
    echo '{"name":"lab","services":{"db":{"volumes":[{"type":"'"$type"'","source":"dbdata","target":"/var/lib/postgresql/data"}]}},"volumes":{"dbdata":{"name":"lab_dbdata"}}}' ;;
  'volume ls')
    if [ "$MODE" = inventory_error ]; then exit 1; fi
    if [ "$MODE" = retained ]; then echo lab_dbdata; fi ;;
  *) touch unexpected-effect; exit 3 ;;
esac
"""
    )
    docker.chmod(0o700)
    result = subprocess.run(
        [ROOT / "tools" / "restore.sh", "fixture.fpb"],
        cwd=tmp_path,
        env={
            "PATH": f"{tmp_path}:{os.environ['PATH']}",
            "COMPOSE_PROJECT_NAME": "lab",
            "MODE": mode,
        },
        capture_output=True,
        timeout=10,
    )
    assert result.returncode != 0
    assert not (tmp_path / "unexpected-effect").exists()


@pytest.mark.parametrize("fails", ["", "pull", "setup"])
def test_update_backs_up_first_and_explains_a_failure(tmp_path, fails):
    log = tmp_path / "log"
    (tmp_path / "bin").mkdir()
    (tmp_path / "tools").mkdir()
    (tmp_path / ".env").touch()
    scripts = {
        "bin/git": 'case "$1" in status) ;; *) echo "git $1" >> "$LOG"; [ "$FAILS" != pull ] ;; esac',
        "bin/docker": 'echo "docker $*" >> "$LOG"',
        "tools/backup.sh": 'echo backup >> "$LOG"',
        "setup.sh": 'echo setup >> "$LOG"; [ "$FAILS" != setup ]',
        "update.sh": (ROOT / "update.sh").read_text().partition("\n")[2],
    }
    for name, body in scripts.items():
        path = tmp_path / name
        path.write_text("#!/bin/sh\n" + body + "\n")
        path.chmod(0o700)
    result = subprocess.run(
        [tmp_path / "update.sh"],
        env={
            "PATH": f"{tmp_path}/bin:{os.environ['PATH']}",
            "LOG": str(log),
            "FAILS": fails,
        },
        capture_output=True,
        text=True,
        timeout=10,
    )
    steps = ["backup", "git pull", "setup"]
    # A failed download leaves the running version alone.
    assert log.read_text().splitlines() == (steps[:2] if fails == "pull" else steps)
    assert (result.returncode == 0) == (not fails)
    assert ("Your data is still here" in result.stderr) == (fails == "setup")


@pytest.mark.parametrize("stopped", [True, False])
@pytest.mark.parametrize("reviewed", [True, False])
def test_setup_stops_writers_before_migrating(tmp_path, stopped, reviewed):
    # An older update.sh runs this file after downloading it, so the stop belongs here.
    log = tmp_path / "log"
    (tmp_path / "bin").mkdir()
    (tmp_path / ".private").mkdir()
    (tmp_path / ".private" / "vault.key").touch()
    (tmp_path / ".env").write_text("FP_TAG=local\nFP_ORIGIN=http://127.0.0.1:3101\n")
    for name, body in {
        "docker": 'echo "$*" >> "$LOG"; case "$*" in "compose config --services") echo "$SERVICES" ;; *" stop "*) [ "$STOPPED" = True ] ;; esac',
        "id": "echo 1000",
    }.items():
        path = tmp_path / "bin" / name
        path.write_text("#!/bin/sh\n" + body + "\n")
        path.chmod(0o700)
    script = tmp_path / "setup.sh"
    script.write_text((ROOT / "setup.sh").read_text())
    script.chmod(0o700)
    result = subprocess.run(
        [script, "--no-account"],
        env={
            "PATH": f"{tmp_path}/bin:{os.environ['PATH']}",
            "LOG": str(log),
            "STOPPED": str(stopped),
            "SERVICES": "api\nexecutor" if reviewed else "api",
        },
        capture_output=True,
        timeout=10,
    )
    calls = log.read_text().splitlines()
    stop = calls.index(
        "compose --profile autopilot --profile reviewed stop executor renderer relay courier worker api"
    )
    assert ("compose build renderer relay" in calls[:stop]) == reviewed
    starts = [i for i, call in enumerate(calls) if call.startswith("compose up")]
    assert (result.returncode == 0) == stopped
    assert starts == ([stop + 1] if stopped else [])
