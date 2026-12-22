"""Release-only opt-out programs. Never load definitions from inboxes or clients."""

import hashlib
import json
import re
from pathlib import Path
from typing import Annotated, Literal, Self
from urllib.parse import urlsplit

from pydantic import Field, model_validator

from app.workflows.reviewed import Fixed

Host = Annotated[str, Field(pattern=r"^([a-z0-9][a-z0-9-]{0,62}\.)+[a-z]{2,63}$", max_length=253)]
Detail = Literal[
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
    json_fields: dict[str, Detail] = {}
    submit: bool = False
    challenge: Literal["visual", "sms", "call", "login"] = "visual"
    passed: str = ""
    frame: Host | None = None


class Confirmation(Fixed):
    sender: Host
    subject: str = Field(min_length=4, max_length=150)
    host: Host
    prefix: str = Field(pattern=r"^/[a-zA-Z0-9_./-]+(?:\?[a-zA-Z0-9_-]+=)?$")
    hours: int = Field(ge=1, le=72)
    button: Selector | None = None
    label: str = ""
    post: str = ""
    success: str = Field(min_length=5, max_length=250)

    def accepts(self, url):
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
                        action="click",
                        host=self.host,
                        selector=self.button,
                        text=self.label,
                        post=self.post,
                    )
                ]
                if self.button
                else []
            ),
            Step(action="expect", host=self.host),
        )


class Recipe(Fixed):
    version: Literal[2]
    revision: int = Field(ge=1)
    site: str = Field(pattern=r"^[a-z0-9-]{1,64}$")
    start: str
    hosts: tuple[Host, ...] = Field(min_length=1, max_length=30)
    terms: str
    steps: tuple[Step, ...] = Field(min_length=2, max_length=50)
    success: str = Field(min_length=5, max_length=250)
    failure: tuple[str, ...] = Field(min_length=1)
    absent: str = ""
    confirmation: Confirmation | None = None
    goal: Literal["verification_email", "removal"]
    # Only a separately reviewed equivalent mail operation may pin a route here.
    mail_scope: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")

    @model_validator(mode="after")
    def validate_program(self) -> Self:
        if not allowed(self.start, self.hosts) or self.steps[0].action != "goto":
            raise ValueError("Invalid start")
        if self.steps[-1].action != "expect" or sum(s.submit for s in self.steps) != 1:
            raise ValueError("One final send and explicit outcome required")
        if self.success in self.failure or self.success == self.absent or not all(self.failure):
            raise ValueError("Ambiguous receipt")
        c = self.confirmation
        if self.goal != "removal" and (c or self.mail_scope):
            raise ValueError("Sign-in is not a removal")
        if c and (
            c.host not in self.hosts
            or "email" not in self.fields
            or (c.post and not allowed(c.post, self.hosts))
            or (c.button and not c.label)
        ):
            raise ValueError("Invalid confirmation scope")
        for s in self.steps:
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
        return sorted({k for s in self.steps for k in (*s.fields, *s.corroborate)})

    def qualified(self):
        path = ROOT / (self.site + ".result.json")
        if self.goal != "removal" or not path.exists():
            return False
        report = json.loads(path.read_text())
        return (
            report.get("digest") == self.digest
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
