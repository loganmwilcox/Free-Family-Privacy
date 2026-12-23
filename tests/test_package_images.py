"""Exercise the local bundle exporter without Docker or a public registry."""

import hashlib
import io
import json
import tarfile

import pytest

from tools import package_images as images


def source(path, *, missing=False, mislabel=False, corrupted=False):
    with tarfile.open(path, "w") as archive:

        def add(content, damage=False):
            data = json.dumps(content).encode()
            descriptor = {"size": len(data), "digest": "sha256:" + hashlib.sha256(data).hexdigest()}
            member = tarfile.TarInfo(images.blob(descriptor))
            member.size = len(data)
            archive.addfile(member, io.BytesIO(b"x" * len(data) if damage else data))
            return descriptor

        platforms = []
        for arch in ("amd64", "arm64"):
            if arch == "arm64" and missing:
                continue
            platform = {"os": "linux", "architecture": arch}
            config = add(
                platform | {"role": path.name, "architecture": "arm64" if mislabel else arch}
            )
            layer = add(["shared", arch], damage=corrupted)
            manifest = add({"config": config, "layers": [layer]})
            platforms.append(manifest | {"platform": platform})
        index = add({"manifests": platforms})
        images.record(archive, "index.json", {"manifests": [index]})
    return path


@pytest.mark.parametrize("arch", sorted(images.ARCHES))
def test_platform_bundle_includes_all_components_and_legacy_tags(tmp_path, arch, capsys):
    inputs = [source(tmp_path / name) for name in images.COMPONENTS]
    out = tmp_path / f"family-privacy-linux-{arch}.tar"
    images.pack(inputs, out, arch)
    assert (
        capsys.readouterr().out == f"{hashlib.sha256(out.read_bytes()).hexdigest()}  {out.name}\n"
    )
    with tarfile.open(out) as archive:
        manifests = json.load(archive.extractfile("index.json"))["manifests"]
        classic = json.load(archive.extractfile("manifest.json"))
        assert len(archive.getnames()) == len(set(archive.getnames()))
        for name, item, legacy in zip(images.COMPONENTS, manifests, classic, strict=True):
            manifest = images.read(archive, item)
            config = images.read(archive, manifest["config"])
            assert config == {"role": name, "os": "linux", "architecture": arch}
            assert item["annotations"]["org.opencontainers.image.ref.name"] == f"{name}:wave-one"
            assert legacy == {
                "RepoTags": [f"{name}:wave-one"],
                "Config": images.blob(manifest["config"]),
                "Layers": [images.blob(manifest["layers"][0])],
            }


@pytest.mark.parametrize("fault", ["missing", "mislabel", "corrupted"])
def test_platform_bundle_rejects_incomplete_or_corrupt_inputs(tmp_path, fault, capsys):
    path = source(tmp_path / "in.tar", **{fault: True})
    with pytest.raises(ValueError):
        images.pack([path] * 3, tmp_path / "out.tar", "amd64")
    assert not capsys.readouterr().out
