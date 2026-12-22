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
  # Nothing may write or send while the database changes shape.
  docker compose --profile autopilot stop courier worker api
  if ! ./setup.sh; then
    cat >&2 <<'EOF'

The update did not finish. Your data is still here, and there is a fresh copy in
the backups folder. Fix the problem shown above and run ./setup.sh again.
To go back instead, follow "Upgrade and rollback" in docs/operations/recovery.md
EOF
    exit 1
  fi
}
main "$@"
