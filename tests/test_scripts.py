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
