#!/bin/sh
# Run at the installation root. Keep Docker and the backup key off the API container.
set -eu
failed=0

private_mode() {
  [ ! -L "$1" ] || return 1
  mode=$(stat -c '%u:%a' "$1" 2>/dev/null || stat -f '%u:%Lp' "$1" 2>/dev/null) || return 1
  [ "$mode" = "$(id -u):$2" ]
}

check_keys() {
  [ -d "$keys" ] && private_mode "$keys" 700 || return 1
  for file in vault.key backup.key db.password owner.password postgres.password; do
    [ -f "$keys/$file" ] && private_mode "$keys/$file" 600 || return 1
  done
}

keys=${FP_KEYS:-}
if [ -z "$keys" ] && [ -f .env ]; then keys=$(sed -n 's/^FP_KEYS=//p' .env); fi
keys=${keys:-.private}
if check_keys; then
  echo "PASS  Secret directory and files are private."
else
  echo "FAIL  Check ownership and modes. Use 0700 for the secret directory and 0600 for files."
  failed=1
fi
if [ "$(timedatectl show --property=NTPSynchronized --value 2>/dev/null || :)" = yes ]; then
  echo "PASS  The host reports a synchronized clock."
else
  echo "WARN  Cannot confirm host time synchronization. Check automatic time for MFA."
fi

if ! services=$(docker compose config --services 2>/dev/null) ||
   ! status=$(docker compose ps --format '{{.Service}} {{.State}} {{.Health}}' 2>/dev/null); then
  echo "FAIL  Cannot read Compose status. Check Docker and the installation folder."
  exit 1
fi
for name in api db worker courier renderer relay; do
  if ! printf '%s\n' "$services" | grep -qx "$name"; then
    printf 'WARN  %s is disabled in this configuration.\n' "$name"
  elif printf '%s\n' "$status" | grep -qx "$name running healthy"; then
    printf 'PASS  %s is healthy.\n' "$name"
  else
    printf 'FAIL  %s has no healthy instance. Check service status.\n' "$name"
    failed=1
  fi
done
if ! docker compose exec -T api python -m app.cli doctor 2>/dev/null; then
  echo "FAIL  In-app checks failed or the API is unavailable."
  failed=1
fi
exit "$failed"
