#!/bin/sh
# Build from one commit, keeping local changes and installation data out of the bundles.
set -eu
cd "$(dirname "$0")/.."
revision=$(git rev-parse HEAD)
out=${1:-"dist/images-$revision"}
if [ -e "$out" ]; then
  echo "Choose a new output directory. $out already exists." >&2
  exit 1
fi
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
mkdir "$tmp/source" "$tmp/result"
git archive --format=tar -o "$tmp/tree.tar" "$revision"
tar xf "$tmp/tree.tar" -C "$tmp/source"
(
  cd "$tmp/source"
  for part in runtime renderer relay; do
    docker buildx build --platform linux/amd64,linux/arm64 --target "$part" \
      --provenance=mode=min --output "type=oci,dest=$tmp/$part.tar" .
  done
  python3 tools/package_images.py --out "$tmp/result" \
    "$tmp/runtime.tar" "$tmp/renderer.tar" "$tmp/relay.tar" > deploy/prebuilt.sha256
  printf '%s\n' "$revision" > deploy/source-revision
  tar czf "$tmp/result/installer.tar.gz" .
)
(
  cd "$tmp/result"
  sha256sum --check "$tmp/source/deploy/prebuilt.sha256"
)
mkdir -p "$out"
mv "$tmp/result/"* "$out/"
echo "Installer and both Linux image archives for $revision are in $out"
