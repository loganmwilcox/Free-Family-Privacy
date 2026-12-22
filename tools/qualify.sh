#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
case "${1:-}" in
  ''|*[!a-z0-9-]*) echo "Usage: ./tools/qualify.sh SITE" >&2; exit 2 ;;
esac
umask 077
mkdir -p evidence
echo "Watch the approved visit in Action Center → Browser tasks." >&2
output=$(docker compose exec -T executor python -m app.qualify "$1")
printf '%s\n' "$output" | tee "evidence/$1.result.json"
