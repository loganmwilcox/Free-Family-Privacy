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
if [ -n "$(docker compose ps --all --quiet)" ]; then
  echo "Use a new Compose project with no existing containers" >&2
  exit 1
fi
docker compose up -d --wait db
docker compose run --rm -T --no-deps migrate alembic upgrade head
docker compose --profile backup run --rm -T --no-deps backup python -m app.cli restore "/archives/$1"
docker compose run --rm -T --no-deps api python -m app.cli check
echo "Only the isolated database is running. Follow the recovery guide before starting services."
