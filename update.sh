#!/bin/sh
# Back up, fetch the latest release, rebuild and restart.
set -eu
cd "$(dirname "$0")"
# Read whole before running, because the update can replace this file.
main() {
  [ -f .env ] || { echo "Run ./setup.sh first." >&2; exit 1; }
  if [ -n "$(git status --porcelain --untracked-files=no)" ]; then
    echo "You have local changes. Commit or undo them before updating." >&2
    exit 1
  fi
  echo "Backing up"
  ./tools/backup.sh
  git pull --ff-only
  exec ./setup.sh
}
main "$@"
