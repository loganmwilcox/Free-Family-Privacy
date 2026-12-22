"""Reviewed handoffs and deterministic local discovery. No URL here grants egress."""

from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime
from itertools import product
from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.matching import match
from app.workflows.manual import Observation, _source

GAP_DAYS = 7
REVIEW_DAYS = 180


@dataclass(frozen=True)
class Adapter:
    method: str
    fields: tuple[str, ...]
    checkpoint: str
    controller: str | None = None
    health: str = "needs_review"
    eligibility: str = "Self only. Check the current policy and applicable region."
    verification: str = "Revisit each original and search again on two dates a week apart."
    external_attempts: int = 0
    reviewed_on: str = "2026-12-22"


PORTAL = Adapter(
    "suppression center",
    ("email", "birth date"),
    "Confirm identity and participating products in the current portal. Check each brand separately.",
    "PeopleConnect",
)
EMAIL_LINK = Adapter(
    "removal form",
    ("name", "email"),
    "Handle the challenge yourself. Check the sender and use the email link within 24 hours. Match the selected record and allow three days.",
    health="archived_form",
)
ADAPTERS = {
    "whitepages": Adapter(
        "listing suppression",
        ("listing URL",),
        "Check the current suppression page. Handle any phone challenge privately. Premium results are separate.",
    ),
    "spokeo": Adapter(
        "per-listing opt-out",
        ("listing URL", "email"),
        "Confirm each distinct listing URL by email. Review related brands separately.",
        health="archived_form",
    ),
    "truepeoplesearch": Adapter(
        "record selection",
        (),
        "Stop at the access challenge. Verify the current selection and email steps yourself.",
        health="restricted",
    ),
    "fastpeoplesearch": EMAIL_LINK,
    "optery-21223": Adapter(
        "policy review",
        (),
        "PeopleFinder and PeopleFinders are different sites. Verify the controller and portal independently before proceeding.",
    ),
    "peoplefinders": Adapter(
        "listing opt-out",
        ("listing URL", "email"),
        "Complete the email link. Keep query strings on the provider site only.",
        health="archived_form",
    ),
    "beenverified": Adapter(
        "record selection",
        ("name",),
        "Verify the current opt-out address and email step. Do not follow an unexpected redirect.",
    ),
    "intelius": PORTAL,
    "instantcheckmate": PORTAL,
    "truthfinder": PORTAL,
    "ussearch": PORTAL,
    "mylife": Adapter(
        "privacy request",
        (),
        "Check the form owner and decline optional personal details or payment.",
    ),
    "familytreenow": Adapter(
        "record selection",
        (),
        "Stop at access challenges. Avoid entering or saving relatives’ information.",
        health="restricted",
    ),
    "usphonebook": EMAIL_LINK,
    "thatsthem": Adapter(
        "public search opt-out",
        ("name", "address", "email", "phone"),
        "Check required fields against the listing. Look for a confirmation email within 72 hours.",
        health="archived_form",
    ),
    "optery-21234": EMAIL_LINK,
    "optery-21212": Adapter(
        "record selection",
        ("email",),
        "Check the terms and verify the email privately. The archived process allows up to five records. Review search caches separately.",
        health="archived_form",
    ),
    "clustrmaps": Adapter(
        "removal tool",
        ("email",),
        "Verify the current removal tool and any subsequent requirements before entering your email. Check people and address listings separately.",
        health="archived_form",
    ),
    "radaris": Adapter(
        "hold",
        (),
        "An archived court transfer notice indicates changed control. Do not disclose information.",
        health="changed",
    ),
    "happierleads": Adapter(
        "privacy choices",
        ("email",),
        "Verify the site and distinguish the email opt-out, deletion and advertising preferences. Prior exports may persist.",
        health="archived_form",
    ),
}


def describe(broker, today: date | None = None):
    rule = ADAPTERS.get(broker["id"])
    if not rule:
        return None
    age = (today or datetime.now(UTC).date()) - date.fromisoformat(rule.reviewed_on)
    return {
        **asdict(rule),
        # Sites change. Old notes stay readable but must not look current.
        "stale": age.days > REVIEW_DAYS,
        "channels": ["owner_review"]
        if rule.health == "changed"
        else ["assisted_search", "known_listing"],
        "related": broker.get("related", []),
    }


class Strict(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", hide_input_in_errors=True)


class Options(Strict):
    locations: Literal["none", "city", "state", "both"] = "both"
    aliases: bool = True
    historical: bool = True
    phone: bool = False
    email: bool = False


def plan(broker: dict, fields: list[dict], options: Options):
    """Preview temporally consistent search variants without building external links."""
    rule = ADAPTERS.get(broker["id"])
    if rule and rule.health == "changed":
        raise HTTPException(409, "Changed controller. Keep this destination on hold.")
    allowed = [
        f
        for f in fields
        if f.get("discover") is True and (options.historical or not f.get("to_year"))
    ]

    def pick(*kinds):
        return [f for f in allowed if f["kind"] in kinds]

    def together(group):
        return max(f.get("from_year") or 0 for f in group) <= min(
            f.get("to_year") or 9999 for f in group
        )

    names = pick("name")
    if options.aliases:
        names += pick("alias", "spelling")
    if options.historical:
        names += pick("previous_name", "maiden_name")
    groups = [(f,) for f in names if len(f["value"].split()) >= 2]
    if len(pick("last_name")) == 1:
        groups += list(product(pick("first_name"), pick("last_name")))
    city = pick("city") if options.locations in ("city", "both") else []
    state = pick("state") if options.locations in ("state", "both") else []
    variants = {}

    def add(group):
        if together(group):
            key = tuple(f["value"] for f in group)
            variants[key] = {"terms": list(key), "kinds": [f["kind"] for f in group]}

    for f in pick("phone", "email"):
        if getattr(options, f["kind"]):
            add((f,))
    for group in groups:
        if not city and not state:
            add(group)
        for pair in product(city or [None], state or [None]):
            add((*group, *(f for f in pair if f)))
            if len(variants) > 64:
                break
        if len(variants) > 64:
            break
    known = []
    for f in pick("profile_url"):
        try:
            known.append(_source(f["value"], broker["domains"]))
        except HTTPException:
            continue
    return {
        "variants": list(variants.values())[:64],
        "truncated": len(variants) > 64,
        "known": known,
    }


class Reading(Strict):
    method: Literal["fresh_search", "original_listing"]
    outcome: Literal[
        "listings",
        "explicit_empty",
        "blocked",
        "captcha",
        "paywall",
        "login",
        "timeout",
        "parse_failure",
        "empty_response",
        "changed",
        "ambiguous",
    ]
    rows: list[Observation] = Field(default_factory=list, max_length=20)
    original: str = Field(default="", max_length=1024)
    complete: bool = False

    @model_validator(mode="after")
    def consistent(self):
        if (self.method == "original_listing") != bool(self.original):
            raise ValueError("Original reference required only for a listing check")
        if bool(self.rows) != (self.outcome == "listings"):
            raise ValueError("Supply listing data only for a positive result")
        if any(not row.name or not row.url for row in self.rows):
            raise ValueError("Incomplete candidate")
        return self


@dataclass(frozen=True)
class Result:
    outcome: str
    confidence: str = "unknown"
    health: str = "healthy"


def assess(reading, fields, broker):
    """Pure classification of a single owner-supplied result set. Never grants authority."""
    if reading.outcome in {"blocked", "captcha", "paywall", "login"}:
        return Result("inaccessible", health="restricted")
    if reading.outcome == "ambiguous":
        return Result("ambiguous", "low")
    if not reading.complete or reading.outcome not in {"listings", "explicit_empty"}:
        return Result(
            "technical_failure", health="broken" if reading.outcome == "changed" else "failed"
        )
    if reading.outcome == "explicit_empty":
        return Result("not_observed", "limited")
    results = []
    for row in reading.rows:
        url = _source(row.url, broker["domains"])
        if reading.original and url != reading.original:
            return Result("ambiguous", "low")
        results.append(match(fields, row.model_dump(exclude={"url"})).status)
    if all(r == "confirmed" for r in results):
        return Result("confirmed", "high")
    if results == ["possible"]:
        return Result("possible", "low")
    return Result("ambiguous", "low")


def paired(prior, *, policy, originals, method, reference, at):
    """Owner checks stay limited even after two rounds. Require all URLs in each 24h window."""
    day = 86400
    key = {"policy": policy, "originals": sorted(originals)}
    if (
        not prior
        or prior["scope"] != key
        or at < prior["started"]
        or at - prior["started"] > 30 * day
    ):
        prior = {"scope": key, "started": at}
    if (first := prior.get("first")) is not None and at < first + GAP_DAYS * day:
        return prior
    if prior.get("second"):
        return prior
    if at - prior["started"] >= day:
        prior.update(started=at, checked=[], fresh=False)
    if method == "fresh_search":
        prior["fresh"] = True
    else:
        prior["checked"] = sorted(set(prior.get("checked", [])) | {reference})
    if originals and prior.get("fresh") and set(prior.get("checked", [])) == set(originals):
        prior["second" if first is not None else "first"] = at
        prior.update(checked=[], fresh=False)
    return prior
