"""One independently controlled, encrypted identity per adult."""

import re
from datetime import date
from typing import Annotated, Literal
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator
from sqlalchemy import ForeignKey, String, Text, delete, exists, or_, select, update
from sqlalchemy.orm import Mapped, Session, mapped_column

from app.auth import Credentials, User, current_user, reauthenticate
from app.config import settings
from app.crypto import seal, unseal
from app.db import Base, audit, get_db, uid

router = APIRouter(prefix="/api")


class Profile(Base):
    __tablename__ = "profiles"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    owner_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True)
    authorized: Mapped[bool] = mapped_column(default=False)
    suspended: Mapped[bool] = mapped_column(default=False)
    synthetic: Mapped[bool]
    retention_days: Mapped[int] = mapped_column(default=90)
    frequency: Mapped[str] = mapped_column(String(12), default="monthly")
    policy_version: Mapped[int] = mapped_column(default=1)
    vault: Mapped[str] = mapped_column(Text)

    @property
    def context(self) -> str:
        return f"profile:{self.owner_id}:{self.id}:vault"


class Delegation(Base):
    """A grant allows reading a case summary only. No implicit admin grant."""

    __tablename__ = "delegations"
    profile_id: Mapped[str] = mapped_column(
        ForeignKey("profiles.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )


def new_profile(db: Session, user: User, authorized: bool = False) -> Profile:
    profile = Profile(id=uid(), owner_id=user.id, synthetic=settings.demo, authorized=authorized)
    profile.vault = seal({"name": user.username, "identifiers": []}, profile.context)
    db.add(profile)
    db.flush()
    return profile


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)


Year = Annotated[int, Field(ge=1800, le=9999)]
BrokerId = Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9._-]{0,127}$")]
Kind = Literal[
    "first_name",
    "middle_name",
    "last_name",
    "name",
    "alias",
    "previous_name",
    "maiden_name",
    "previous_last_name",
    "nickname",
    "spelling",
    "birth_year",
    "birth_date",
    "address",
    "city",
    "state",
    "phone",
    "email",
    "profession",
    "business",
    "profile_url",
    "exposed_identifier",
]


def _plain(value: str) -> str:
    value = value.strip()
    # Best effort only. This field is for matching data, never ID documents or secrets.
    if (
        not value
        or not value.isprintable()
        or re.search(r"(?<!\d)(?:\d{9}|\d{3}[ -]\d{2}[ -]\d{4})(?!\d)", value)
        or re.search(r"(?<!\d)(?:\d[ -]?){13,19}(?!\d)", value)
    ):
        raise ValueError("Expected a plain identity field without sensitive numbers")
    return value


def _public_reference(value: str) -> bool:
    # Stored reference only. Parsing a URL never authorizes a network request.
    u = urlsplit(value)
    return bool(
        u.scheme == "https"
        and u.username is None
        and u.password is None
        and u.port in (443, None)
        and not u.query
        and not u.fragment
        and re.fullmatch(r"(?:[a-z0-9][a-z0-9-]{0,62}\.)+[a-z]{2,63}", u.hostname or "")
        and not u.hostname.endswith((".localhost", ".local", ".internal", ".home.arpa"))
        and "\\" not in value
        and not any(ch.isspace() for ch in value)
    )


class Identifier(Input):
    id: str | None = Field(default=None, max_length=36)
    kind: Kind
    value: str = Field(max_length=512, repr=False)
    from_year: Year | None = None
    to_year: Year | None = None
    discover: bool = False
    brokers: list[BrokerId] = Field(default_factory=list, max_length=2048)

    @model_validator(mode="after")
    def validate_value(self):
        v = self.value = _plain(self.value)
        today = date.today()
        if not 1800 <= (self.from_year or 1800) <= (self.to_year or today.year) <= today.year:
            raise ValueError("Invalid period")
        if self.kind == "email" and not re.fullmatch(r"[^@\s,;<>]+@[^@\s,;<>]+\.[^@\s,;<>]+", v):
            raise ValueError("Invalid email")
        if self.kind == "phone" and (
            not re.fullmatch(r"\+?[0-9.() -]+", v) or not 10 <= len(re.sub(r"\D", "", v)) <= 15
        ):
            raise ValueError("Invalid phone")
        if self.kind == "birth_year" and (
            not re.fullmatch("[0-9]{4}", v) or not 1800 <= int(v) <= today.year
        ):
            raise ValueError("Invalid birth year")
        if self.kind == "birth_date" and (
            not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", v)
            or not date(1800, 1, 1) <= date.fromisoformat(v) <= today
        ):
            raise ValueError("Invalid birth date")
        if self.kind == "profile_url" and not _public_reference(v):
            raise ValueError("Invalid HTTPS profile URL")
        self.brokers = sorted(set(self.brokers))
        return self


class Changes(Input):
    name: str | None = Field(default=None, max_length=80)
    identifiers: list[Identifier] | None = Field(default=None, max_length=128)
    authorized: bool | None = None
    suspended: bool | None = None
    retention_days: int | None = Field(default=None, ge=1, le=3650)
    frequency: Literal["weekly", "monthly", "quarterly"] | None = None

    @field_validator("name")
    @classmethod
    def clean_name(cls, value):
        if value is None:
            raise ValueError("Name cannot be empty")
        return _plain(value)

    @model_validator(mode="after")
    def prevent_null_edits(self):
        if any(getattr(self, field) is None for field in self.model_fields_set):
            raise ValueError("A supplied setting cannot be null")
        return self


class ProfileUpdate(Changes):
    profile_id: str = Field(max_length=36)
    policy_version: int | None = Field(default=None, ge=1, le=2147483647)


class Delegate(Input):
    profile_id: str = Field(max_length=36)
    username: str = Field(min_length=1, max_length=48)
    grant: bool


class Erase(Credentials):
    profile_id: str = Field(max_length=36)


def _visible(user: User, owner_only: bool = False):
    owned = Profile.owner_id == user.id
    delegated = exists().where(Delegation.profile_id == Profile.id, Delegation.user_id == user.id)
    return select(Profile).where(
        Profile.synthetic == settings.demo, owned if owner_only else or_(owned, delegated)
    )


def access(db: Session, user: User, profile_id: str, owner_only: bool = False) -> Profile:
    """Resolve authority in SQL. Use owner_only for all sensitive reads and mutations."""
    if not re.fullmatch("[a-f0-9-]{36}", profile_id):
        raise HTTPException(404, "Profile unavailable")
    stmt = _visible(user, owner_only).where(Profile.id == profile_id)
    profile = db.scalar(stmt)
    if profile is None:
        raise HTTPException(404, "Profile unavailable")
    return profile


def identifiers(profile: Profile) -> list[dict]:
    """Internal, unfiltered vault values. Only use after resolving authority."""
    return unseal(profile.vault, profile.context)["identifiers"]


def require_adult(fields: list[dict]) -> None:
    """Stop when saved birth details show, or cannot rule out, a person under 18.

    A guardian could type a child's details into an adult account. Bulk mail and
    browser work must not follow. No birth details means nothing is known here.
    """
    today = date.today()
    dates = [date.fromisoformat(f["value"]) for f in fields if f["kind"] == "birth_date"]
    if dates:
        minor = any(
            today.year - d.year - ((today.month, today.day) < (d.month, d.day)) < 18 for d in dates
        )
    else:
        years = [int(f["value"]) for f in fields if f["kind"] == "birth_year"]
        minor = any(today.year - year <= 18 for year in years)
    if minor:
        raise HTTPException(
            409,
            "These birth details may belong to someone under 18. Requests stay off. "
            "An adult can save their full birth date in Family.",
        )


def discovery_fields(profile: Profile) -> list[dict]:
    """Opaque matching references are private to the vault and the encrypted case."""
    vault = unseal(profile.vault, profile.context)
    refs = vault.get("observation_ids", {})
    return [
        {**field, "reference": refs.get(field["id"], field["id"])}
        for field in vault["identifiers"]
        if field.get("discover")
    ]


def _summary(user: User, profile: Profile, name: str) -> dict:
    return {
        "id": profile.id,
        "name": name,
        "owner": profile.owner_id == user.id,
        "authorized": profile.authorized,
        "suspended": profile.suspended,
        "synthetic": profile.synthetic,
    }


def visible_profiles(db: Session, user: User) -> list[dict]:
    rows = db.scalars(_visible(user).order_by((Profile.owner_id == user.id).desc(), Profile.id))
    return [_summary(user, p, unseal(p.vault, p.context)["name"]) for p in rows]


def _completeness(fields: list[dict]) -> tuple[int, list[str]]:
    enabled = {f["kind"] for f in fields if f["discover"]}
    full_name = bool(
        {"first_name", "last_name"} <= enabled
        or any(
            f["discover"]
            and f["kind"] in {"name", "previous_name", "alias", "spelling"}
            and len(f["value"].split()) > 1
            for f in fields
        )
    )
    contact = bool(enabled & {"email", "phone"})
    corroboration = bool(enabled & {"birth_year", "birth_date"}) or (
        "email" in enabled and bool(enabled & {"phone", "address"})
    )
    suggestions = []
    if not full_name:
        suggestions.append("A full name can locate candidate listings.")
    if not contact:
        suggestions.append("A personal email or phone can distinguish people with the same name.")
    if not corroboration:
        suggestions.append("Use an email with a phone or address, or a birth year with a contact.")
    return round(100 * (3 - len(suggestions)) / 3), suggestions


def profile_state(db: Session, user: User, profile: Profile) -> dict:
    profile = access(db, user, profile.id)
    vault = unseal(profile.vault, profile.context)
    state = _summary(user, profile, vault["name"])
    state.update(
        retention_days=profile.retention_days,
        frequency=profile.frequency,
        identifiers=[],
        delegates=[],
        completeness=0,
        suggestions=[],
    )
    if state["owner"]:
        state["policy_version"] = profile.policy_version
        state["identifiers"] = vault["identifiers"]
        state["completeness"], state["suggestions"] = _completeness(vault["identifiers"])
        state["delegates"] = list(
            db.scalars(
                select(User.username)
                .join(Delegation)
                .where(Delegation.profile_id == profile.id)
                .order_by(User.username)
            )
        )
    return state


def save_profile(
    db: Session, user: User, profile: Profile, changes: dict, *, expected_policy: int | None = None
) -> None:
    profile = access(db, user, profile.id, owner_only=True)
    if expected_policy is not None and db.get_bind().dialect.name == "sqlite":
        # SQLite ignores SELECT FOR UPDATE. Acquire the writer lock before refreshing.
        db.execute(
            update(Profile)
            .where(Profile.id == profile.id, Profile.owner_id == user.id)
            .values(policy_version=Profile.policy_version)
        )
    db.refresh(profile, with_for_update=True)
    if expected_policy is not None and profile.policy_version != expected_policy:
        raise HTTPException(409, "Profile changed. Refresh the vault before editing.")
    try:
        updates = Changes.model_validate(changes)
    except ValidationError:
        raise HTTPException(422, "Check identity fields and date ranges") from None
    vault = unseal(profile.vault, profile.context)
    changed_scope = False
    if updates.name is not None:
        vault["name"] = updates.name
    if updates.identifiers is not None:
        remaining = {item["id"] for item in vault["identifiers"]}
        fields = []
        for item in updates.identifiers:
            # No foreign IDs, duplicated entries or client-assigned keys.
            if item.id is not None:
                if item.id not in remaining:
                    raise HTTPException(422, "Unknown or repeated identifier")
                remaining.remove(item.id)
            else:
                item.id = uid()
            fields.append(item.model_dump())
        changed_scope = fields != vault["identifiers"]
        if changed_scope:
            # An edit can change a value while keeping the same public form ID.
            # Preserve the observation reference only while its meaning is unchanged.
            previous = {f["id"]: f for f in vault["identifiers"]}
            refs = vault.get("observation_ids", {})
            vault["observation_ids"] = {
                f["id"]: refs.get(f["id"], f["id"])
                if all(
                    previous.get(f["id"], {}).get(k) == f.get(k)
                    for k in ("kind", "value", "discover")
                )
                else uid()
                for f in fields
                if f.get("discover")
            }
        vault["identifiers"] = fields
    if updates.name is not None or updates.identifiers is not None:
        profile.vault = seal(vault, profile.context)
    for field in ("authorized", "suspended", "frequency", "retention_days"):
        value = getattr(updates, field)
        if value is not None and value != getattr(profile, field):
            setattr(profile, field, value)
            if field in ("authorized", "suspended"):
                changed_scope = True
                audit(db, user.id, profile.id, f"profile.{field}.{'on' if value else 'off'}")
    if updates.authorized is False:
        # A later reactivation must not restore another adult's access.
        from app import sending
        from app.models import HouseholdMandate

        sending.withdraw(db, profile.id, user.id)

        db.execute(delete(HouseholdMandate).where(HouseholdMandate.profile_id == profile.id))
    if not profile.authorized or profile.suspended:
        from app import visits

        visits.stop(db, pid=profile.id)
    if changed_scope:
        profile.policy_version += 1
    audit(db, user.id, profile.id, "profile.updated")
    db.flush()


@router.post("/profile")
def edit_profile(
    body: ProfileUpdate,
    user: User = Depends(current_user),
    db: Session = Depends(get_db, scope="function"),
) -> dict:
    profile = access(db, user, body.profile_id, owner_only=True)
    if body.identifiers is not None and body.policy_version is None and not settings.demo:
        raise HTTPException(422, "Include the current policy version when editing identifiers")
    save_profile(
        db,
        user,
        profile,
        body.model_dump(exclude_unset=True, exclude={"profile_id", "policy_version"}),
        expected_policy=body.policy_version,
    )
    state = profile_state(db, user, profile)
    state["vault_loaded"] = settings.demo
    if not settings.demo:
        state["identifiers"] = []
    return state


@router.post("/delegate")
def delegate(
    body: Delegate,
    user: User = Depends(current_user),
    db: Session = Depends(get_db, scope="function"),
) -> dict:
    profile = access(db, user, body.profile_id, owner_only=True)
    if not body.username.isprintable():
        raise HTTPException(404, "Household account unavailable")
    account = db.scalar(
        select(User)
        .join(Profile, Profile.owner_id == User.id)
        .where(
            User.username == body.username.strip().lower(),
            User.id != user.id,
            Profile.synthetic == settings.demo,
        )
    )
    if not account:
        raise HTTPException(404, "Household account unavailable")
    existing = db.get(Delegation, (profile.id, account.id))
    if body.grant and not existing:
        db.add(Delegation(profile_id=profile.id, user_id=account.id))
        audit(db, user.id, profile.id, "delegation.granted", account.id)
    elif not body.grant and existing:
        db.delete(existing)
        audit(db, user.id, profile.id, "delegation.revoked", account.id)
    db.flush()
    return {"ok": True}


@router.post("/profile/delete")
def erase_profile(
    body: Erase, user: User = Depends(current_user), db: Session = Depends(get_db, scope="function")
) -> dict:
    from app.models import Installation

    profile = access(db, user, body.profile_id, owner_only=True)
    reauthenticate(db, user, body)
    # A cascading delete also locks scheduled jobs. Serialize with scheduler.finish
    # before obtaining the profile row, so the two paths cannot invert lock order.
    db.scalar(select(Installation).where(Installation.id == 1).with_for_update())
    db.refresh(profile, with_for_update=True)
    from app import sending

    sending.withdraw(db, profile.id, user.id)
    # Profile-owned rows cascade. Audit contains opaque IDs and is retained.
    db.delete(profile)
    db.flush()
    audit(db, user.id, profile.id, "profile.erased")
    replacement = new_profile(db, user, authorized=False)
    return {"profile_id": replacement.id}
