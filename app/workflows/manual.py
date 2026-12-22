"""Owner-reported observations. This module never visits submitted URLs."""

from urllib.parse import urlsplit

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy.orm import Session

from app.matching import Match, match
from app.workflows.references import display_reference
from app.workflows.store import File, by_broker

# Suppression can take days to show. After this a sighting contradicts the broker's claim.
CLAIM_DAYS = 7


class Observation(BaseModel):
    model_config = ConfigDict(
        strict=True, str_max_length=400, extra="forbid", str_strip_whitespace=True
    )
    url: str = Field(default="", max_length=1024)
    name: str = ""
    email: str = ""
    phone: str = ""
    address: str = ""
    city: str = ""
    state: str = ""
    birth_year: str = Field(default="", pattern=r"^(?:[0-9]{4})?$")
    year: int | None = Field(default=None, ge=1800, le=2200)


def _source(url: str, domains: list[str]) -> str:
    try:
        normalized = display_reference(url)
    except ValueError:
        normalized = ""
    host = urlsplit(normalized).hostname
    if not host or not any(host in {domain, "www." + domain} for domain in domains):
        raise HTTPException(
            422, "Use a cataloged HTTPS listing without query parameters or fragments"
        )
    return normalized


def log_observation(
    db: Session,
    profile_id: str,
    catalog_entry: dict,
    fields: list[dict],
    observation: dict,
    at: int,
    policy_version: int,
) -> File:
    try:
        row = Observation.model_validate(observation)
    except ValidationError:
        raise HTTPException(422, "Check the observation fields") from None
    if not row.name and not row.url:
        raise HTTPException(422, "Enter a listing URL or a name")
    if row.url:
        row.url = _source(row.url, catalog_entry.get("domains", []))
    candidate = row.model_dump(exclude={"url"})
    result = match(fields, candidate) if row.name else Match("possible", 0, (), ())
    if result.status == "rejected":
        raise HTTPException(
            422, "Identifiers conflict or lack discovery consent. No observation stored"
        )
    file = by_broker(db, profile_id, catalog_entry["id"], at)
    c, d = file.case, file.data
    if c.exposure in {"confirmed", "reappeared"} and result.status != "confirmed":
        raise HTTPException(409, "Review the additional listing separately before adding it")
    if c.exposure not in {"confirmed", "reappeared"} and result.status == "confirmed":
        # An unrelated prior URL cannot inherit another listing's strong match.
        d["urls"] = []
    # Use observation times per listing. A new URL must not refresh an older one.
    dates = {url: d.get("observed_urls", {}).get(url, 0) for url in d["urls"]}
    allowed = {f["reference"] for f in fields if f.get("discover") and "reference" in f}
    observations = {
        url: {ref: stamp for ref, stamp in entries.items() if ref in allowed}
        for url, entries in d.get("observed_fields", {}).items()
        if not url or url in dates
    }
    known = observations.get(row.url, {})
    added = sorted({kind for kind, ref in result.references if ref not in known})
    changed = (
        result.status == "confirmed"
        and c.exposure in {"confirmed", "reappeared"}
        # A legacy URL without matched field IDs needs one baseline observation.
        and bool((row.url and row.url not in dates) or (row.url in observations and added))
    )
    # The mark outlives the check window, profile edits and evidence retention.
    returned = result.status == "confirmed" and "cleared" in d
    outlived = (
        result.status == "confirmed"
        and c.progress == "completed"
        and at - d.setdefault("claimed", at) >= CLAIM_DAYS * 86400
    )
    if row.url and row.url not in d["urls"] and len(d["urls"]) >= 20:
        raise HTTPException(409, "Listing limit reached")
    if row.url:
        dates[row.url] = at
        d["urls"] = sorted(dates)
    d["observed_urls"] = dates
    if result.status == "confirmed":
        observations[row.url] = {**known, **{ref: at for _, ref in result.references}}
        d["observed_fields"] = observations
    # A sighting after two owner checks is a reported return, never an independent removal.
    d.pop("checks", None)
    d.pop("assessment", None)
    d.pop("observation_policy", None)
    if row.url and result.status == "confirmed":
        d["observation_policy"] = policy_version
    if returned:
        d.pop("cleared")
    c.health = "healthy"
    c.exposure = "reappeared" if returned or c.exposure == "reappeared" else result.status
    if (returned or changed or outlived) and c.progress == "completed":
        c.progress = "manual"
        d.pop("claimed", None)
    # A repeat observation must not erase an existing request or broker claim.
    if c.progress not in {"submitted", "completed", "drafted"}:
        c.progress = "manual" if result.status == "confirmed" else "review"
    c.verification = "limited"
    d.update(
        score=result.score,
        signals=list(result.signals),
        source="owner",
        last_valid_at=at,
        limitation="Self-reported observation. Independent verification is unavailable.",
    )
    file.save(
        db,
        "owner_reappeared" if returned else "owner_observation",
        at,
        method="manual",
        urls=[row.url] if row.url else [],
        score=result.score,
        signals=list(result.signals),
    )
    from app.operations import task

    if returned:
        task(db, profile_id, "returned", c.broker_id, c.id, due=at)
    elif changed:
        file.save(db, "additional_exposure", at, signals=added, method="manual")
        task(db, profile_id, "additional_exposure", c.broker_id, c.id, due=at)
    elif outlived:
        file.save(db, "still_listed", at, method="manual")
        task(db, profile_id, "still_listed", c.broker_id, c.id, due=at)
    return file


def handoff(db: Session, profile_id: str, broker_id: str, at: int) -> File:
    file = by_broker(db, profile_id, broker_id, at)
    if not file.case.sequence:
        file.case.progress = "manual"
        file.case.verification = "limited"
        file.data.update(
            source="owner", limitation="Manual review needed. No live discovery adapter."
        )
        file.save(db, "manual_review_requested", at)
    return file
