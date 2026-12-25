"""Compare two offline backlog snapshots. Never retrieve, install or open URLs."""

import argparse
import json
from pathlib import Path


def index(report):
    result = {}
    for group in report["backlog"]["destinations"]:
        for p in group["products"]:
            key = p["broker"]
            if key in result:
                raise ValueError("Duplicate product")
            result[key] = dict(p, url=group["url"])
    return result


def compare(before, after):
    """Report changes separately so an unaffected product stays usable."""
    left, right = index(before), index(after)
    changes = []
    for key in sorted(left.keys() | right.keys()):
        old, new = left.get(key, {}), right.get(key, {})
        fields = sorted(
            field for field in old.keys() | new.keys() if old.get(field) != new.get(field)
        )
        if not fields:
            continue
        losses = sorted(set(old.get("steps", [])) - set(new.get("steps", [])))
        if old.get("live_qualified") and not new.get("live_qualified"):
            losses.append("qualified")
        if old.get("active_revision") and not new.get("active_revision"):
            losses.append("active_revision")
        if old.get("inspection") and not new.get("inspection"):
            losses.append("inspection")
        sensitive = {
            "url",
            "route_owner",
            "mail_candidates",
            "scope_candidates",
            "scope_conflicts",
            "checkpoint",
            "revision",
            "inspection",
            "program",
            "approved_fallback",
        }
        substantive = [f for f in fields if f in sensitive and (old.get(f) or new.get(f))]
        changes.append(
            dict(
                broker=key,
                fields=fields,
                lost=losses,
                quarantine=bool(losses or substantive or not new or not old),
            )
        )
    return changes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    args = parser.parse_args()
    try:
        reports = []
        for path in (args.before, args.after):
            with path.open("rb") as stream:
                raw = stream.read(8_000_001)
            if len(raw) > 8_000_000:
                raise ValueError
            reports.append(json.loads(raw))
        changes = compare(*reports)
    except (OSError, KeyError, ValueError, TypeError, RecursionError, AttributeError):
        parser.error("Expected two public backlog snapshots under 8 MB each.")
    print(json.dumps(dict(changes=changes), indent=2))
    if any(c["lost"] for c in changes):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
