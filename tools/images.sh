#!/bin/sh
# Sourced by setup.sh. Never source a release manifest or an existing .env file.

image_platform() {
  case "$(docker info --format '{{.Architecture}}')" in
    x86_64|amd64) echo amd64 ;;
    aarch64|arm64) echo arm64 ;;
    *) stop "Prebuilt images need Linux amd64 or arm64." ;;
  esac
}

checksum_file() {
  if command -v sha256sum >/dev/null 2>&1; then
    sha256sum < "$1" | cut -d' ' -f1
  else
    shasum -a 256 < "$1" | cut -d' ' -f1
  fi
}

configure_images() {
  # Save the selection for Compose, backups and future maintenance commands.
  sed -E '/^FP_(API_IMAGE|RENDERER_IMAGE|RELAY_IMAGE|TAG)=/d' .env > .env.images
  printf 'FP_TAG=%s\n' "$1" >> .env.images
  if [ "$#" -eq 4 ]; then
    printf 'FP_API_IMAGE=%s\nFP_RENDERER_IMAGE=%s\nFP_RELAY_IMAGE=%s\n' "$2" "$3" "$4" >> .env.images
  fi
  mv .env.images .env
}

bundle_tag() {
  [ -f deploy/prebuilt.sha256 ] || stop "This source has no image checksums. Use the installer from the same build or choose --build."
  arch=$(image_platform) || exit 1
  expected=$(awk -v file="family-privacy-linux-$arch.tar" '$2 == file && NF == 2 {n++; sum=$1} END {if (n!=1) exit 1; print sum}' deploy/prebuilt.sha256) || stop "Missing or ambiguous bundle checksum. Use matching source or --build."
  printf '%s\n' "$expected" | grep -Eq '^[a-f0-9]{64}$' || stop "Missing a trusted checksum for this platform."
  tag="bundle-$(printf %s "$expected" | cut -c1-16)"
}

import_bundle() {
  bundle_tag
  [ -r "$1" ] && [ "$(checksum_file "$1")" = "$expected" ] || stop "Image checksum or platform mismatch. Use the matching source and image archives."
  docker image load --input "$1"
  for component in family-privacy family-privacy-renderer family-privacy-relay; do
    [ "$(docker image inspect --format '{{.Os}}/{{.Architecture}}' "$component:wave-one")" = "linux/$arch" ] || stop "Unexpected image platform."
    docker image tag "$component:wave-one" "$component:$tag"
  done
  configure_images "$tag"
}

# Verify without another install. This is the v2.6.3 index, pinned by digest.
COSIGN_IMAGE=gcr.io/projectsigstore/cosign@sha256:4bedb8de1c5c1abd8dea60de704ba449402d238623fa8bb33d2ccaa9beffcbf5
run_cosign() {
  if command -v cosign >/dev/null 2>&1; then
    cosign "$@"
  else
    docker run --rm --cap-drop ALL --security-opt no-new-privileges "$COSIGN_IMAGE" "$@"
  fi
}

release_value() {
  awk -v key="$1" '$1 == key && NF == 2 {n++; value=$2} END {if (n!=1) exit 1; print value}' deploy/images.lock
}

fetch_release() {
  [ -f deploy/images.lock ] || stop "No release lock in this checkout. Use --build or --images FILE."
  version=$(release_value version) || stop "Invalid release version."
  revision=$(release_value source) || stop "Missing release source."
  printf '%s\n' "$version" | grep -Eq '^v[0-9]+\.[0-9]+\.[0-9]+$' || stop "Expected a versioned release."
  printf '%s\n' "$revision" | grep -Eq '^[a-f0-9]{40}$' || stop "Invalid source revision."
  if [ -e .git ]; then
    [ "$(git rev-parse HEAD)" = "$revision" ] || stop "Source and release lock differ. Use a matching checkout or --build."
  fi
  repo=ghcr.io/loganmwilcox/free-family-privacy
  identity="https://github.com/loganmwilcox/Free-Family-Privacy/.github/workflows/docker.yml@refs/tags/$version"
  set --
  for part in runtime renderer relay; do
    digest=$(release_value "$part") || stop "Incomplete release lock."
    printf '%s\n' "$digest" | grep -Eq '^sha256:[0-9a-f]{64}$' || stop "Expected a release digest."
    if [ "$part" = runtime ]; then image="$repo@$digest"; else image="$repo-$part@$digest"; fi
    run_cosign verify --certificate-identity "$identity" \
      --certificate-oidc-issuer https://token.actions.githubusercontent.com \
      -a "git_sha=$revision" -a "component=$part" "$image" >/dev/null || stop "Image signature did not verify."
    set -- "$@" "$image"
  done
  for image in "$@"; do docker pull --quiet "$image"; done
  configure_images "$version" "$@"
}
