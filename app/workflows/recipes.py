"""Reviewed, non-executable workflow definitions. No arbitrary hosts or plugins."""

import hashlib
import json
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Recipe(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    brand: str = Field(pattern=r"^demo-[a-z]{2,24}$")
    label: str = Field(pattern=r"^[A-Za-z ]{2,40}$")
    category: str = "People search"
    controller: str = Field(pattern=r"^[a-z]{2,24}$")
    channel: Literal["form", "email", "manual"] = "form"
    version: str = "1.0"
    mode: Literal[
        "public",
        "duplicate",
        "multiple",
        "ambiguous",
        "captcha",
        "payment",
        "missing",
        "conflict",
        "account",
    ] = "public"
    terms: str = "fixture-voluntary-v1"
    confirmation: Literal["inbox", "written"] = "inbox"
    required_fields: tuple[Literal["email", "listing_url"], ...] = ("email", "listing_url")
    jurisdiction: Literal["voluntary"] = "voluntary"
    # All timing here is intentionally accelerated for the synthetic lab.
    deadline_s: int = Field(default=86400, ge=1)
    cooldown_s: int = Field(default=1, ge=1)
    verification_gap_s: int = Field(default=1, ge=1)
    retries: Literal[0] = 0
    preconditions: tuple[str, ...] = ("consent", "multi_signal_match", "exact_preview")
    steps: tuple[str, ...] = (
        "Review disclosure",
        "Simulate submission",
        "Confirm request",
        "Check original listings and fresh search twice",
    )
    checkpoints: tuple[str, ...] = ("approve", "confirm")
    evidence: tuple[str, ...] = ("matched_signals", "source_urls", "receipt", "paired_checks")
    failures: tuple[str, ...] = ("changed_form", "redirect", "restricted", "unreadable")
    success: Literal["two_separated_paired_checks"] = "two_separated_paired_checks"
    schema_version: Literal["fixture-v1"] = "fixture-v1"

    @model_validator(mode="after")
    def validate_scope(self):
        group = self.brand in ("demo-cove", "demo-drift")
        if self.controller != ("harborworks" if group else self.brand.removeprefix("demo-")):
            raise ValueError("Unreviewed controller relationship")
        if self.required_fields != (("email",) if group else ("email", "listing_url")):
            raise ValueError("Unreviewed field list")
        return self

    @property
    def host(self):
        return self.brand.removeprefix("demo-") + ".test"

    @property
    def destination(self):
        domain = f"{self.controller}.test"
        if self.channel == "email":
            return "mailto:privacy@" + domain
        return f"https://{domain}/suppress"


def _fixture(key: str, label: str, **kwargs) -> Recipe:
    return Recipe(
        brand="demo-" + key, label=label, controller=kwargs.pop("controller", key), **kwargs
    )


_SHARED = {"controller": "harborworks", "required_fields": ("email",)}
SITES = {
    r.brand: r
    for r in (
        _fixture("atlas", "Atlas Search"),
        _fixture(
            "beacon",
            "Beacon Data",
            channel="email",
            confirmation="written",
            category="Data aggregator",
        ),
        _fixture("cove", "Cove Directory", **_SHARED),
        _fixture("drift", "Drift Records", **_SHARED),
        _fixture("elm", "Elm Pages", mode="multiple"),
        _fixture("field", "Field Search", mode="duplicate"),
        _fixture("grove", "Grove Records", category="Public records"),
        _fixture("harbor", "Harbor Lookup", category="Professional directory"),
        _fixture("isle", "Isle Directory"),
        _fixture("juniper", "Juniper Data", category="Data aggregator"),
        _fixture("kite", "Kite Search", mode="ambiguous", channel="manual"),
        _fixture("lumen", "Lumen Pages", mode="captcha", channel="manual"),
        _fixture("maple", "Maple Index", mode="missing", channel="manual"),
        _fixture("north", "North Records", mode="payment", channel="manual"),
        _fixture("orbit", "Orbit Search", mode="conflict", channel="manual"),
        _fixture("pioneer", "Pioneer Records", mode="account", channel="manual"),
    )
}


def scope(broker_id: str) -> tuple[str, ...]:
    """Explicitly reviewed shared mechanism. Similar names imply no relationship."""
    group = ("demo-cove", "demo-drift")
    return group if broker_id in group else (broker_id,)


def revision(broker_id: str) -> str:
    material = [
        dict(r.model_dump(mode="json"), destination=r.destination)
        for r in (SITES[key] for key in scope(broker_id))
    ]
    return hashlib.sha256(json.dumps(material, sort_keys=True).encode()).hexdigest()


# In a deployed service, these constants change only with the reviewed application
# package. Runtime mutations cannot silently become new reviewed destinations.
REVIEWED = {key: revision(key) for key in SITES}


def demo_brokers() -> list[dict]:
    data = []
    for rule in SITES.values():
        automated = rule.channel != "manual"
        restricted = rule.mode in {"captcha", "payment", "account"}
        data.append(
            {
                "id": rule.brand,
                "name": rule.label,
                "domains": [rule.host],
                "tier": "Synthetic",
                "category": rule.category,
                "health": "restricted" if restricted else "healthy",
                "contact_validated": False,
                "discoverable": not restricted,
                "automated": automated,
                "assisted": False,
                "verifiable": automated,
                "tested": automated,
                "researched": False,
                "parent": "Harborworks" if len(scope(rule.brand)) > 1 else None,
                "instructions": "Offline simulation only. No requests leave this installation.",
                "opt_out_url": None,
                "sources": ["Local test directory"],
                "workflow_version": rule.version,
                "synthetic": True,
            }
        )
    return data
