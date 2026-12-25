"""Compare a public California filing export offline. No activation or contact output."""

import argparse
import csv
import hashlib
import io
import json
import re
from pathlib import Path
from urllib.parse import urlsplit

from tools.registry_filings import DIGEST

SITE = "Data broker primary website:"
MAIL = "Data broker primary contact email address:"
LIMIT = 9_000_000
CATALOG = Path(__file__).resolve().parents[1] / "app" / "catalog"


def compare(data, contacts, registrations):
    if len(data) > LIMIT:
        raise ValueError
    digest = hashlib.sha256(data).hexdigest()
    table = csv.DictReader(io.StringIO(data.decode("utf-8-sig"), newline=""), strict=True)
    names = table.fieldnames or []
    if len(names) != len(set(names)) or not {"Broker ID", SITE, MAIL} <= set(names):
        raise ValueError
    filed = {}
    for row in table:
        if (
            None in row
            or None in row.values()
            or len(filed) >= 10_000
            or not re.fullmatch(r"[1-9][0-9]{0,8}", row["Broker ID"])
        ):
            raise ValueError
        key = int(row["Broker ID"])
        if key in filed:
            raise ValueError
        sites = set()
        for item in row[SITE].split(";"):
            value = item.strip()
            if not value:
                continue
            p = urlsplit(value if "://" in value else "https://" + value)
            if p.scheme in ("https", "http") and p.netloc.lower() == p.hostname:
                sites.add(p.hostname.removeprefix("www.").removesuffix("."))
        filed[key] = (sites, row[MAIL].strip().lower())
    if not filed:
        raise ValueError
    current = {row["filing"]: row for row in contacts}
    hosts = {}
    for row in [*registrations, *contacts]:
        hosts.setdefault(row["filing"], set()).add(row["host"])
    review = []
    for key in sorted(hosts.keys() | filed.keys()):
        reasons = []
        if key not in filed:
            reasons.append("missing_filing")
        elif key not in hosts:
            reasons.append("unmapped_filing")
        else:
            sites, mailbox = filed[key]
            if not hosts[key] <= sites:
                reasons.append("website_mismatch")
            if key in current and current[key]["mailbox"].lower() != mailbox:
                reasons.append("contact_changed")
        if reasons:
            review.append(
                {
                    "filing": key,
                    "signals": reasons,
                    "proposal": "review_source" if key not in hosts else "quarantine_change",
                }
            )
    return {
        "sha256": digest,
        "matches_pin": digest == DIGEST,
        "filings": len(filed),
        "contacts_checked": len(current),
        "proposals": review,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path)
    args = parser.parse_args()

    def rows(name):
        return [json.loads(line) for line in (CATALOG / name).read_text("utf-8").splitlines()]

    try:
        with args.csv.open("rb") as source:
            result = compare(
                source.read(LIMIT + 1), rows("ca-contacts.jsonl"), rows("ca-registrations.jsonl")
            )
    except (csv.Error, OSError, TypeError, ValueError, KeyError, AttributeError):
        parser.error("Invalid registration export. Check source, format and size offline.")
    print(json.dumps(result, indent=2))
    if not result["matches_pin"]:
        raise SystemExit("Source changed. Review proposals before updating pinned evidence.")


if __name__ == "__main__":
    main()
