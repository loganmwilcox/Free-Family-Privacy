"""Local, closed-world discovery from a single authorized public listing export.

A URL is a private lead for its owner. There is no loader, linked-data resolver,
network client, or route from an import to a submission or verified absence.
"""

import csv
import io
import json
import re
from dataclasses import asdict
from datetime import date
from urllib.parse import urlsplit

from fastapi import HTTPException

from app.matching import match
from app.workflows import assisted, manual

MAX_BYTES = 64 * 1024
MAX_ROWS = 20
VERSION = "public-export-v1"

_FIELDS = {"name", "url", "email", "phone", "address", "city", "state", "birth_year", "year"}
_COLUMNS = {
    "listing_url": "url",
    "full_name": "name",
    "phone_number": "phone",
    "email_address": "email",
    "record_year": "year",
}
_PERSON = {
    "url": "url",
    "name": "name",
    "email": "email",
    "telephone": "phone",
    "address": "address",
    "birthDate": "birth_year",
}
# Avoid saving apparent redirects, challenges and account links as public leads.
_PRIVATE_PATHS = re.compile(
    r"/(?:auth|captcha|confirm|login|oauth|password|redirect|reset|session|token|verify)(?:[-_/]|$)",
    re.I,
)


def _csv(text):
    reader = csv.reader(io.StringIO(text, newline=""), strict=True)
    names = [s.strip().lower().replace(" ", "_") for s in next(reader, [])]
    keys = [_COLUMNS.get(k, k) for k in names]
    columns = set(keys)
    if not {"url", "name"} <= columns <= _FIELDS or len(columns) != len(keys):
        raise ValueError
    rows = []
    for values in reader:
        if len(values) != len(keys) or len(rows) >= MAX_ROWS:
            raise ValueError
        row = dict(zip(keys, values, strict=True))
        if "year" in row:
            if not row["year"]:
                row.pop("year")
            elif re.fullmatch("[0-9]{4}", row["year"]):
                row["year"] = int(row["year"])
            else:
                raise ValueError
        rows.append(row)
    if not rows:  # A header or blank page never proves a negative.
        raise ValueError
    return rows


def _object(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError
    return obj


def _person(item):
    if not isinstance(item, dict) or item.pop("@type", None) != "Person":
        raise ValueError
    if not {"name", "url"} <= item.keys() <= _PERSON.keys():
        raise ValueError
    address = item.get("address")
    row = {_PERSON[key]: value for key, value in item.items()}
    if isinstance(address, dict):
        if (
            address.pop("@type", None) != "PostalAddress"
            or not address
            or not address.keys() <= {"streetAddress", "addressLocality", "addressRegion"}
        ):
            raise ValueError
        row.update(
            address=address.get("streetAddress", ""),
            city=address.get("addressLocality", ""),
            state=address.get("addressRegion", ""),
        )
    return row


def _jsonld(text):
    # Interpret a fixed vocabulary only. Never dereference @context or follow links.
    data = json.loads(text, object_pairs_hook=_object)
    if not isinstance(data, dict) or data.pop("@context", None) != "https://schema.org":
        raise ValueError
    if data.get("@type") == "Person":
        return [_person(data)]
    items = data.get("itemListElement")
    size = data.get("numberOfItems")
    if (
        data.keys() != {"@type", "numberOfItems", "itemListElement"}
        or data["@type"] != "ItemList"
        or not isinstance(items, list)
        or type(size) is not int
        or size != len(items)
        or size > MAX_ROWS
    ):
        raise ValueError
    return [_person(item) for item in items]


def _candidate(row, domains):
    for key, value in row.items():
        if key == "year":
            continue
        if (
            not isinstance(value, str)
            or not value.isprintable()
            or any(c in value for c in "<>\\")
            or value.lstrip().startswith(("=", "@"))
        ):
            raise ValueError
    entry = manual.Observation.model_validate(row)
    entry.url = manual._source(entry.url, domains)
    path = urlsplit(entry.url).path
    if (
        not entry.name
        or not re.fullmatch(r"(?:/[A-Za-z0-9_~-][A-Za-z0-9._~-]*)+/?", path)
        or _PRIVATE_PATHS.search(path)
        or (entry.year and entry.year > date.today().year)
        or (
            entry.birth_year
            and not 1800 <= int(entry.birth_year) <= (entry.year or date.today().year)
        )
        or (entry.email and not re.fullmatch(r"[^@\s,;]+@[^@\s,;]+\.[^@\s,;]+", entry.email))
        or (
            entry.phone
            and (
                not re.fullmatch(r"\+?[0-9.() -]+", entry.phone)
                or not 10 <= len(re.sub(r"\D", "", entry.phone)) <= 15
            )
        )
    ):
        raise ValueError
    return entry


def analyze(file_format: str, text: str, fields: list[dict], broker: dict) -> dict:
    """Return minimized classifications only. Malformed rows invalidate the entire batch."""
    if not broker.get("local_discovery"):
        raise HTTPException(409, "Local listing analysis is unavailable for this product")
    try:
        parser = {"csv": _csv, "jsonld": _jsonld}.get(file_format)
        if not parser or len(text.encode("utf-8")) > MAX_BYTES:
            raise ValueError
        rows = parser(text.removeprefix("\ufeff"))
        seen = {}
        ambiguous = False
        leads = []
        for row in rows:
            candidate = _candidate(row, broker["domains"])
            if candidate.url in seen:
                if candidate != seen[candidate.url]:
                    ambiguous = True
                continue
            seen[candidate.url] = candidate
            result = match(fields, candidate.model_dump(exclude={"url"}))
            if result.status == "confirmed":
                leads.append({"url": candidate.url, "signals": list(result.signals)})
            elif result.conflicts != ("name",):
                # A possible relative or conflicting version makes the batch uncertain.
                ambiguous = True
    except (ValueError, csv.Error, RecursionError, HTTPException):
        return {**asdict(assisted.Result("technical_failure", health="failed")), "candidates": []}

    if not rows:
        result = assisted.Result("empty_export", "limited")
    elif ambiguous or not leads:
        result = assisted.Result("ambiguous", "low")
        leads = []
    else:
        result = assisted.Result("candidate", "high")
    return {**asdict(result), "candidates": leads}
