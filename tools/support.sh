#!/bin/sh
set -eu
umask 077
mkdir -p .private
dest=".private/support-$(date -u +%Y%m%dT%H%M%SZ).json"
set -C
docker compose exec -T api python -m app.cli support > "$dest"
printf 'Local diagnostics saved to %s. Inspect before sharing.\n' "$dest"
