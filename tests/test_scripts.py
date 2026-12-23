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


@pytest.fixture
def installation(tmp_path):
    import shutil

    for directory in ("tools", "bin", "deploy"):
        (tmp_path / directory).mkdir()
    for name in ("tools/images.sh", "setup.sh", ".env.example"):
        shutil.copy(ROOT / name, tmp_path / name)
    (tmp_path / ".env").write_text(
        "FP_TAG=local\nFP_ORIGIN=http://127.0.0.1:3101\nCOMPOSE_PROFILES=autopilot,backup,reviewed\n"
    )
    for name, body in {
        "docker": """echo "docker $*" >> "$LOG"
case "$*" in
  'info --format {{.Architecture}}') echo amd64 ;;
  'image inspect --format {{.Os}}/{{.Architecture}} '*) echo linux/amd64 ;;
  'compose config --services') printf 'api\\nexecutor\\n' ;;
  *cosign@*component=renderer*) test -z "$BAD_SIGNATURE" ;;
esac""",
        "cosign": """echo "cosign $*" >> "$LOG"
case "$*" in
   *component=renderer*) test -z "$BAD_SIGNATURE" ;;
esac""",
        "id": "echo 1000",
    }.items():
        script = tmp_path / "bin" / name
        script.write_text("#!/bin/sh\n" + body + "\n")
        script.chmod(0o700)
    log = tmp_path / "calls"

    def run(*args, fail=False):
        log.write_text("")
        result = subprocess.run(
            [tmp_path / "setup.sh", "--no-account", *args],
            cwd=tmp_path,
            env={
                "PATH": f"{tmp_path}/bin:{os.environ['PATH']}",
                "LOG": str(log),
                "BAD_SIGNATURE": "1" if fail else "",
            },
            capture_output=True,
            timeout=10,
        )
        return result.returncode, log.read_text()

    return run


def test_release_uses_only_three_verified_digest_pins(installation, tmp_path):
    data = ["version v1.2.3", "source " + "e" * 40]
    data.extend(
        name + " sha256:" + key * 64
        for name, key in zip(("runtime", "renderer", "relay"), "abc", strict=True)
    )
    path = tmp_path / "deploy/images.lock"
    path.write_text("\n".join(data) + "\n")
    code, calls = installation(fail=True)
    assert code and "docker pull" not in calls and " stop " not in calls
    assert "FP_API_IMAGE" not in (tmp_path / ".env").read_text()
    code, calls = installation()
    assert not code
    assert calls.count("cosign verify") == 3 and calls.count("docker pull --quiet") == 3
    assert "docker compose build" not in calls
    assert "docker.yml@refs/tags/v1.2.3" in calls
    assert (
        "ghcr.io/loganmwilcox/free-family-privacy@sha256:" + "a" * 64 + " python -m app.bootstrap"
        in calls
    )
    assert (tmp_path / ".env").read_text().count("@sha256:") == 3
    # Docker is the only host requirement, so verification falls back to a pinned container.
    (tmp_path / "bin/cosign").rename(tmp_path / "bin/unused")
    code, calls = installation(fail=True)
    assert code and "docker pull" not in calls and " stop " not in calls
    code, calls = installation()
    assert not code and calls.count("projectsigstore/cosign@sha256:") == 3
    assert calls.rindex(" verify --certificate-identity ") < calls.index("docker pull --quiet")
    path.write_text("\n".join(data[:-1]) + "\n")
    code, calls = installation("--pull")
    assert code and "docker pull" not in calls and " stop " not in calls
    code, calls = installation("--build")
    assert not code and "compose build api" in calls and "compose build renderer relay" in calls
    assert "FP_API_IMAGE" not in (tmp_path / ".env").read_text()


def test_bundle_checksum_and_persistent_local_selection(installation, tmp_path):
    import hashlib

    archive = tmp_path / "local.tar"
    archive.write_bytes(b"synthetic")
    # A checkout must never vouch for images built from some other commit.
    assert not (ROOT / "deploy/prebuilt.sha256").exists()
    code, calls = installation("--images", archive.name)
    assert code and "image load" not in calls and " stop " not in calls
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    (tmp_path / "deploy/prebuilt.sha256").write_text(digest + "  family-privacy-linux-amd64.tar\n")
    code, calls = installation("--images", archive.name)
    assert not code and "image load --input local.tar" in calls
    assert "build " not in calls and "pull " not in calls and calls.count("image tag") == 3
    assert "family-privacy:bundle-" + digest[:16] + " python -m app.bootstrap" in calls
    code, calls = installation()
    assert not code and "build " not in calls and "pull " not in calls and "image load" not in calls
    archive.write_bytes(b"changed")
    code, calls = installation("--images", archive.name)
    assert code and "image load" not in calls and " stop " not in calls
    # An archive upgrade must not run the new migration with last release's images.
    (tmp_path / "deploy/prebuilt.sha256").write_text(
        "f" * 64 + "  family-privacy-linux-amd64.tar\n"
    )
    code, calls = installation()
    assert code and "bootstrap" not in calls and " stop " not in calls
