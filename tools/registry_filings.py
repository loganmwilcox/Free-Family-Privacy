"""Offline comparison of a pinned, official California registration CSV.

Export matched host and filing number only. Do not ship the input or any
registration text, contact information, addresses or personal identifiers.
"""

import argparse
import csv
import hashlib
import io
import json
from pathlib import Path
from urllib.parse import urlsplit

DIGEST = "9a465f1104a55eec20fd733d7f7fa395b10f87d8c974ef7f291e553a567b870d"
SOURCES = ("optery", "delistd", "optery-reconciliation")


def crosswalk(data: bytes, hosts: set[str]) -> list[dict]:
    if hashlib.sha256(data).hexdigest() != DIGEST:
        raise ValueError("Source changed. Review terms, headers and provenance before updating.")
    source = csv.DictReader(io.StringIO(data.decode("utf-8-sig"), newline=""), strict=True)
    references = set()
    for row in source:
        broker_id = row["Broker ID"]
        if not broker_id.isdecimal():
            raise ValueError("Expected a public filing number")
        for part in row["Data broker primary website:"].split(";"):
            value = part.strip()
            if not value:
                continue
            parsed = urlsplit(value if "://" in value else "https://" + value)
            if (
                parsed.scheme not in {"https", "http"}
                or "@" in parsed.netloc
                or ":" in parsed.netloc
            ):
                continue
            host = (parsed.hostname or "").removeprefix("www.").removesuffix(".")
            if host and host in hosts:
                references.add((host, int(broker_id)))
    return [{"host": host, "filing": filing} for host, filing in sorted(references)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("registration_csv", type=Path)
    parser.add_argument("--catalog", type=Path, default=Path("app/catalog"))
    args = parser.parse_args()
    hosts = {
        json.loads(row)["domain"]
        for name in SOURCES
        for row in (args.catalog / f"{name}.jsonl").read_text("utf-8").splitlines()
    }
    crosswalk_rows = crosswalk(args.registration_csv.read_bytes(), hosts)
    serialized = "".join(json.dumps(row) + "\n" for row in crosswalk_rows)
    target = args.catalog / "ca-registrations.jsonl"
    target.write_bytes(serialized.encode())
    print(f"{len(crosswalk_rows)} {hashlib.sha256(target.read_bytes()).hexdigest()} {target.name}")


if __name__ == "__main__":
    main()
