"""Read-only broker intelligence. Catalog claims can never authorize workflows.

Directory observations have their own provenance. The registry does no network
I/O and imports no executable instructions, selectors or verified capabilities.
"""

import argparse
import csv
import hashlib
import io
import json
import re
import unicodedata
from collections import Counter, defaultdict
from copy import deepcopy
from functools import cache, lru_cache
from pathlib import Path
from urllib.parse import urlsplit

DATA = Path(__file__).with_name("catalog")
# Review dataset changes and provenance before repinning. See catalog/README.md.
PINS = {
    "company.jsonl": "6c4dc6d1e8e4d1829df84008fcc3e3b1b0b30a323e7a1258a1256ea8e127c6ce",
    "ca-contacts.jsonl": "512f0465961ddef44ce0843748ec64cc7e06d7bfb620cc6224e21de5b26fab74",
    "ca-registrants.jsonl": "885cb044f754169a5fc68c6d2c52fa1e00f1994217d5b4115e4d345e7e2577f8",
    "ca-registrations.jsonl": "eddab820a229a42d243853330c59c7776c46b98bf9e6d2e7249d54035c137937",
    "delistd.jsonl": "2b6600b8f9fffab5c44a854f156dc674c32a7b8845ac329cdfceeddf3d3d5182",
    "guided.json": "175cc3e16ccb11d8b048cdf15ae6596bcb5b42176c5a9736631b9cf2292c744f",
    "optery-changes.jsonl": "2f7fd75cf02952c01e16c177c0a2454c33cab4671fb1e440a12cd8aef0b18c5b",
    "optery-reconciliation.jsonl": "7f660713470559018e83b99647c5a027f130696acd3cc1f71108c621de691617",
    "optery.jsonl": "72187ba345e424f831e0afd7d95617c1328acbf82e88153e76fcd24fe89d8e4a",
    "pilots.json": "aea6010bcc5f6032a67cf67589d8f686a4cdbd6c9e15cf86f68b6135dc656874",
    "reviews.json": "f7434f0fdc886092df421492b1fe418f0e2d8da0b41f371c34e070df42eed9d3",
}
CATEGORIES = {
    "marketing": "Marketing",
    "people-search": "People Search Site",
    "background-check": "Background Checks",
    "financial-b2b": "Finance / B2B",
    "data-intermediary": "Data Intermediary",
    "ai-provider": "AI Provider",
    "device-id-only": "Device Identifiers",
    "requires-id": "ID Verification",
}
# Only reviewed aliases with an independently corroborated filing.
CURATED = {
    "delistd:zoominfo-technologies-llc": "zoominfo",
    "delistd:mobilemonkey-inc": "customers-ai",
    "delistd:lightcast-llc": "lightcast",
}
HOLDS = {
    "radaris": "An archived court transfer notice indicates changed control. Do not disclose information."
}
CAPABILITIES = (
    "cataloged",
    "researched",
    "contact_validated",
    "discoverable",
    "removal_supported",
    "automated",
    "assisted",
    "agent_assisted",
    "verifiable",
    "broker_confirmation_only",
    "tested",
    "unsupported",
    "retired",
)
# Keep local evidence and restrictions separate from live integration flags.
EVIDENCE = ("local_discovery", "synthetic_tested", "restricted", "unavailable")


def _read(path: str) -> list[dict]:
    data = (DATA / path).read_bytes()
    if hashlib.sha256(data).hexdigest() != PINS[path]:
        raise ValueError("Catalog checksum mismatch. Inspect the source before updating.")
    if path.endswith(".jsonl"):
        return [json.loads(line) for line in data.splitlines()]
    return json.loads(data)


def _key(value: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFC", value).casefold() if c.isalnum())


def _brand(name: str) -> str:
    # Use ONLY in combination with an identical domain, never for name lookup.
    return _key(re.sub(r"(?i)\b(incorporated|llc|ltd|inc|corp|corporation)\.?$", "", name))


def _domain(value: str) -> str:
    """Inert website metadata only. Never use this as an egress allowlist."""
    if not value or len(value) > 2048 or re.search(r"[\s\\\x00-\x1f<>]", value):
        return ""
    try:
        parsed = urlsplit(value if "://" in value else "https://" + value)
        if parsed.scheme not in {"http", "https"} or "@" in parsed.netloc or ":" in parsed.netloc:
            return ""
        host = (parsed.hostname or "").removesuffix(".").removeprefix("www.")
    except ValueError:
        return ""
    labels = host.split(".")
    if len(labels) < 2 or len(host) > 253 or not re.fullmatch("[a-z]{2,63}", labels[-1]):
        return ""
    if labels[-1] in {
        "local",
        "localdomain",
        "internal",
        "localhost",
        "lan",
        "home",
        "arpa",
        "onion",
    }:
        return ""
    return (
        host
        if all(re.fullmatch("[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label) for label in labels)
        else ""
    )


def _new(identifier: str, row: dict) -> dict:
    domain = row.get("domain")
    return {
        "id": identifier,
        "name": row["name"],
        "domains": [domain] if domain else [],
        "aliases": [],
        "tier": row.get("tier", "Additional"),
        "category": CATEGORIES.get(row.get("category"), row.get("category", "Unclassified")),
        "parent": row.get("parent"),
        "sources": [],
        "claims": [],
        "opt_out_url": None,
        "instructions": None,
        "related": [],
        "conflicts": [],
        "health": "unverified" if domain else "unsupported",
        "contact_status": "quarantined",
        "lead": row.get("lead"),
        "confidence": "directory_only",
        **dict.fromkeys((*CAPABILITIES, *EVIDENCE), False),
        "cataloged": True,
        "unsupported": True,
    }


def _add_claim(record: dict, source: str, row: dict) -> None:
    record["sources"].append(source)
    record["claims"].append({"source": source, **row})
    if row.get("route") and not source.startswith(("inventory:", "historical:")):
        record["opt_out_url"] = row["route"]
    for field in ("route", "role"):
        if len({c[field] for c in record["claims"] if c.get(field)}) > 1:
            if field not in record["conflicts"]:
                record["conflicts"].append(field)
            if field == "route":
                record["opt_out_url"] = None
    if row["name"] != record["name"] and row["name"] not in record["aliases"]:
        record["aliases"].append(row["name"])
    if row.get("tier") and row["tier"] != record["tier"] and "tier" not in record["conflicts"]:
        record["conflicts"].append("tier")
    if not record["parent"]:
        record["parent"] = row.get("parent")


def _filings(records: dict):
    # Exact public website overlaps, independent of contact validity. A brand
    # can be filed under multiple entities. A filing can list many websites.
    hosts = defaultdict(set)
    by_filing = defaultdict(set)
    for item in [*_read("ca-registrations.jsonl"), *_read("ca-contacts.jsonl")]:
        hosts[item["host"]].add(item["filing"])
        by_filing[item["filing"]].add(item["host"])
    for record in records.values():
        domains = set(record["domains"])
        filings = {f for d in domains for f in hosts.get(d, ())}
        if filings:
            record["registry_filings"] = sorted(filings)
            record["cofiled_hosts"] = sorted({h for f in filings for h in by_filing[f]} - domains)
            if len(filings) > 1:
                record["conflicts"].append("multiple_filings")


def _research(records: dict, pilots: dict):
    from app.workflows.assisted import ADAPTERS

    # A product can accept an offline export without permitting any site access.
    # Only reviewed IDs are eligible. Overlays cannot register new adapters.
    for bid, adapter in ADAPTERS.items():
        record = records[bid]
        record["restricted"] = adapter.health == "restricted"
        record["unavailable"] = bid in HOLDS or adapter.health == "changed"
        record["local_discovery"] = (
            adapter.health in {"needs_review", "archived_form"}
            and bid not in HOLDS
            and record["category"] == "People Search Site"
            and len(record["domains"]) == 1
        )
        record["synthetic_tested"] = record["local_discovery"]
        record["adapter_reviewed_on"] = adapter.reviewed_on

    for item in [*pilots.values(), *_read("reviews.json")]:
        record = records[item["id"]]
        if item.get("filing"):
            record["sources"].append(f"cppa-2026:{item['filing']}")
        record.update(
            instructions=item["instructions"],
            mechanism=item["mechanism"],
            checkpoint=item["checkpoint"],
            limitation=item["limitation"],
            parent=item.get("parent", record["parent"]),
            researched=True,
            method=item["method"],
            confidence="secondary_review",
            reviewed_on="2026-12-21",
            automation_prohibition_reported=item.get("automation_prohibition_reported", False),
            pilot="spec" not in item,
            spec_reference=item.get("spec"),
        )

    for bid, reason in HOLDS.items():
        records[bid].update(
            health="changed",
            instructions=reason,
            method="hold",
            mechanism="On hold until current control is established",
            checkpoint=reason,
            limitation="Requalify the current controller.",
            opt_out_url=None,
        )

    # These are research links, not evidence of a shared database or authority
    # to act for multiple brands. No transitive expansion of scope.
    for relation, ids in [
        ("same_filing", ["intelius", "ussearch"]),
        ("same_filing", ["beenverified", "peoplelooker", "peoplesmart"]),
        ("same_filing", ["spokeo", "thatsthem"]),
        ("same_filing", ["fastpeoplesearch", "usphonebook"]),
        ("possible_shared_route", ["whitepages", "411-com"]),
        ("possible_shared_route", ["intelius", "truthfinder", "instantcheckmate", "ussearch"]),
    ]:
        for broker_id in ids:
            record = records[broker_id]
            siblings = [i for i in ids if i != broker_id]
            record[relation] = siblings
            record["related"] = sorted(set(record["related"] + siblings))


class _Index:
    """Built once from pinned public files. Never exposed directly to callers."""

    def __init__(self):
        self.records = {}
        self.names = defaultdict(set)
        self.domains = defaultdict(set)
        self.brands = defaultdict(set)

    def add(self, record: dict):
        broker_id = record["id"]
        if broker_id in self.records:
            raise ValueError("Duplicate catalog ID")
        self.records[broker_id] = record
        for name in (record["name"], *record["aliases"]):
            self.names[_key(name)].add(broker_id)
            for domain in record["domains"]:
                self.domains[domain].add(broker_id)
                self.brands[_brand(name), domain].add(broker_id)

    def match(self, name: str, domain: str | None = None) -> str | None:
        key = _key(name)
        if domain:
            host = _domain(domain)
            if not host:
                return None
            options = self.domains.get(host, set())
            if name:
                options = options.intersection(self.names.get(key, set()))
        else:
            options = self.names.get(key, set()) if key else set()
        return next(iter(options)) if len(options) == 1 else None


@cache
def _bundled() -> _Index:
    pilots = {r["source"]: r for r in _read("pilots.json")}
    optery = _Index()
    for row in _read("optery.jsonl"):
        source = "optery:" + row["id"]
        identifier = pilots.get(source, {}).get("id", "optery-" + row["id"])
        record = _new(identifier, row)
        _add_claim(record, source, row)
        optery.add(record)
    records = optery.records
    for row in _read("optery-reconciliation.jsonl"):
        source = "reconstruction:" + row["id"]
        if "override" in row:
            record = records[row["override"]]
            if record["domains"] != [row["domain"]] or record["name"] != row["name"]:
                raise ValueError("Tier correction no longer matches the directory")
            _add_claim(record, source, row)
            record["tier"] = row["tier"]
        else:
            record = _new(row["id"], row)
            _add_claim(record, source, row)
            record["lead"] = "policy_review"
            optery.add(record)
    for broker, filing in (
        ("customers-ai", 1861),
        ("lightcast", 1259),
        ("demandscience", 1253),
        ("leadfeeder", 1528),
        ("leadfeeder", 1529),
    ):
        records[broker]["sources"].append(f"cppa-2026:{filing}")
    for row in _read("delistd.jsonl"):
        source = "delistd:" + row["id"]
        options = optery.brands.get((_brand(row["name"]), row["domain"]), set())
        exact = optery.match(row["name"], row["domain"]) if row["domain"] else None
        match = CURATED.get(source) or exact or (next(iter(options)) if len(options) == 1 else None)
        if match and row["domain"] not in records[match]["domains"]:
            raise ValueError("Catalog alias domain changed")
        if match:
            record = records[match]
        else:
            identifier = pilots.get(source, {}).get("id", "delistd-" + row["id"])
            record = records[identifier] = _new(identifier, row)
        _add_claim(record, source, row)
    for change in _read("optery-changes.jsonl"):
        if change["id"] in {"21233", "21240"} and change["change"] == "missing":
            row = change["row"]
            identifier = "clustrmaps" if row["id"] == "21233" else "radaris"
            if identifier not in records:
                records[identifier] = _new(identifier, {**row, "tier": "Historical"})
            _add_claim(records[identifier], "historical:" + row["id"], row)
    records["clustrmaps"]["lead"] = "historical_only"
    # Registered data brokers that neither upstream directory lists.
    for row in _read("ca-registrants.jsonl"):
        records[row["id"]] = _new(row["id"], row)
        _add_claim(records[row["id"]], row["id"].replace("cppa-", "cppa-2026:"), row)
    # Independent public company facts stay out of licensed directory projections.
    identities = _index(records)
    for row in _read("company.jsonl"):
        if identities.names.get(_key(row["name"])) or identities.domains.get(row["domain"]):
            raise ValueError("Reconcile company identity before importing")
        record = _new(row["id"], row)
        _add_claim(record, "company:" + row["id"], row)
        record.update(
            instructions=row["instructions"],
            reviewed_on=row["reviewed_on"],
            confidence="published_policy",
        )
        identities.add(record)
        records[row["id"]] = record
    _filings(records)
    _research(records, pilots)
    return _index(records)


def _index(records: dict) -> _Index:
    index = _Index()
    for record in sorted(
        records.values(), key=lambda r: (not r.get("pilot"), r["name"].casefold(), r["id"])
    ):
        index.add(record)
    for record in index.records.values():
        for domain in record["domains"]:
            if len(index.domains[domain]) > 1 and "shared_domain" not in record["conflicts"]:
                record["conflicts"].append("shared_domain")
        if (
            len(index.names[_key(record["name"])]) > 1
            and "ambiguous_name" not in record["conflicts"]
        ):
            record["conflicts"].append("ambiguous_name")
    return index


def _with_inventory(path: Path) -> _Index:
    if not path.is_file():
        raise ValueError("Expected a regular CSV file")
    with path.open("rb") as stream:
        overlay = import_csv(stream.read(MAX_BYTES + 1))
    records = deepcopy(_bundled().records)
    records.update((row["id"], row) for row in overlay)
    return _index(records)


@lru_cache(maxsize=2)
def _configured(filename: str) -> _Index:
    # Freeze on first access. Operators must review and restart to replace the file.
    path = Path(filename)
    return _with_inventory(path) if filename and path.exists() else _bundled()


def _catalog() -> _Index:
    from app.config import settings

    return _configured(settings.catalog_file)


def bundled_catalog() -> list[dict]:
    """Only checksummed release data. Never parse an operator's private CSV here."""
    return deepcopy(list(_bundled().records.values()))


def load_catalog() -> list[dict]:
    return deepcopy(list(_catalog().records.values()))


def get_broker(broker_id: str) -> dict | None:
    return deepcopy(_catalog().records.get(broker_id))


def pilot(broker_id: str) -> dict | None:
    record = get_broker(broker_id)
    return record if record and record.get("pilot") else None


def reconcile(name: str, domain: str | None = None) -> str | None:
    """Ambiguity or a supplied domain that disagrees with the name fails closed."""
    return _catalog().match(name, domain)


def coverage(records: list[dict]) -> dict:
    return {
        "capabilities": {
            key: sum(bool(r.get(key)) for r in records) for key in (*CAPABILITIES, *EVIDENCE)
        },
        "tiers": dict(Counter(r["tier"] for r in records)),
        "registry_host_matches": sum(bool(r.get("registry_filings")) for r in records),
        "standard_leads": dict(
            Counter(
                r["lead"]
                for r in records
                if r["tier"] in {"Core", "Extended", "Ultimate", "Expanded Reach"} and r.get("lead")
            )
        ),
        "categories": dict(Counter(r["category"] for r in records)),
        "conflicts": dict(Counter(c for r in records for c in r["conflicts"])),
        "sources": dict(Counter(s.partition(":")[0] for r in records for s in r["sources"])),
    }


MAX_BYTES = 4 * 1024 * 1024
MAX_ROWS = 5000
_FIELDS = {
    "name": (
        "brokername",
        "databrokername",
        "broker",
        "databroker",
        "title",
        "name",
        "company",
        "facilityname",
        "target",
    ),
    "domain": (
        "domain",
        "brokerdomain",
        "primarydomain",
        "website",
        "websiteurl",
        "brokerwebsite",
        "databrokerprimarywebsite",
        "siteurl",
        "url",
    ),
    "category": ("category", "categoryhint", "brokertype", "classification", "type"),
    "tier": (
        "workinggroup",
        "opterysupporttier",
        "opterytier",
        "supporttier",
        "tier",
        "coveragegroup",
        "plan",
    ),
    "expanded": ("isexpandedreach", "expandedreach", "expanded"),
    "wave": ("wave",),
    "route": ("listedurl", "optouturl", "optoutpage", "optoutlink", "optoutwebsite", "removalurl"),
}

_TIERS = {
    "core": "Core",
    "extended": "Extended",
    "ultimate": "Ultimate",
    "expandedreach": "Expanded Reach",
    "customremovals": "Custom Removals",
    "custom": "Custom Removals",
    "customremoval": "Custom Removals",
}


def _text(value: str) -> str:
    # These labels may also be exported to spreadsheets. Strip no internal
    # controls and never echo offending cells, even on parse failures.
    value = value.strip()
    if (
        len(value) > 180
        or re.search(r"(?<!\d)(?:\d{3}[ -]?\d{2}[ -]?\d{4}|(?:\d[ -]?){13,19})(?!\d)", value)
        or value.startswith(("=", "@", "-", "+"))
        or any(c in "<>@{}" or unicodedata.category(c).startswith("C") for c in value)
    ):
        raise ValueError("Unsafe catalog label")
    return value


def _normalize(row: dict[str, str]) -> dict:
    name = _text(row["name"])
    if not _key(name):
        raise ValueError("A broker name is required")
    domain = _domain(row["domain"])
    if row["domain"] and not domain:
        raise ValueError("Invalid broker domain")
    expanded = _key(row["expanded"]) in {"yes", "y", "1", "true", "expandedreach"}
    tier = "Expanded Reach" if expanded else _TIERS.get(_key(row["tier"]))
    result = {"name": name, "domain": domain}
    if tier:
        result["tier"] = tier
    if row["wave"] in {"0", "1", "2", "3", "4"}:
        result["wave"] = int(row["wave"])
    if row["category"]:
        result["category"] = _text(row["category"])
    # Retain only inert HTTPS candidates. Never accept arbitrary contact
    # addresses, free-form instructions, or capability assertions from CSV.
    route = row["route"]
    if route:
        if _domain(route) and re.fullmatch(r"https://[A-Za-z0-9.-]+(?:/[A-Za-z0-9_./-]*)?", route):
            result["route"] = route
        else:
            result["route_omitted"] = True
    return result


def _rows(data: bytes):
    if not data or len(data) > MAX_BYTES or b"\0" in data:
        raise ValueError("Broker inventory must be UTF-8 CSV up to 4 MiB")
    try:
        reader = csv.reader(io.StringIO(data.decode("utf-8-sig"), newline=""), strict=True)
        headers = [_key(c) for c in next(reader, [])]
        if not 1 <= len(headers) <= 96 or len(headers) != len(set(headers)):
            raise ValueError("Invalid broker inventory header")
        if set(headers).intersection(
            {
                "firstname",
                "lastname",
                "dateofbirth",
                "ssn",
                "subject",
                "profileurl",
                "listingurl",
                "exposure",
                "household",
                "residence",
                "birthyear",
                "phonenumber",
                "address",
                "removaldate",
            }
        ):
            raise ValueError("Use the private report importer for identity or listing data")
        mapping = {
            key: next((headers.index(h) for h in aliases if h in headers), None)
            for key, aliases in _FIELDS.items()
        }
        if mapping["name"] is None:
            raise ValueError("Add a broker name column")
        for idx, cells in enumerate(reader, 1):
            if idx > MAX_ROWS:
                raise ValueError("Too many inventory rows")
            if not cells:
                continue
            if len(cells) != len(headers):
                raise ValueError("Unexpected column count")
            yield (
                idx,
                _normalize(
                    {key: cells[i].strip() if i is not None else "" for key, i in mapping.items()}
                ),
            )
    except (UnicodeDecodeError, csv.Error):
        raise ValueError("Malformed UTF-8 CSV") from None


def import_csv(data: bytes) -> list[dict]:
    """Return a detached overlay of touched IDs. Do not persist personal reports here."""
    digest = hashlib.sha256(data).hexdigest()
    overlay = {}
    catalog = _bundled()
    for row_number, row in _rows(data):
        name, domain = row["name"], row["domain"]
        broker_id = catalog.match(name, domain)
        if broker_id:
            if broker_id not in overlay:
                overlay[broker_id] = deepcopy(catalog.records[broker_id])
        else:
            # Stable across row order, capitalization and www. variants.
            fingerprint = f"{_key(name)}|{domain}".encode()
            broker_id = "local-" + hashlib.sha256(fingerprint).hexdigest()[:24]
            if broker_id not in overlay:
                record = overlay[broker_id] = _new(broker_id, row)
                if catalog.names.get(_key(name)) or (domain and domain in catalog.domains):
                    record["conflicts"].append("possible_duplicate")
        record = overlay[broker_id]
        if len(record["claims"]) >= 64:
            raise ValueError("Too many duplicate catalog rows")
        _add_claim(record, f"inventory:{digest}#{row_number}", row)
    if not overlay:
        raise ValueError("Inventory is empty")
    return sorted(overlay.values(), key=lambda r: r["id"])


def reconciliation_report(records: list[dict]) -> dict:
    """Account for every local CSV row without printing the source cells."""
    rows = []
    touched = set()
    for record in records:
        for claim in record["claims"]:
            if claim["source"].startswith("inventory:"):
                rows.append((record, claim))
                touched.add(record["id"])
    additions = sum(broker_id.startswith("local-") for broker_id in touched)
    return {
        "rows": len(rows),
        "unique_ids": len(touched),
        "matched_existing": len(touched) - additions,
        "new_candidates": additions,
        "repeated_ids": len(rows) - len(touched),
        "tier_disagreements": sum(
            claim.get("tier", record["tier"]) != record["tier"] for record, claim in rows
        ),
        "waves": dict(Counter(claim["wave"] for _, claim in rows if "wave" in claim)),
        "omitted_routes": sum(bool(claim.get("route_omitted")) for _, claim in rows),
    }


def route_channels() -> dict[str, set[str]]:
    """Project available handoffs independently of any operational qualification."""
    from app import browser_tasks, routes

    # A shared portal can be a lead for a related brand, but cannot grant a
    # browser action for that brand. Count only the explicitly named targets.
    handoffs = browser_tasks.destinations()
    return {
        "mail_route": {bid for route in routes.book().values() for bid in route.brokers},
        "guided_route": {bid for site in routes.guided() for bid in (site["id"], *site["covers"])},
        "browser_research": {r["broker_id"] for r in handoffs if r["purpose"] == "research"},
        "manual_helper": {r["broker_id"] for r in handoffs if r["purpose"] == "removal"},
    }


def main():
    parser = argparse.ArgumentParser(
        description="Inspect a catalog or reconcile a public broker CSV offline"
    )
    parser.add_argument("inventory", nargs="?", type=Path)
    parser.add_argument(
        "--matrix", action="store_true", help="Include one capability row per catalog ID"
    )
    parser.add_argument(
        "--backlog",
        action="store_true",
        help="Include per-product gaps grouped by exact guided URL",
    )
    args = parser.parse_args()
    catalog = _with_inventory(args.inventory) if args.inventory else _catalog()
    records = list(catalog.records.values())
    result = coverage(records)
    channels = route_channels()
    result["route_channels"] = {
        kind: len(ids.intersection(catalog.records)) for kind, ids in channels.items()
    }
    if result["sources"].get("inventory"):
        result["inventory_reconciliation"] = reconciliation_report(records)
    if args.backlog:
        from app.backlog import inventory

        result["backlog"] = inventory()
    if args.matrix or args.backlog:
        result["notices"] = {
            "optery": {
                "source": "https://github.com/optery/optery-data-brokers-directory",
                "credit": "Copyright © 2025 Optery, Inc.",
                "license": "https://creativecommons.org/licenses/by-nc-sa/4.0/",
                "changes": "Selected fields, normalized names, tiers and candidate reconciliation.",
            },
            "delistd": {
                "source": "https://github.com/drumandbytes/delistd",
                "license": (DATA / "DELISTD-LICENSE.txt").read_text("utf-8"),
            },
            "scope": "Unverified catalog candidates. No permission to contact a broker.",
        }
        fields = (
            "id",
            "name",
            "tier",
            "domains",
            "aliases",
            "parent",
            "same_filing",
            "possible_shared_route",
            "reviewed_on",
            "adapter_reviewed_on",
            *CAPABILITIES,
            *EVIDENCE,
        )
        if args.matrix:
            result["matrix"] = [
                {key: r.get(key) for key in fields}
                | {kind: r["id"] in ids for kind, ids in channels.items()}
                for r in records
            ]
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
