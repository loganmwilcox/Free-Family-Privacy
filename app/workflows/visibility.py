"""Owner-reported visibility observations are a separate ledger of claims."""

from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, ValidationError
from sqlalchemy.orm import Session

from app.workflows.store import File

SURFACES = {
    "public": "Only public listing visibility can be assessed here.",
    "free_authenticated": "Visibility may differ between accounts. Use only authorized free access.",
    "privacy_portal": "A portal status does not establish deletion.",
    "subscriber": "Subscriber visibility is untested unless separately documented. No purchases.",
    "internal_processing": "Internal processing cannot be independently established from public pages.",
    "sale_sharing": "Sale and sharing restrictions require their own supporting statement.",
    "search_cache": "Cached results may be stale. Check the original source separately.",
}
LIMITATIONS = {
    "restricted": "Access denied. No absence can be inferred.",
    "account_required": "Only use permitted access to your own account.",
    "payment_required": "Visibility remains unknown behind the paywall. Stop before any purchase.",
    "human_required": "Human verification is required. Never upload identity documents here.",
    "claimed_suppressed": "Reported suppression is a claim, without independent verification.",
    "claimed_processing": "The reported processing status has no independent verification.",
    "not_observed": "A negative observation cannot establish deletion.",
}


class Report(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    surface: Literal[
        "public",
        "free_authenticated",
        "privacy_portal",
        "subscriber",
        "internal_processing",
        "sale_sharing",
        "search_cache",
    ]
    result: Literal[
        "observed",
        "not_observed",
        "restricted",
        "account_required",
        "payment_required",
        "human_required",
        "claimed_suppressed",
        "claimed_processing",
        "unknown",
    ]
    method: Literal["owner_check", "broker_statement", "disclosure_report"]


def note(db: Session, file: File, options: dict, at: int):
    try:
        report = Report.model_validate(options)
    except ValidationError:
        raise HTTPException(422, "Choose a supported surface, result and source") from None
    values = report.model_dump()
    file.data.setdefault("visibility", {})[report.surface] = {**values, "at": at}
    file.save(db, "visibility_reported", at, **values)


def summary(file: File) -> list[dict]:
    """Never merge manual observations with independent evidence or dispatch policy."""
    reports = file.data.get("visibility", {})
    result = []
    for surface, limit in SURFACES.items():
        current = reports.get(
            surface, {"surface": surface, "at": None, "result": "unknown", "method": "unchecked"}
        )
        specific = LIMITATIONS.get(current["result"])
        result.append({**current, "limitation": f"{specific} {limit}" if specific else limit})
    return result
