#!/bin/sh
# Run from the repository root. COMPOSE_FILE and COMPOSE_PROJECT_NAME select the installation.
set -eu
umask 077
mkdir -p backups backups/demo
name="manual-$(date -u +%Y%m%dT%H%M%SZ).fpb"
docker compose --profile backup run --rm -T --no-deps backup python -m app.cli backup "/archives/$name"
printf 'Stored %s in the mounted archives directory. Store recovery keys separately.\n' "$name"
