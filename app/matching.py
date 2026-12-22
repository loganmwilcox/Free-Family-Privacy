"""Conservative, local-only identity correlation. A match grants no permission."""

import re
import unicodedata
from dataclasses import dataclass
from difflib import SequenceMatcher


@dataclass(frozen=True)
class Match:
    status: str  # confirmed | possible | rejected
    score: int  # explainable sorting aid, never an authorization threshold
    signals: tuple[str, ...]
    conflicts: tuple[str, ...]
    references: tuple[tuple[str, str], ...] = ()


def _text(value: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", str(value)).casefold().split())


def _normalized(kind: str, value: str) -> str:
    value = _text(value)
    if kind == "phone":
        digits = re.sub("[^0-9]", "", value)
        return digits[1:] if len(digits) == 11 and digits.startswith("1") else digits
    if kind in {"name", "address", "city"}:
        return re.sub(r"[,\.]", "", value)
    if kind == "birth_year":
        return value[:4]
    return value


def _current_at(field: dict, year: int | None) -> bool:
    if year is None:
        return True
    return (field.get("from_year") or 0) <= year <= (field.get("to_year") or 9999)


def _names(fields: list[dict], year: int | None) -> set[str]:
    def values(*kinds):
        return {
            _normalized("name", f["value"])
            for f in fields
            if f["kind"] in kinds and _current_at(f, year)
        }

    names = values("name", "previous_name", "spelling", "alias", "maiden_name")
    first = values("first_name", "nickname") | {v for v in values("alias") if " " not in v}
    # Do not synthesize a new legal name by freely combining aliases and former surnames.
    last = values("last_name")
    if len(last) == 1:
        for given in first:
            for middle in values("middle_name") | {""}:
                names.add(_text(f"{given} {middle} {next(iter(last))}"))
    return {name for name in names if len(name.split()) >= 2}


def _inferred_former_name(fields: list[dict], name: str, year: int | None) -> bool:
    """A recombined former surname is a hint, never a confirmed identity."""
    given = {
        _normalized("name", f["value"])
        for f in fields
        if f["kind"] == "first_name" and _current_at(f, year)
    }
    former = {
        _normalized("name", f["value"])
        for f in fields
        if f["kind"] in {"previous_last_name", "maiden_name"} and _current_at(f, year)
    }
    return any(name == f"{first} {last}" for first in given for last in former)


def match(fields: list[dict], row: dict) -> Match:
    """Interpret an untrusted candidate without keeping unrelated people's values.

    Only discovery-authorized identifiers participate. A complete name needs two
    independent corroborators, including an email or a phone with a birth year.
    A historical record date, if supplied by the source, bounds identifier use.
    """
    usable = [f for f in fields if f.get("discover") is True and f.get("value")]
    if any(len(str(value)) > 512 for value in row.values()) or (
        row.get("birth_year") and not re.fullmatch(r"[0-9]{4}", str(row["birth_year"]))
    ):
        return Match("rejected", 0, (), ("malformed",))
    year = row.get("year")
    if year is not None and (type(year) is not int or not 1800 <= year <= 9999):
        return Match("rejected", 0, (), ("invalid_period",))
    name = _normalized("name", row.get("name", ""))
    candidates = _names(usable, year)
    exact = name in candidates
    signals = []
    conflicts = []
    if exact:
        signals.append("full_name")
    elif name and name in _names(usable, None):
        conflicts.append("name_period")
    elif _inferred_former_name(usable, name, year):
        signals.append("inferred_former_name")
    elif (
        len(name.split()) > 1
        and 6 <= len(name) <= 128
        and any(
            SequenceMatcher(None, name, v, autojunk=False).ratio() >= 0.86
            for v in candidates
            if len(v) <= 128
        )
    ):
        signals.append("similar_name")
    else:
        return Match("rejected", 0, (), ("name",))

    weights = {"email": 32, "phone": 28, "address": 22, "birth_year": 18, "city": 5, "state": 3}
    corroborators = set()
    references = []
    score = 40 if exact else 18
    periods = []
    for kind, weight in weights.items():
        value = row.get(kind)
        if not value:
            continue
        comparisons = [
            f
            for f in usable
            if f["kind"] == kind or (kind == "birth_year" and f["kind"] == "birth_date")
        ]
        if not comparisons:
            if kind == "birth_year":
                # Relatives can share a name, home and landline. Without an email match
                # an unverifiable birth year leaves the decision to the owner.
                signals.append("birth_year_unchecked")
            continue
        candidate = _normalized(kind, value)
        matching = [f for f in comparisons if _normalized(kind, f["value"]) == candidate]
        valid = [f for f in matching if _current_at(f, year)]
        if not valid:
            conflicts.append(f"{kind}_period" if matching else kind)
            continue
        if (
            (
                kind == "phone"
                and (
                    not re.fullmatch(r"[0-9]{10,15}", candidate)
                    or not re.fullmatch(r"\+?[0-9.() -]+", _text(value))
                )
            )
            or (kind == "email" and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", candidate))
            or (kind == "birth_year" and not re.fullmatch(r"[0-9]{4}", candidate))
        ):
            conflicts.append(kind)
            continue
        references.extend((kind, f["reference"]) for f in valid if "reference" in f)
        periods.append(valid)
        if kind == "address" and all(f.get("to_year") for f in valid):
            signals.append("historical_address")
        else:
            signals.append(kind)
        if kind not in {"city", "state"}:
            corroborators.add(kind)
        score += weight

    if conflicts:
        return Match("rejected", 0, tuple(signals), tuple(conflicts))
    # A same-name relative may also share both a home and a landline.
    contact = "email" in corroborators or {"phone", "birth_year"} <= corroborators
    strong = exact and contact and len(corroborators) >= 2
    if strong and year is None and any(f.get("from_year") or f.get("to_year") for f in usable):
        # A common interval, if one exists, starts at one of these boundaries.
        # Without a record year, never join unrelated periods of a person's life.
        starts = {f.get("from_year") or 1800 for f in usable}
        if not any(
            all(any(_current_at(f, start) for f in group) for group in periods)
            and name in _names(usable, start)
            for start in starts
        ):
            return Match("rejected", 0, tuple(signals), ("period",))
    return Match(
        "confirmed" if strong else "possible",
        min(99 if strong else 69, score),
        tuple(signals),
        (),
        tuple(references) if strong else (),
    )
