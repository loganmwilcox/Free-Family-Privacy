"""Compare reviewed public health facts offline. No URL or code is evaluated."""

import argparse
import json
from datetime import date
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

ID = Annotated[str, Field(pattern=r"^[a-z0-9-]{1,64}$")]
Fingerprint = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class Reading(BaseModel):
    """Fingerprints of independently normalized public facts, never personal data."""

    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)
    site: ID
    on: date
    state: Literal["available", "network_error", "restricted", "provider_down"]
    source: Fingerprint
    destination: Fingerprint | None = None
    redirect: Fingerprint | None = None
    recipient: Fingerprint | None = None
    mx: Fingerprint | None = None
    controls: Fingerprint | None = None
    agreement: Fingerprint | None = None
    advisory: Fingerprint | None = None
    receipt: Fingerprint | None = None

    @model_validator(mode="after")
    def complete(self):
        if self.state == "available" and not self.destination:
            raise ValueError("Missing public destination")
        return self


class Snapshot(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)
    rows: list[Reading] = Field(min_length=1, max_length=3000)

    def index(self):
        items = {r.site: r for r in self.rows}
        if len(items) != len(self.rows):
            raise ValueError("Ambiguous snapshot")
        return items


def compare(earlier, later):
    left, right = earlier.index(), later.index()
    result = []
    for key in sorted(left.keys() | right.keys()):
        before, after = left.get(key), right.get(key)
        if not before:
            fields, reason = ["new"], "review"
        elif not after or after.on < before.on or after.state != "available":
            # An error cannot establish that any controls or mailboxes were removed.
            fields = ["missing" if not after else "stale" if after.on < before.on else after.state]
            reason = "inconclusive"
        else:
            fields = sorted(
                k
                for k in Reading.model_fields
                if k not in {"site", "source", "on", "advisory"}
                and getattr(before, k) != getattr(after, k)
            )
            if not fields:
                continue
            reason = "quarantine" if set(fields) - {"state"} else "recovered"
        result.append(
            dict(
                site=key,
                reason=reason,
                fields=fields,
                before=before.source if before else None,
                after=after.source if after else None,
            )
        )
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("previous", type=Path)
    parser.add_argument("current", type=Path)
    options = parser.parse_args()
    try:
        snapshots = []
        for path in (options.previous, options.current):
            with path.open("rb") as stream:
                raw = stream.read(4_000_001)
            if len(raw) > 4_000_000:
                raise ValueError
            snapshots.append(Snapshot.model_validate_json(raw))
        changes = compare(*snapshots)
    except (OSError, ValueError):
        parser.error("Expected bounded, unique, dated public snapshots.")
    print(json.dumps({"changes": changes}, indent=2))


if __name__ == "__main__":
    main()
