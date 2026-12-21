"""Isolated synthetic directory. This module has no database or HTTP client.

The read side serves fixed fictional directory records. The write side accepts
only reviewed synthetic payloads. Case state never implies a directory result.
"""

import json
import re
from dataclasses import dataclass
from html import escape
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.workflows.recipes import Recipe


class ChangedSite(Exception):
    """A parser, authentication, route or form failure is inconclusive."""


class RestrictedSite(ChangedSite):
    pass


class Listing(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)
    url: str = Field(max_length=120)
    name: str = Field(min_length=2, max_length=100)
    email: str | None = None
    birth_year: str | None = None
    address: str | None = None


class Page(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)
    schema_version: Literal["fixture-v1"]
    source_url: str
    result: Literal["listings", "no_results"]
    entries: list[Listing] = Field(max_length=10)


@dataclass(frozen=True)
class Response:
    url: str
    status: int
    content: str


@dataclass(frozen=True)
class Snapshot:
    entries: tuple[dict, ...]
    original_urls: tuple[str, ...]
    search: str


# This is the fixture site's own source data, never a copy of a household profile.
RECORDS = {
    "avery": {"name": "Avery Bennett", "birth_year": "1985", "email": "avery@example.test"},
    "jordan": {"name": "Jordan Bennett", "birth_year": "1987", "email": "jordan@example.test"},
}


def selected_subject(fields: list[dict]) -> str | None:
    allowed = {
        f["value"].casefold().strip()
        for f in fields
        if f["kind"] == "email" and f.get("discover") is True
    }
    subjects = [subject for subject, row in RECORDS.items() if row["email"] in allowed]
    return subjects[0] if len(subjects) == 1 else None


def _valid_path(rule: Recipe, url: str) -> bool:
    return bool(
        re.fullmatch(r"https://" + re.escape(rule.host) + r"/listing/[ab]-[1-9][0-9]{0,8}", url)
    )


def _rows(rule: Recipe, subject: str, generation: int, visible: bool) -> list[Listing]:
    if not visible or rule.mode == "missing":
        return []
    if rule.mode in {"captcha", "payment", "account"}:
        raise RestrictedSite(rule.mode)
    row = dict(RECORDS[subject], address="100 Example Lane, Testville, TN 37000")
    if rule.mode == "ambiguous":
        row = {"name": row["name"]}
    if rule.mode == "conflict":
        row.update(email="unrelated@example.test", birth_year="1970")
    keys = {"multiple": "ab", "duplicate": "aa"}.get(rule.mode, "a")
    return [Listing(url=f"https://{rule.host}/listing/{k}-{generation}", **row) for k in keys]


def _document(page: Page) -> str:
    # A deliberately strict fixture protocol. A 200 error page cannot pass by
    # including a selector or a phrase such as "no results".
    body = "".join(
        f'<article><h2>{escape(entry.name)}</h2><a href="{escape(entry.url)}">Listing</a></article>'
        for entry in page.entries
    )
    body = body or "<p>No public listing</p>"
    data = page.model_dump_json().replace("<", r"\u003c")
    return (
        '<!doctype html><html lang="en"><title>Test directory</title><main>'
        f'{body}</main><script type="application/json">{data}</script></html>'
    )


def serve(rule: Recipe, subject: str, generation: int, visible: bool, url: str) -> Response:
    rows = _rows(rule, subject, generation, visible)
    if url != f"https://{rule.host}/search":
        if not _valid_path(rule, url):
            raise ChangedSite
        rows = [item for item in rows if item.url == url]
    page = Page(
        schema_version="fixture-v1",
        source_url=url,
        result="listings" if rows else "no_results",
        entries=rows,
    )
    return Response(url, 200, _document(page))


def parse(rule: Recipe, expected: str, page: Response) -> list[Listing]:
    if page.url != expected or page.status != 200 or len(page.content) > 16384:
        raise ChangedSite
    data = page.content.partition('<script type="application/json">')[2].partition("</script>")[0]
    try:
        checked = Page.model_validate_json(data)
    except ValidationError:
        raise ChangedSite from None
    if (
        checked.source_url != expected
        or _document(checked) != page.content
        or bool(checked.entries) != (checked.result == "listings")
    ):
        raise ChangedSite
    search = expected == f"https://{rule.host}/search"
    if not search and not _valid_path(rule, expected):
        raise ChangedSite
    if any(
        not _valid_path(rule, e.url) or (not search and e.url != expected) for e in checked.entries
    ):
        raise ChangedSite
    return checked.entries


def observe(
    rule: Recipe, subject: str, generation: int, visible: bool, original_urls: list[str]
) -> Snapshot:
    """Require a fresh search and check *each* previous listing independently."""
    search = f"https://{rule.host}/search"
    found = {}
    for url in [*original_urls, search]:
        response = serve(rule, subject, generation, visible, url)
        for entry in parse(rule, url, response):
            value = entry.model_dump(exclude_none=True)
            if entry.url in found and found[entry.url] != value:
                raise ChangedSite
            found[entry.url] = value
    return Snapshot(tuple(found.values()), tuple(original_urls), search)


def validate_payload(rule: Recipe, destination: str, fields: dict):
    """Only test addresses, reviewed exact routes and narrowly typed URL lists."""
    if destination != rule.destination or set(fields) != set(rule.required_fields):
        raise ChangedSite
    if fields["email"] not in {r["email"] for r in RECORDS.values()}:
        raise ChangedSite
    if "listing_url" in fields:
        urls = fields["listing_url"].split(", ")
        if not 1 <= len(urls) <= 2 or not all(_valid_path(rule, url) for url in urls):
            raise ChangedSite


def _reviewed_form(rule: Recipe) -> Response:
    """Local fixture website used for both preflight and browser contract tests."""
    inputs = "".join(
        f'<label>{name}<input name="{name}" required></label>' for name in rule.required_fields
    )
    content = (
        '<!doctype html><html lang="en"><title>Directory removal</title>'
        f'<main><h1>Hide public listing</h1><form method="post" action="{rule.destination}">'
        f"{inputs}<button>Request suppression</button></form></main></html>"
    )
    return Response(rule.destination, 200, content)


def form(rule: Recipe) -> Response:
    return _reviewed_form(rule)


def preflight(rule: Recipe, destination: str, fields: dict, response: Response):
    validate_payload(rule, destination, fields)
    if (
        rule.channel != "form"
        or response.url != destination
        or response.status != 200
        or response.content != _reviewed_form(rule).content
    ):
        raise ChangedSite


def simulate(rule: Recipe, destination: str, fields: dict, receipt: str) -> dict:
    """Returns an inert receipt only. There are no network transports."""
    validate_payload(rule, destination, fields)
    if rule.channel == "form":
        preflight(rule, destination, fields, form(rule))
    elif rule.channel != "email":
        raise ChangedSite
    return {
        "id": receipt,
        "recipient": destination,
        "kind": rule.confirmation,
        "message": json.dumps(fields, sort_keys=True),
    }
