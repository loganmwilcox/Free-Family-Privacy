#!/bin/sh
# This script never selects the household database.
set -eu
umask 077
export FP_DEMO_TAG=synthetic-demo COMPOSE_PROFILES=""
FP_UID=$(id -u)
FP_GID=$(id -g)
export FP_UID FP_GID
if [ "$FP_UID" -eq 0 ]; then
  echo "Run as a non-root Docker operator." >&2
  exit 1
fi
mkdir -p backups/demo
python3 -m app.bootstrap --directory .private/demo
demo_compose() {
  docker compose -p family-privacy-demo -f compose.yaml -f compose.demo.yaml "$@"
}
demo_compose config --quiet
if [ -n "${FP_BUILD_CA:-}" ]; then
  docker build --secret "id=build_ca,src=$FP_BUILD_CA" -t "family-privacy:$FP_DEMO_TAG" .
else
  demo_compose build api
fi
demo_compose up -d --wait --no-build
demo_compose port gateway 8101
