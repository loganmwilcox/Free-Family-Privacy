"""Pack three Buildx OCI outputs for docker load, including classic Docker engines."""

import argparse
import hashlib
import io
import json
import re
import tarfile
from pathlib import Path

COMPONENTS = ("family-privacy", "family-privacy-renderer", "family-privacy-relay")
ARCHES = {"amd64", "arm64"}


def blob(descriptor):
    digest = descriptor["digest"]
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", digest):
        raise ValueError("Unexpected digest")
    return "blobs/" + digest.replace(":", "/")


def read(archive, descriptor):
    data = archive.extractfile(blob(descriptor)).read()
    if (
        len(data) != descriptor["size"]
        or "sha256:" + hashlib.sha256(data).hexdigest() != descriptor["digest"]
    ):
        raise ValueError("Image metadata checksum mismatch")
    return json.loads(data)


def manifest(archive, arch):
    index = json.load(archive.extractfile("index.json"))
    (top,) = index["manifests"]
    children = read(archive, top)["manifests"]
    platforms = {}
    for item in children:
        platform = item.get("platform", {})
        if platform.get("os") != "linux":
            continue
        key = platform["architecture"]
        if key in platforms:
            raise ValueError("Duplicate platform")
        platforms[key] = item
    if set(platforms) != ARCHES:
        raise ValueError("Both Linux platforms are required")
    selected = platforms[arch]
    image = read(archive, selected)
    config = read(archive, image["config"])
    if (config["os"], config["architecture"]) != ("linux", arch):
        raise ValueError("Mismatched image platform")
    return selected, image


def record(archive, name, data):
    encoded = json.dumps(data, separators=(",", ":")).encode()
    info = tarfile.TarInfo(name)
    info.size = len(encoded)
    archive.addfile(info, io.BytesIO(encoded))


def pack(inputs, output, arch):
    images, classic, seen = [], [], set()
    with tarfile.open(output, "w") as bundle:
        for name, path in zip(COMPONENTS, inputs, strict=True):
            with tarfile.open(path) as source:
                desc, image = manifest(source, arch)
                for item in [desc, image["config"], *image["layers"]]:
                    filename = blob(item)
                    if filename in seen:
                        continue
                    seen.add(filename)
                    info = source.getmember(filename)
                    if not info.isfile() or info.size != item["size"]:
                        raise ValueError("Invalid image layer")
                    stream = source.extractfile(info)
                    if (
                        "sha256:" + hashlib.file_digest(stream, "sha256").hexdigest()
                        != item["digest"]
                    ):
                        raise ValueError("Image layer checksum mismatch")
                    bundle.addfile(info, source.extractfile(info))
                tag = name + ":wave-one"
                images.append(
                    desc
                    | {
                        "annotations": {
                            "io.containerd.image.name": "docker.io/library/" + tag,
                            "org.opencontainers.image.ref.name": tag,
                        }
                    }
                )
                classic.append(
                    {
                        "Config": blob(image["config"]),
                        "RepoTags": [tag],
                        "Layers": [blob(x) for x in image["layers"]],
                    }
                )
        record(bundle, "manifest.json", classic)
        record(bundle, "oci-layout", {"imageLayoutVersion": "1.0.0"})
        record(
            bundle,
            "index.json",
            {
                "schemaVersion": 2,
                "mediaType": "application/vnd.oci.image.index.v1+json",
                "manifests": images,
            },
        )
    with output.open("rb") as f:
        print(hashlib.file_digest(f, "sha256").hexdigest(), output.name, sep="  ", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "inputs", nargs=3, type=Path, help="OCI tar inputs in runtime, renderer, relay order"
    )
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    for arch in sorted(ARCHES):
        pack(args.inputs, args.out / f"family-privacy-linux-{arch}.tar", arch)
