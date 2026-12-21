"""Rebuild the offline snapshots from local Git checkouts. No network I/O.

Run from the project root. See app/catalog/README.md for inputs and licenses.
The optional YAML parser is needed only to maintain these public data files.
"""

import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path
from urllib.parse import urlsplit

OPTERY = "34c52409dea9accbc9bbcc0d929c534101ce3ca9"
PREVIOUS = "bc8c0e49e53af4555d07cb345f65515e63dcb9d3"
DELISTD = "18f936031c0c7d7feab9c65a9603d9efac87250a"
DIGEST = {
    OPTERY: "bcfe0e463352bb3b51343ab393385574aba41f171a85f27b47f49dcfc4d3a0f1",
    PREVIOUS: "06da91cca1e3d814455af531a1e45681eeea3d4090cac6d05d2aa0e8b0f221a6",
    DELISTD: "a8843095cd277f666d35af02c7d3d3c82a5386bce9c3153ed506491d9d913fd0",
}

# Allow only role addresses. No employee contact, unstructured narrative,
# subject URLs, address/phone, user-specific searches or replies.
ROLES = {
    "privacy",
    "dataprivacy",
    "dpo",
    "compliance",
    "support",
    "legal",
    "optout",
    "dataprotection",
    "privacyrequest",
    "askprivacy",
    "ccpa",
    "gdpr",
    "dsr",
}


def read_at(path: Path, revision: str, file: str) -> bytes:
    data = subprocess.check_output(["git", "-C", str(path), "show", f"{revision}:{file}"])
    if hashlib.sha256(data).hexdigest() != DIGEST[revision]:
        raise ValueError("Unexpected source digest. Review changes before updating pins.")
    return data


def candidate(raw: dict) -> dict:
    domain = (urlsplit(raw.get("website", "")).hostname or "").removeprefix("www.")
    record = {"id": str(raw["id"]), "name": raw.get("title") or raw["name"], "domain": domain}
    route = raw.get("opt_out_url", "")
    if re.fullmatch(r"https://[a-zA-Z0-9.-]+(?:/[A-Za-z0-9_./-]*)?", route):
        record["route"] = route
    email = raw["email"].strip().lower()
    if email.split("@")[0] in ROLES and re.fullmatch(r"[a-z]+@[a-z0-9.-]+", email):
        record["role"] = email
    if "title" in raw:
        if route:
            record["lead"] = "https" if route.startswith("https://") else "http_blocked"
        elif email:
            record["lead"] = "email_only"
        elif raw.get("opt_out_guide_url"):
            record["lead"] = "guide_only"
        else:
            record["lead"] = "unresolved"
        record["tier"] = (
            "Expanded Reach" if raw["is_expanded_reach"] else raw["optery_support_tier"]
        )
        record["category"] = raw["type"] or "Unclassified"
    else:
        for field in ("category", "region", "parent", "countries", "researched"):
            if raw.get(field):
                record[field] = raw[field]
    return record


def snapshot(target: Path, source: str, rows: list[dict]) -> None:
    # One public source record per line for reviewable updates.
    body = "".join(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n" for row in rows)
    path = target / f"{source}.jsonl"
    path.write_bytes(body.encode("utf-8"))
    print(f"{len(rows):4} {hashlib.sha256(path.read_bytes()).hexdigest()} {path.name}")


def main():
    import yaml  # optional maintainer dependency, not used to load the application

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("optery", type=Path)
    parser.add_argument("delistd", type=Path)
    parser.add_argument("--output", type=Path, default=Path("app/catalog"))
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    path = "data/data-brokers.json"
    current = [candidate(item) for item in json.loads(read_at(args.optery, OPTERY, path))]
    past = [candidate(item) for item in json.loads(read_at(args.optery, PREVIOUS, path))]
    other = yaml.safe_load(read_at(args.delistd, DELISTD, "data/brokers.yaml"))["brokers"]
    snapshot(args.output, "optery", current)
    snapshot(args.output, "delistd", [candidate(item) for item in other])

    # Historical rows never contribute to current coverage. Preserve field
    # differences for independent drift review by stable upstream identifier.
    old = {row["id"]: row for row in past}
    new = {row["id"]: row for row in current}
    changes = []
    for broker_id in sorted(old.keys() | new.keys()):
        before, after = old.get(broker_id), new.get(broker_id)
        if not before or not after:
            changes.append(
                {"id": broker_id, "change": "added" if after else "missing", "row": after or before}
            )
        elif before != after:
            previous = {
                k: before.get(k)
                for k in before.keys() | after.keys()
                if before.get(k) != after.get(k)
            }
            changes.append({"id": broker_id, "change": "changed", "previous": previous})
    snapshot(args.output, "optery-changes", changes)


if __name__ == "__main__":
    main()
