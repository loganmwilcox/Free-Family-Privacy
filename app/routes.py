"""Reviewed removal routes shipped with the release. Read-only and offline.

A route is a mailbox that may receive a request once an adult approves it. The
evidence behind each mailbox decides its group. Nothing at runtime can add one.
"""

import hashlib
from collections import defaultdict
from dataclasses import dataclass
from functools import cache
from urllib.parse import urlsplit

from app.registry import HOLDS, _domain, _read, bundled_catalog

GROUPS = {
    "filed": (
        "Registered data brokers",
        "Privacy contact filed by the broker with the California regulator.",
    ),
    "corroborated": (
        "Corroborated brokers",
        "Privacy mailbox on the broker's own domain, listed by two independent directories.",
    ),
    "listed": (
        "Extended reach",
        "Privacy mailbox on the broker's own domain, listed by one directory.",
    ),
    "europe": (
        "European brokers",
        "Brokers operating mainly in Europe. Most useful if you live or lived there.",
    ),
}
# Europe stays a choice: most households would share details there for little gain.
DEFAULT_GROUPS = ("filed", "corroborated", "listed")
PEOPLE = ("People Search Site", "Phone Directory", "Background Checks", "Profile Data Broker")
RANK = {name: rank for rank, name in enumerate(PEOPLE)}


@dataclass(frozen=True)
class Route:
    id: str
    mailbox: str
    group: str
    brokers: tuple[str, ...]
    names: tuple[str, ...]
    rank: int
    filings: tuple[int, ...] = ()

    def covers_target(self, site: str, group: set[str]) -> bool:
        """Scope compatibility only. A contact is not evidence of equivalent action."""
        return site in self.brokers and group.issuperset(self.brokers)


def _related(mailbox: str, domains: list[str]) -> bool:
    host = mailbox.rpartition("@")[2]
    return any(host == d or host.endswith("." + d) or d.endswith("." + host) for d in domains)


def _mailboxes(record: dict) -> dict[str, set[str]]:
    found = defaultdict(set)
    for claim in record["claims"]:
        source = claim["source"].partition(":")[0]
        # Local overlays and historical rows never become a recipient.
        if claim.get("role") and source in ("optery", "delistd"):
            found[claim["role"].strip().lower()].add(source)
    return found


@cache
def book() -> dict[str, Route]:
    """One entry per mailbox, so a shared controller gets a single request."""
    filed = defaultdict(list)
    for row in _read("ca-contacts.jsonl"):
        filed[row["host"]].append(row)
    entries = {}

    def add(mailbox, group, record, filing=None):
        entry = entries.setdefault(mailbox, {"group": group, "brokers": {}, "filings": set()})
        order = list(GROUPS)
        if order.index(group) < order.index(entry["group"]):
            entry["group"] = group
        entry["brokers"][record["id"]] = record
        if filing:
            entry["filings"].add(filing)

    for record in bundled_catalog():
        if record["id"].startswith("local-") or record["id"] in HOLDS:
            continue
        official = [row for host in record["domains"] for row in filed.get(host, ())]
        if official:
            for row in official:
                add(row["mailbox"], "filed", record, row["filing"])
            continue
        options = {
            mailbox: sources
            for mailbox, sources in _mailboxes(record).items()
            if _related(mailbox, record["domains"])
        }
        if not options:
            continue
        # Sorted so equal evidence always selects the same mailbox.
        mailbox = max(sorted(options), key=lambda m: (len(options[m]), m.startswith("privacy@")))
        if any(claim.get("region") == "eu" for claim in record["claims"]):
            group = "europe"
        else:
            group = "corroborated" if len(options[mailbox]) > 1 else "listed"
        add(mailbox, group, record)

    result = {}
    for mailbox, entry in entries.items():
        records = sorted(entry["brokers"].values(), key=lambda r: (r["name"].casefold(), r["id"]))
        key = "m-" + hashlib.sha256(mailbox.encode()).hexdigest()[:20]
        result[key] = Route(
            id=key,
            mailbox=mailbox,
            group=entry["group"],
            brokers=tuple(r["id"] for r in records),
            names=tuple(dict.fromkeys(r["name"] for r in records)),
            rank=min(RANK.get(r["category"], len(RANK)) for r in records),
            filings=tuple(sorted(entry["filings"])),
        )
    return result


def _consumer_link(record: dict) -> str | None:
    for source in ("delistd", "optery"):
        for claim in record["claims"]:
            url = claim.get("route")
            if url and claim["source"].startswith(source + ":") and _safe(url):
                return url
    return None


def _safe(url: str) -> bool:
    parts = urlsplit(url)
    return parts.scheme == "https" and bool(_domain(url)) and not parts.username


@cache
def guided() -> tuple[dict, ...]:
    """Sites that need a person: ranked first, then people-search sites with no mail route."""
    records = {r["id"]: r for r in bundled_catalog()}
    mailed = {bid for route in book().values() for bid in route.brokers}
    # Published ownership change. Retain the catalog identity but quarantine the route.
    sites, seen = [], set(HOLDS)
    for row in _read("guided.json"):
        if row["id"] in seen:
            continue
        if not _safe(row["url"]):
            raise ValueError("Unsupported guided link")
        if row["id"] == "intelius":
            # The historical guide overstates shared coverage. The public
            # first page establishes only a sign-in, with no brand receipts.
            row = dict(
                row,
                note="The PeopleConnect email starts sign-in. Verify suppression for each listing and brand separately.",
            )
        covers = [records[bid]["name"] for bid in row["covers"]]
        sites.append(
            {**row, "name": records[row["id"]]["name"], "covers_names": covers, "priority": True}
        )
        seen.update((row["id"], *row["covers"]))
    for record in sorted(
        records.values(), key=lambda r: (RANK.get(r["category"], 9), r["name"].casefold())
    ):
        url = _consumer_link(record)
        if record["id"] in seen | mailed or record["category"] not in PEOPLE or not url:
            continue
        if any(claim.get("region") == "eu" for claim in record["claims"]):
            continue
        sites.append(
            {
                "id": record["id"],
                "name": record["name"],
                "url": url,
                "covers": [],
                "covers_names": [],
                "minutes": 5,
                "note": "",
                "priority": False,
                "requirements": [],
                "dark_patterns": [
                    "Skip paid reports and subscriptions. Stop if asked for payment."
                ],
            }
        )
    return tuple(sites)


def summary() -> dict:
    rows = book().values()
    return {
        "routes": {group: sum(r.group == group for r in rows) for group in GROUPS},
        "brokers_by_mail": len({bid for r in rows for bid in r.brokers}),
        "guided_priority": sum(site["priority"] for site in guided()),
        "guided_sites": len(guided()),
        "brokers_guided": len({b for s in guided() for b in (s["id"], *s["covers"])}),
        "brokers_reachable": len(
            {bid for r in rows for bid in r.brokers}
            | {b for s in guided() for b in (s["id"], *s["covers"])}
        ),
    }


if __name__ == "__main__":
    import json

    print(json.dumps(summary(), indent=2))
