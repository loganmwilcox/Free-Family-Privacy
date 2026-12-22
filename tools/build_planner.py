"""Build the standalone public planner. Never reads local overlays, keys or a database."""

import argparse
import hashlib
import json
import zipfile
from pathlib import Path

from app import autopilot, registry, routes

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "planner"


def projection():
    records = {record["id"]: record for record in registry.load_catalog()}
    entries = []
    for route in routes.book().values():
        for bid in route.brokers:
            product = records[bid]
            entries.append(
                dict(
                    id=bid + "." + route.id,
                    product=product["name"],
                    email=route.mailbox,
                    domains=product["domains"],
                    region="Europe" if route.group == "europe" else "Other",
                )
            )
    template = autopilot.letter(
        ["{{product}}"], [dict(kind="name", value="{{full name}}")], "{{email}}"
    )
    return dict(
        snapshot="2026-12-22",
        template=template.replace("{{full name}}", "{{person}}"),
        services=sorted(entries, key=lambda e: e["product"].casefold()),
    )


def build(out):
    out.mkdir(parents=True, exist_ok=True)
    files = {
        name: (SOURCE / name).read_bytes()
        for name in ("index.html", "styles.css", "planner.js", "manifest.webmanifest")
    }
    files["shield.svg"] = (ROOT / "web/public/shield.svg").read_bytes()
    files["catalog.js"] = (
        "const catalog = " + json.dumps(projection(), ensure_ascii=True) + ";\n"
    ).encode()
    files["notices.txt"] = b"\n\n".join(
        (ROOT / path).read_bytes()
        for path in (
            "LICENSE.md",
            "app/catalog/README.md",
            "app/catalog/OPTERY-LICENSE.md",
            "app/catalog/DELISTD-LICENSE.txt",
        )
    )
    version = hashlib.sha256(
        b"".join(files.values()) + (SOURCE / "sw.js").read_bytes()
    ).hexdigest()[:16]
    files["sw.js"] = (
        "const version='fp-planner-"
        + version
        + "';\nconst assets="
        + json.dumps(list(files))
        + ";\n"
        + (SOURCE / "sw.js").read_text()
    ).encode()
    for name, data in files.items():
        (out / name).write_bytes(data)
    archive = out.with_name(out.name + ".zip")
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as bundle:
        for name in sorted(files):
            bundle.write(out / name, name)
    return archive


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, nargs="?", default=Path("dist/planner"))
    print(build(parser.parse_args().output))
