"""Release-only opt-out programs. Never load definitions from inboxes or clients."""

import hashlib
import json
import re
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Annotated, Literal, Self
from urllib.parse import parse_qsl, urlsplit

from pydantic import Field, model_validator

from app.workflows.reviewed import Fixed

Host = Annotated[str, Field(pattern=r"^([a-z0-9][a-z0-9-]{0,62}\.)+[a-z]{2,63}$", max_length=253)]
Detail = Literal[
    "alias",
    "first_name",
    "last_name",
    "name",
    "phone",
    "email",
    "birth_year",
    "city",
    "state",
    "address",
    "profile_url",
]
Selector = Annotated[str, Field(min_length=1, max_length=256)]
Control = Annotated[str, Field(pattern=r"^[a-zA-Z][a-zA-Z0-9_-]{0,63}$")]
ROOT = Path(__file__).parents[1] / "catalog" / "web"


def allowed(url, hosts):
    if not isinstance(url, str) or not re.fullmatch(r"[!-~]{1,4096}", url) or "\\" in url:
        return False
    parts = urlsplit(url)
    return (
        parts.scheme == "https"
        and parts.netloc == parts.hostname
        and parts.hostname in hosts
        and not parts.path.startswith("//")
    )


class Step(Fixed):
    action: Literal[
        "goto", "search", "select_record", "fill", "choose", "click", "captcha", "wait", "expect"
    ]
    host: Host
    selector: Selector = "body"
    fields: dict[Detail, Selector] = {}
    labels: dict[Detail, Selector] = {}
    match: dict[Literal["name", "city", "state", "age", "address"], Selector] = {}
    corroborate: tuple[Detail, ...] = ()
    url: str = ""
    text: str = ""
    value: str = ""
    # An exact write destination, consumed once. A search may precede the final send.
    post: str = ""
    get: str = Field(default="", exclude_if=lambda v: not v)
    json_fields: dict[str, Detail] = {}
    tokens: dict[str, Selector] = Field(
        default_factory=dict, max_length=2, exclude_if=lambda v: not v
    )
    form_fields: dict[Control, Detail] = Field(default_factory=dict, exclude_if=lambda v: not v)
    submit: bool = False
    challenge: Literal["visual", "sms", "call", "login"] = "visual"
    passed: str = ""
    frame: Host | None = None


def minimum_search(alternatives, approved):
    """During planning, break ties by the reviewed order. Never add fields."""
    eligible = (
        s
        for s in alternatives
        if s.action == "search"
        and s.fields
        and set(s.fields).union(s.corroborate).issubset(approved)
        and set((s.form_fields or s.json_fields).values()) == set(s.fields)
    )
    return min(eligible, key=lambda s: len(s.fields), default=None)


class Confirmation(Fixed):
    sender: Host
    sender_address: str | None = Field(
        default=None,
        max_length=254,
        pattern=r"^[a-z0-9._+-]+@[a-z0-9.-]+$",
        exclude_if=lambda v: v is None,
    )
    subject: str = Field(min_length=4, max_length=150)
    instruction: str | None = Field(
        default=None, min_length=5, max_length=240, exclude_if=lambda v: v is None
    )
    host: Host
    prefix: str = Field(pattern=r"^/[a-zA-Z0-9_./-]+(?:\?[a-zA-Z0-9_-]+=)?$")
    hours: int = Field(ge=1, le=72)
    code_field: Control | None = Field(default=None, exclude_if=lambda v: v is None)
    button: Selector | None = None
    label: str = ""
    post: str = ""
    # The optional second form is a distinct disclosure, never inferred from a link.
    fields: dict[Detail, Control] = Field(
        default_factory=dict, max_length=6, exclude_if=lambda v: not v
    )
    listing: Selector | None = Field(default=None, exclude_if=lambda v: v is None)
    success: str = Field(min_length=5, max_length=250)

    @model_validator(mode="after")
    def validate_effect(self) -> Self:
        if self.sender_address and self.sender_address.rpartition("@")[2] != self.sender:
            raise ValueError("Sender address must match the authenticated domain")
        if re.search(
            r"\b(?:sign[ -]?in|log[ -]?in|password|recovery|MFA|SMS|verification code)\b",
            self.subject + " " + (self.instruction or ""),
            re.I,
        ):
            raise ValueError("Only removal mail is eligible")
        if not allowed("https://" + self.host + self.prefix, [self.host]) or ".." in self.prefix:
            raise ValueError("Invalid removal link")
        if self.post and (
            not self.button
            or not allowed(self.post, [self.host])
            or not re.fullmatch(r"/[a-zA-Z0-9_/-]+", urlsplit(self.post).path)
            or "?" in self.post
            or "#" in self.post
        ):
            raise ValueError("Unexpected confirmation destination")
        if self.button and not self.label.strip():
            raise ValueError("Missing confirmation control")
        if self.code_field and (
            not self.post
            or not self.sender_address
            or not self.instruction
            or self.code_field in self.fields.values()
            or "?" in self.prefix
            or not all(
                re.search(r"\b(?:removal|opt[- ]out|suppression)\b", s, re.I)
                for s in (self.subject, self.instruction)
            )
            or re.search(
                r"\b(?:account|reset|OTP|2FA|authentication|access)\b",
                self.subject + " " + self.instruction,
                re.I,
            )
        ):
            raise ValueError("Only exact removal codes with a listing-bound POST are eligible")
        if bool(self.fields or self.code_field) != bool(self.listing) or (
            self.fields and (not self.post or len(set(self.fields.values())) != len(self.fields))
        ):
            raise ValueError("A continuation form requires a unique field map, listing and POST")
        return self

    def accepts(self, url):
        if self.code_field:
            return bool(re.fullmatch("[0-9]{6}", url))
        return allowed(url, [self.host]) and bool(
            re.fullmatch(
                re.escape("https://" + self.host + self.prefix) + r"[a-zA-Z0-9_-]{16,512}", url
            )
        )

    def steps(self):
        return (
            Step(action="goto", host=self.host),
            *(
                [
                    Step(
                        action="fill",
                        host=self.host,
                        corroborate=("profile_url",),
                        fields={k: f'input[name="{name}"]' for k, name in self.fields.items()},
                    )
                ]
                if self.fields or self.code_field
                else []
            ),
            *(
                [
                    Step(
                        action="click",
                        host=self.host,
                        selector=self.button,
                        text=self.label,
                        post=self.post,
                        form_fields={name: k for k, name in self.fields.items()},
                    )
                ]
                if self.button
                else []
            ),
            Step(action="expect", host=self.host),
        )


class Monitor(Fixed):
    """Two independently loaded surfaces. Neither accepts an empty parser result."""

    direct_absent: Selector
    complete: Selector
    heading: Selector
    alias: bool = False
    discover: bool = False
    # Opt-in per reviewed digest. Old grants retain their exact scope.
    relist: bool = Field(default=False, exclude_if=lambda v: not v)
    historical: bool = Field(default=False, exclude_if=lambda v: not v)

    @model_validator(mode="after")
    def scope(self) -> Self:
        if self.relist and not self.discover or self.historical and not self.alias:
            raise ValueError(
                "Relisting requires discovery and additional names require alias search"
            )
        return self


class Recipe(Fixed):
    version: Literal[2]
    revision: int = Field(ge=1)
    site: str = Field(pattern=r"^[a-z0-9-]{1,64}$")
    start: str
    hosts: tuple[Host, ...] = Field(min_length=1, max_length=30)
    terms: str
    steps: tuple[Step, ...] = Field(min_length=2, max_length=50)
    script_hashes: tuple[Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")], ...] = Field(
        default=(), max_length=12, exclude_if=lambda v: not v
    )
    scripts: tuple[str, ...] = Field(default=(), max_length=12, exclude_if=lambda v: not v)
    success: str = Field(max_length=250)
    failure: tuple[str, ...] = Field(min_length=1)
    absent: str = ""
    confirmation: Confirmation | None = None
    monitor: Monitor | None = Field(default=None, exclude_if=lambda v: v is None)
    goal: Literal["verification_email", "removal", "request"]
    # Only a separately reviewed equivalent mail operation may pin a route here.
    mail_scope: str | None = Field(
        default=None, pattern=r"^[a-f0-9]{64}$", exclude_if=lambda v: v is None
    )
    listing_prefix: str | None = Field(default=None, exclude_if=lambda v: v is None)
    reviewed: date | None = Field(default=None, exclude_if=lambda v: v is None)
    expires: date | None = Field(default=None, exclude_if=lambda v: v is None)

    @model_validator(mode="after")
    def validate_program(self) -> Self:
        if not allowed(self.start, self.hosts) or self.steps[0].action != "goto":
            raise ValueError("Invalid start")
        if self.steps[-1].action != "expect" or sum(s.submit for s in self.steps) != 1:
            raise ValueError("One final send and explicit outcome required")
        pilot = self.goal == "request"
        if pilot:
            write = self.steps[-2]
            if (
                self.success
                or self.absent
                or not self.reviewed
                or not self.scripts
                or len(set(self.scripts)) != len(self.scripts)
                or len(self.script_hashes) != len(self.scripts)
                or self.site not in ("spokeo", "peoplefinders")
                or not write.submit
                or not write.post
                or not write.tokens
                or not allowed(write.post, [urlsplit(self.start).hostname])
                or (write.form_fields or write.json_fields)
                != {"url": "profile_url", "email": "email"}
                or any(not allowed(url, self.hosts) for url in self.scripts)
                or any(s.post or s.get or s.url for s in self.steps[:-2])
            ):
                raise ValueError("A request pilot has one bounded write and no receipt")
        elif len(self.success) < 5:
            raise ValueError("Missing receipt")
        signals = self.failure if pilot else (self.success, *self.failure)
        if self.confirmation:
            signals += (self.confirmation.success,)
        if self.absent:
            signals += (self.absent,)
        normalized = {" ".join(s.split()).casefold() for s in signals}
        if "" in normalized or len(normalized) != len(signals):
            raise ValueError("Ambiguous receipt")
        c = self.confirmation
        if bool(self.reviewed) != bool(self.expires) or (
            self.reviewed and self.expires <= self.reviewed
        ):
            raise ValueError("Invalid review interval")
        if "profile_url" in self.fields and (
            not self.listing_prefix
            or not allowed(self.listing_prefix, self.hosts)
            or not (
                pilot
                and self.listing_prefix == "https://www.peoplefinders.com/products/name"
                or re.fullmatch(r"/(?:[a-zA-Z0-9_-]+/)*", urlsplit(self.listing_prefix).path)
            )
            or "?" in self.listing_prefix
            or "#" in self.listing_prefix
        ):
            raise ValueError("Pin the listing URL prefix")
        if self.goal != "removal" and (c or self.mail_scope):
            raise ValueError("Sign-in is not a removal")
        if self.monitor:
            if len(self.steps) < 6 or [s.action for s in self.steps[:3]] != [
                "goto",
                "search",
                "select_record",
            ]:
                raise ValueError("Monitoring requires a repeatable public search")
            start, search, record = self.steps[:3]
            write = self.steps[-2]
            if (
                self.goal != "removal"
                or not self.absent
                or start.url
                or not search.get
                or not self.listing_prefix
                or not allowed(self.listing_prefix, [search.host])
                or not allowed(self.start, [search.host])
                or len({s.host for s in self.steps}) != 1
                or "name" not in search.fields
                or "profile_url" in search.fields
                or "profile_url" not in record.corroborate
                or not record.value
                or not {"name", "city", "state"} <= record.match.keys()
                or not {"name", "city", "state"} <= set(record.corroborate)
                or not write.submit
                or "profile_url" not in (write.form_fields or write.json_fields).values()
                or any(s.get or s.post for s in self.steps[2:-2])
            ):
                raise ValueError(
                    "Monitoring needs an exact listing, approved query and corroboration"
                )
        if c and (
            c.host not in self.hosts
            or not any("email" in s.fields for s in self.steps)
            or c.success in (*self.failure, self.success, self.absent)
        ):
            raise ValueError("Invalid confirmation scope")
        released = set()
        for s in self.steps:
            if s.tokens and (
                not pilot
                or not s.submit
                or s.tokens.keys() & (s.json_fields or s.form_fields).keys()
            ):
                raise ValueError("Unexpected site token")
            if s.host not in self.hosts or (s.frame and s.frame not in self.hosts):
                raise ValueError("Unknown host")
            if (s.url and not allowed(s.url, self.hosts)) or (
                s.post and not allowed(s.post, self.hosts)
            ):
                raise ValueError("Unexpected destination")
            if not s.labels.keys() <= s.fields.keys():
                raise ValueError("Recovery must use the original field")
            if s.fields and s.action not in ("fill", "search"):
                raise ValueError("Invalid disclosure step")
            released.update(s.fields)
            if s.post and s.action not in ("click", "search"):
                raise ValueError("Only an approved control may write")
            if s.get and (
                s.action != "search"
                or s.post
                or not s.form_fields
                or not allowed(s.get, [s.host])
                or "?" in s.get
                or "#" in s.get
            ):
                raise ValueError("Pin the exact GET search endpoint and fields")
            if s.json_fields or s.form_fields:
                if (
                    not (s.post or s.get)
                    or (s.json_fields and s.form_fields)
                    or not released.issuperset((s.json_fields or s.form_fields).values())
                    or (
                        s.action == "search"
                        and set((s.json_fields or s.form_fields).values()) != set(s.fields)
                    )
                ):
                    raise ValueError("Invalid outbound field map")
            if s.action == "select_record" and (
                "name" not in s.match or "name" not in s.corroborate
            ):
                raise ValueError("No identity check")
            if s.action == "captcha" and not s.passed:
                raise ValueError("Missing pass signal")
            if s.submit and s.action != "click":
                raise ValueError("Invalid admission")
            if s.action == "choose" and not (s.value or (self.terms and s.text == self.terms)):
                raise ValueError("Unreviewed consent")
        return self

    @property
    def digest(self):
        return hashlib.sha256(self.model_dump_json().encode()).hexdigest()

    @property
    def fields(self):
        fields = {k for s in self.steps for k in (*s.fields, *s.corroborate)}
        if self.confirmation and (self.confirmation.fields or self.confirmation.code_field):
            fields.update(self.confirmation.fields)
            fields.add("profile_url")
        if self.monitor and self.monitor.alias:
            fields.add("alias")
        if self.monitor and self.monitor.discover:
            fields.discard("profile_url")
        return sorted(fields)

    def observation(self, phase, listing):
        """Derive read-only steps from the same approved digest, never a remote URL."""
        initial, search, record = self.steps[:3]
        if phase in ("direct", "replacement"):
            return self.model_copy(update=dict(start=listing, steps=(initial, record)))
        if phase == "alias":
            if not self.monitor.alias:
                raise ValueError
            search = search.model_copy(
                update=dict(
                    fields={("alias" if k == "name" else k): v for k, v in search.fields.items()},
                    form_fields={
                        k: ("alias" if v == "name" else v) for k, v in search.form_fields.items()
                    },
                )
            )
            record = record.model_copy(
                update=dict(
                    corroborate=tuple("alias" if k == "name" else k for k in record.corroborate)
                )
            )
        return self.model_copy(update=dict(steps=(initial, search, record)))

    def pilot_listing(self, url, details):
        """Check the site's own sample URL grammar without accepting general query URLs."""
        if not allowed(url, [urlsplit(self.start).hostname]) or "#" in url or len(url) > 512:
            return False
        first, last, city, state = (
            details[k].casefold() for k in ("first_name", "last_name", "city", "state")
        )
        if not all(
            re.fullmatch("[a-z]+(?:[ '-][a-z]+)*", v) for v in (first, last, city)
        ) or not re.fullmatch("[a-z]{2}", state):
            return False
        if self.site == "peoplefinders":
            base, _, query = url.partition("?")
            pairs = parse_qsl(query, keep_blank_values=True)
            return (
                base == self.listing_prefix
                and len(pairs) == 5
                and query.count("&") == 4
                and {k: v.casefold() for k, v in pairs if k != "id"}
                == {"firstName": first, "lastName": last, "city": city, "state": state}
                and bool(re.fullmatch(r"G-[0-9]{1,24}", dict(pairs).get("id", "")))
            )
        slug = f"{first}-{last}/{city}/{state}/p".replace(" ", "-")
        return self.site == "spokeo" and bool(
            re.fullmatch(re.escape(self.listing_prefix + slug) + r"[0-9]{1,20}", url.casefold())
        )

    def accepts_listing(self, value):
        return bool(
            self.listing_prefix
            and re.fullmatch(re.escape(self.listing_prefix) + r"[a-zA-Z0-9_-]{1,160}", value)
        )

    def disclosures(self):
        """Name each recipient and field set before the adult approves the visit."""
        rows = []
        for step in self.steps:
            if step.fields:
                rows.append(dict(host=step.host, fields=list(step.fields), follow_up=False))
            if step.post and urlsplit(step.post).hostname != step.host:
                rows.append(
                    dict(
                        host=urlsplit(step.post).hostname,
                        fields=list((step.json_fields or step.form_fields).values()),
                        follow_up=False,
                    )
                )
        if c := self.confirmation:
            rows.append(dict(host=c.host, fields=list(c.fields), follow_up=True))
        if self.monitor:
            host = self.steps[1].host
            rows.append(dict(host=host, fields=["profile_url"], follow_up=True))
            fields = list(self.steps[1].fields)
            rows.append(dict(host=host, fields=fields, follow_up=True))
            if self.monitor.alias:
                rows.append(
                    dict(
                        host=host,
                        fields=["alias" if k == "name" else k for k in fields],
                        follow_up=True,
                    )
                )
        return rows

    def channels(self):
        """Only the native dispatcher can enforce monitored queries and site tokens."""
        if self.goal == "request":
            return ("local",)
        if self.monitor or (self.confirmation and self.confirmation.code_field):
            return ("local", "mcp")
        return ("local", "mcp", "chrome", "cloud", "cloud_mcp")

    def active(self):
        return not (ROOT / (self.site + ".disabled")).exists() and (
            not self.reviewed or self.reviewed <= datetime.now(UTC).date() <= self.expires
        )

    def qualified(self):
        path = ROOT / (self.site + ".result.json")
        if (
            self.goal != "removal"
            or not path.exists()
            or not self.reviewed
            or not self.active()
            or any(s.action == "search" and not (s.get or s.post) for s in self.steps)
            or not any(s.submit and s.post for s in self.steps)
            or (
                self.confirmation
                and not (self.confirmation.instruction and self.confirmation.sender_address)
            )
        ):
            return False
        try:
            report = json.loads(path.read_text())
        except (OSError, ValueError):
            return False
        return (
            isinstance(report, dict)
            and report.get("digest") == self.digest
            and report.get("site") == self.site
            and report.get("step") == len(self.steps)
            and report.get("signal") == ("confirmed" if self.confirmation else "submitted")
            and report.get("mode") == "qualification"
        )


PROGRAMS = {
    r.site: r
    for path in ROOT.glob("*.recipe.json")
    for r in [Recipe.model_validate_json(path.read_text())]
}
