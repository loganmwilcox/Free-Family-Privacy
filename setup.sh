#!/bin/sh
# One command to install, repair or restart Family Privacy. Safe to run again.
set -eu
cd "$(dirname "$0")"
umask 077

say() { printf '\n\033[1m%s\033[0m\n' "$1"; }
stop() { printf '\n%s\n' "$1" >&2; exit 1; }

mode=auto
bundle=""
origin=""
account=yes
port=3101
while [ "$#" -gt 0 ]; do
  case "$1" in
    --origin) [ "$#" -ge 2 ] || stop "Add the address after --origin."; origin="$2"; shift 2 ;;
    --port) [ "$#" -ge 2 ] || stop "Add a number after --port."; port="$2"; shift 2 ;;
    --images) [ "$#" -ge 2 ] || stop "Add the image archive path."; mode=images; bundle="$2"; shift 2 ;;
    --build) mode=build; shift ;;
    --pull) mode=pull; shift ;;
    --no-account) account=no; shift ;;
    -h|--help)
      echo "Usage: ./setup.sh [--port 3101] [--origin https://privacy.example.lan]"
      echo "  --origin  HTTPS address, if you put a TLS proxy in front for other devices"
      echo "  --images FILE   Load the matching prebuilt Docker archive"
      echo "  --pull          Verify and pull a pinned signed release"
      echo "  --build         Build all selected images from source"
      echo "  --no-account  Skip creating the first account"
      exit 0 ;;
    *) stop "Unknown option: $1. Try ./setup.sh --help" ;;
  esac
done
case "$port" in ''|*[!0-9]*) stop "The port must be a number." ;; esac
case "$origin" in ''|https://*) ;; *) stop "--origin must start with https://" ;; esac

[ "$(id -u)" -ne 0 ] || stop "Run this as your normal user, not with sudo."
command -v docker >/dev/null 2>&1 || stop "Install Docker first: https://docs.docker.com/get-docker/"
docker compose version >/dev/null 2>&1 || stop "Update Docker. This needs Docker Compose v2."
docker info >/dev/null 2>&1 || stop "Docker is not running, or your user cannot use it. Start Docker and try again."

if [ ! -f .env ]; then
  say "Writing settings to .env"
  if [ -n "$origin" ]; then secure=true; else origin="http://127.0.0.1:$port"; secure=false; fi
  sed -e "s|^FP_ORIGIN=.*|FP_ORIGIN=$origin|" \
      -e "s|^FP_SECURE_COOKIE=.*|FP_SECURE_COOKIE=$secure|" \
      -e "s|^FP_PORT=.*|FP_PORT=$port|" \
      -e "s|^FP_UID=.*|FP_UID=$(id -u)|" \
      -e "s|^FP_GID=.*|FP_GID=$(id -g)|" .env.example > .env.new
  mv .env.new .env
else
  echo "Using your existing .env"
  if ! grep -q '^FP_EMAIL=true' .env || ! grep -q '^COMPOSE_PROFILES=.*autopilot' .env; then
    echo "Autopilot is off. To turn it on, set FP_EMAIL=true and COMPOSE_PROFILES=autopilot,backup in .env"
  fi
fi
mkdir -p backups
# These public bind mounts run under the Postgres and nginx container UIDs.
# A checkout made with umask 077 otherwise leaves the database half initialized.
if [ -f deploy/roles.sh ]; then
  chmod a+rx deploy/roles.sh
  chmod a+r deploy/nginx.conf
fi

if [ ! -f .private/vault.key ]; then
  # A database without its key cannot be opened. Never replace a missing key silently.
  if docker volume ls --format '{{.Name}}' | grep -Fxq "${COMPOSE_PROJECT_NAME:-family-privacy}_dbdata"; then
    stop "Found an existing database but no .private/vault.key. Restore your key files first. See docs/operations/recovery.md"
  fi
  say "Creating encryption keys"
fi
# Existing household installations also receive the isolated browser.
if grep -q '^COMPOSE_PROFILES=' .env && ! grep -q '^COMPOSE_PROFILES=.*reviewed' .env; then
  sed 's/^COMPOSE_PROFILES=.*/&,reviewed/' .env > .env.new
  mv .env.new .env
fi
# A signed release includes the exact three index digests. A source checkout
# without those pins keeps the local build path.
if [ "$mode" = auto ]; then
  if [ -f deploy/images.lock ]; then
    mode=pull
  elif grep -q '^FP_TAG=bundle-' .env; then
    mode=loaded
  elif grep -q '^FP_API_IMAGE=' .env; then
    stop "A pinned installation needs its release lock or an explicit --build."
  else
    mode=source
  fi
fi
if [ "$mode" != source ]; then
  # shellcheck source=tools/images.sh
  . ./tools/images.sh
fi
unset FP_TAG FP_API_IMAGE FP_RENDERER_IMAGE FP_RELAY_IMAGE
case "$mode" in
  images) import_bundle "$bundle" ;;
  pull) fetch_release ;;
  build) configure_images local ;;
  loaded)
    bundle_tag
    [ "$(sed -n 's/^FP_TAG=//p' .env)" = "$tag" ] || stop "Installed images and source differ. Load matching images with --images FILE or use --build."
    for component in family-privacy family-privacy-renderer family-privacy-relay; do
      docker image inspect "$component:$tag" >/dev/null || stop "Load the bundle again with --images FILE or use --build."
    done ;;
esac
tag=$(sed -n 's/^FP_TAG=//p' .env)
tag=${tag:-local}
if [ "$mode" = source ] || [ "$mode" = build ]; then
  if [ -n "${FP_BUILD_CA:-}" ]; then
    docker build --secret "id=build_ca,src=$FP_BUILD_CA" -t "family-privacy:$tag" .
  else
    say "Building. The first time takes a few minutes."
    docker compose build api
  fi
  services=$(docker compose config --services)
  if printf '%s\n' "$services" | grep -qx executor; then
    if [ -n "${FP_BUILD_CA:-}" ]; then
      docker build --secret "id=build_ca,src=$FP_BUILD_CA" --target renderer \
        -t "family-privacy-renderer:$tag" .
      docker compose build relay
    else
      docker compose build renderer relay
    fi
  fi
fi
api_image=$(sed -n 's/^FP_API_IMAGE=//p' .env)
api_image=${api_image:-family-privacy:$tag}
# Runs in the image, so the host needs Docker and nothing else.
docker run --rm --network none --user "$(id -u):$(id -g)" -v "$PWD:/host" \
  "$api_image" python -m app.bootstrap --directory /host/.private

say "Starting"
# Nothing may write or send while the database changes shape.
docker compose --profile autopilot --profile reviewed stop executor renderer relay courier worker api
docker compose up -d --wait --no-build

if [ "$account" = yes ] && ! docker compose exec -T api python -m app.cli has-users; then
  say "Create your household and first private profile"
  echo "Each adult needs a separate account. Enter your own private passphrase when prompted."
  created=""
  while [ -z "$created" ]; do
    printf 'Choose a username (3 or more letters, numbers or dashes): '
    read -r name || stop "Run ./setup.sh again in a terminal to create your account."
    if docker compose exec api python -m app.cli create-user "$name" --admin; then created=yes; fi
  done
fi

address=$(sed -n 's/^FP_ORIGIN=//p' .env)
say "Ready: $address"
cat <<EOF
Next:
  1. Open $address and sign in.
  2. Scan the code with an authenticator app.
  3. Choose Start setup on Overview. Set up local checks first.
     Email and browser agents are optional. Review a small pilot before expanding.

Copy the .private folder somewhere safe and offline. Your backups cannot be
opened without it.

Invite another adult from Settings after signing in.
Check this installation with ./tools/doctor.sh
EOF
if [ -e .git ]; then
  echo "Update later with ./update.sh"
else
  echo "See docs/deployment/install.md before upgrading this archive installation."
fi
