#!/bin/sh
# The caller chooses a new Compose project. The application refuses nonempty destinations.
set -eu
if [ "$#" -ne 1 ]; then
  echo "Set COMPOSE_PROJECT_NAME to a new isolated name, then pass a backup filename" >&2
  exit 2
fi
: "${COMPOSE_PROJECT_NAME:?Choose a new isolated project for the restore drill}"
case "$1" in
  ''|*/*|*[!a-zA-Z0-9._-]*) echo 'Use the archive basename' >&2; exit 2 ;;
  *.fpb) ;;
  *) exit 2 ;;
esac
containers=$(docker compose ps --all --quiet)
if [ -n "$containers" ]; then
  echo "Use a new Compose project with no existing containers" >&2
  exit 1
fi
# A project taken down without -v still owns data. Check before running migrations.
# Reject alternative storage mappings whose freshness cannot be established.
volume=$(docker compose config --format json | python3 -c '
import json, sys
cfg = json.load(sys.stdin)
vol = cfg["volumes"]["dbdata"]
mounts = cfg["services"]["db"]["volumes"]
target = "/var/lib/postgresql/data"
matches = [m for m in mounts if m["target"] == target]
if (len(matches) != 1 or matches[0]["type"] != "volume"
        or matches[0].get("source") != "dbdata"
        or vol != {"name": cfg["name"] + "_dbdata"}):
    sys.exit("Restore requires a new default Compose database volume")
print(vol["name"])
')
volumes=$(docker volume ls --format '{{.Name}}')
if printf '%s\n' "$volumes" | grep -Fxq -- "$volume"; then
  echo "Retained database volume detected. Use a new project name." >&2
  exit 1
fi
docker compose up -d --wait db
docker compose run --rm -T --no-deps migrate alembic upgrade head
docker compose --profile backup run --rm -T --no-deps backup python -m app.cli restore "/archives/$1"
docker compose run --rm -T --no-deps api python -m app.cli check
echo "Only the isolated database is running. Follow the recovery guide before starting services."
