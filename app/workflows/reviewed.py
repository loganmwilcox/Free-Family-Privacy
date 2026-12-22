"""Code-reviewed public inspections and single-product POST workflows.

Version 1 has a fixed graph: open, bind each control once, admit one POST,
check a receipt. Optional one-use confirmation and dated GETs have separate
authority. Data cannot supply selectors, scripts or transitions.
"""

import hashlib
import re
from datetime import UTC, date, datetime
from typing import Annotated, Literal, Self
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.identity import BrokerId

Key = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_-]{0,47}$")]
Path = Annotated[str, Field(pattern=r"^/[a-zA-Z0-9_-]+(/[a-zA-Z0-9_-]+)*$", max_length=160)]
Text = Annotated[str, Field(pattern=r"^[a-zA-Z0-9 .'-]{1,80}$")]


class Fixed(BaseModel):
    model_config = ConfigDict(frozen=True, strict=True, extra="forbid", hide_input_in_errors=True)


class Control(Fixed):
    field: Literal["email", "listing_url", "name"]
    name: Key
    label: Text
    matches: Literal[1]


class Confirmation(Fixed):
    path: Path
    sender: Annotated[str, Field(pattern=r"^[a-z0-9._-]+@[a-z0-9.-]+$", max_length=160)]
    hours: int = Field(ge=1, le=24)
    uses: Literal[1]
    receipt: Text


class HumanCheck(Fixed):
    """Only sites with an independent verification page and a read-only status endpoint."""

    verify: Path
    status: Path
    prompt: Text
    pending: Text
    passed: Text


class Workflow(Fixed):
    version: Literal[1]
    revision: int = Field(ge=1)
    broker: BrokerId
    controller: BrokerId
    origin: str = Field(pattern=r"^https://[a-z0-9.-]{3,253}$")
    listing_origin: str = Field(pattern=r"^https://[a-z0-9.-]{3,253}$")
    listing_prefix: Path
    policy: Path
    source: Text
    license: Text
    reviewed: date
    expires: date
    open: Path
    controls: tuple[Control, ...] = Field(min_length=1, max_length=3)
    submit: Path
    button: Text
    inert_assets: bool = False
    method: Literal["POST"]
    intent: Literal["suppress_listing"]
    receipt: Text
    confirmation: Confirmation | None
    human_check: HumanCheck | None = None
    # Direct checks never authorize a resubmission.
    checks: tuple[int, ...] = Field(max_length=8)
    absent: Text
    visible: Text
    timeout_ms: int = Field(ge=1000, le=25000)

    @model_validator(mode="after")
    def validate_rules(self) -> Self:
        for origin in (self.origin, self.listing_origin):
            host = urlsplit(origin).hostname
            if not re.fullmatch(
                r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}", host
            ) or host.endswith(".localhost"):
                raise ValueError("Invalid hostname")
        fields = {c.field for c in self.controls}
        if any(
            len({getattr(c, key) for c in self.controls}) != len(self.controls)
            for key in ("name", "label", "field")
        ):
            raise ValueError("Ambiguous control")
        if (
            "listing_url" not in fields
            or self.absent == self.visible
            or not 0 < (self.expires - self.reviewed).days <= 180
        ):
            raise ValueError("Missing listing or invalid review")
        if self.confirmation and (
            "email" not in fields
            or self.confirmation.path in (self.open, self.submit)
            or self.confirmation.sender.split("@")[1]
            != urlsplit(self.origin).hostname.removeprefix("www.")
        ):
            raise ValueError("Invalid confirmation")
        if check := self.human_check:
            paths = {self.open, self.submit, self.policy}
            if self.confirmation:
                paths.add(self.confirmation.path)
            if (
                check.verify == check.status
                or paths.intersection((check.verify, check.status))
                or len({check.prompt, check.pending, check.passed}) != 3
            ):
                raise ValueError("Ambiguous human check")
        if any(day < 1 or day > 365 for day in self.checks) or any(
            b - a < 2 for a, b in zip(self.checks, self.checks[1:], strict=False)
        ):
            raise ValueError("Invalid observation cadence")
        return self

    def accepts(self, listing):
        return bool(
            re.fullmatch(
                re.escape(self.listing_origin + self.listing_prefix + "/")
                + r"[A-Za-z0-9_-]{1,100}",
                listing,
            )
        )

    @property
    def digest(self):
        return hashlib.sha256(self.model_dump_json().encode()).hexdigest()


# No catalog record, environment flag, or user input can populate this index.
class Inspection(Fixed):
    """A GET-only review has no submit, receipt or follow-up authority."""

    inspection: Literal[True] = True
    broker: Literal["peoplefinders"] = "peoplefinders"
    controller: Literal["peoplefinders"] = "peoplefinders"
    origin: Literal["https://www.peoplefinders.com"] = "https://www.peoplefinders.com"
    open: Literal["/opt-out"] = "/opt-out"
    reviewed: date = date(2026, 12, 22)
    expires: date = date(2027, 6, 18)
    revision: int = 1
    source: str = "https://web.archive.org/web/20261218005658/https://www.peoplefinders.com/opt-out"
    timeout_ms: int = 15000

    @property
    def digest(self):
        return hashlib.sha256(self.model_dump_json().encode()).hexdigest()


REVIEWED: dict[str, Workflow | Inspection] = {"peoplefinders": Inspection()}


def current(broker, at):
    rule = REVIEWED.get(broker)
    today = datetime.fromtimestamp(at, UTC).date()
    if rule and rule.broker == broker and rule.reviewed <= today <= rule.expires:
        return rule
    return None
