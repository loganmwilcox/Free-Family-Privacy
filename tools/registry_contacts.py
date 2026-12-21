"""Rebuild filed privacy contacts from the pinned California registration CSV, offline.

Only shared role mailboxes are kept. Named individuals' addresses are dropped.
"""

import argparse
import csv
import hashlib
import io
import json
import re
from pathlib import Path
from urllib.parse import urlsplit

from registry_filings import DIGEST

ROLE = re.compile(
    r"privacy|dpo|legal|compliance|ccpa|drop|opt-?_?out|dataprotect|datareq|datagov|databroker"
    r"|data-broker|dsr|requests?$|^(info|support|contact|hello|consumer\w*|customer\w*|"
    r"membersupport|service|security|infosec|inquiries|notice|safety|data|policy|remove|"
    r"unsubscribe|trust-and-safety|californiaregistry)$"
)


def contacts(data: bytes) -> list[dict]:
    if hashlib.sha256(data).hexdigest() != DIGEST:
        raise ValueError("Source changed. Review it before updating the pinned digest.")
    reader = csv.DictReader(io.StringIO(data.decode("utf-8-sig"), newline=""), strict=True)
    email = next(h for h in reader.fieldnames if "email" in h.lower())
    rows = []
    for row in reader:
        site = row["Data broker primary website:"].split(";")[0].strip()
        host = (urlsplit(site if "://" in site else "https://" + site).hostname or "").lower()
        mailbox = row[email].strip().lower()
        if host and "@" in mailbox and ROLE.search(mailbox.split("@")[0]):
            rows.append(
                {
                    "filing": int(row["Broker ID"]),
                    "host": host.removeprefix("www."),
                    "mailbox": mailbox,
                }
            )
    return sorted(rows, key=lambda r: r["filing"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("registration_csv", type=Path)
    args = parser.parse_args()
    for entry in contacts(args.registration_csv.read_bytes()):
        print(json.dumps(entry))
