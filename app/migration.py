"""Bounded, owner-scoped import of inert third-party claims, separate from cases.

The service accepts only text. Active document parsers live in a disposable,
network-disabled CLI. A successful import never grants discovery or disclosure.
"""

import base64
import csv
import hashlib
import io
import json
import re
import struct
import unicodedata
import zlib
from collections import defaultdict
from datetime import UTC, date, datetime
from typing import Annotated
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, Form, HTTPException, UploadFile
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy import BigInteger, ForeignKey, Text, select
from sqlalchemy.orm import Mapped, Session, mapped_column

from app.auth import User, current_user
from app.crypto import seal, unseal
from app.db import Base, audit, get_db, now, uid
from app.identity import Profile, access
from app.operations import DAY, guard, inventory

router = APIRouter(prefix="/api/import", tags=["Local migration"])

MAX_BYTES = 4 * 1024**2
MAX_ROWS = 2500
MAX_COLUMNS = 64
MAX_CELLS = 75000
MAX_PROFILE_ROWS = 10000
MAX_ACTIVE_BATCHES = 100
MAX_STAGED = 3
FIELDS = {
    "broker": {"broker", "brokername", "databroker", "name", "company", "site"},
    "url": {"url", "profileurl", "listingurl", "listinglink", "profilelink"},
    "status": {"status", "result", "exposure", "finding", "removalstatus"},
    "date": {"date", "reportdate", "removedon", "removaldate", "observedon"},
    "verification": {"verification", "verified", "verificationstatus", "evidence"},
}
EXPOSED = {"exposed", "found", "listed", "visible", "reappeared", "confirmed exposed"}
REMOVED = {"removed", "deleted", "suppressed", "opted out", "removal confirmed"}
VERIFIED = {"yes", "true", "verified", "confirmed", "verified absent"}
PACKAGE = "family-privacy-offline-v1"


class Batch(Base):
    __tablename__ = "import_batches"
    id: Mapped[str] = mapped_column(primary_key=True)
    profile_id: Mapped[str] = mapped_column(
        ForeignKey("profiles.id", ondelete="CASCADE"), index=True
    )
    at: Mapped[int] = mapped_column(BigInteger, default=now)
    format: Mapped[str]
    status: Mapped[str]
    rows: Mapped[int]
    duplicates: Mapped[int] = mapped_column(default=0)
    # Separate encryption avoids decoding untrusted pixels on normal state reads.
    payload: Mapped[str | None] = mapped_column(Text, deferred=True)
    image: Mapped[str | None] = mapped_column(Text, deferred=True)

    @property
    def context(self):
        return f"import:{self.profile_id}:{self.id}"

    def content(self) -> dict:
        return unseal(self.payload, f"{self.context}:{self.status}")

    def store(self, status: str, data: dict) -> None:
        self.status = status
        self.payload = seal(data, f"{self.context}:{status}")

    def summary(self) -> dict:
        return {
            attr: getattr(self, attr)
            for attr in ("id", "at", "format", "status", "rows", "duplicates")
        }


Key = Annotated[str, StringConstraints(min_length=1, max_length=100)]


class Ref(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)
    profile_id: Key
    import_id: Key


class Mapping(Ref):
    mapping: dict[Key, str] = Field(min_length=1, max_length=len(FIELDS))


class Evidence(Ref):
    row: int = Field(ge=1, le=MAX_ROWS)


def _error(reason: str = "Use a bounded UTF-8 CSV or JSON table with one header per column."):
    # No offending content or parser diagnostics escape into exceptions or logs.
    return HTTPException(422, reason)


def _text(value, limit=2048) -> str:
    if value is None:
        return ""
    if type(value) not in (int, str, bool):
        raise _error()
    text = unicodedata.normalize("NFC", str(value)).strip()
    if len(text) > limit or any(unicodedata.category(c) in {"Cc", "Cf", "Cs"} for c in text):
        raise _error("A value is too long or contains control characters.")
    if re.search(r"(?<![0-9])(?:[0-9]{3}-[0-9]{2}-[0-9]{4}|[0-9]{9}|[0-9]{13,19})(?![0-9])", text):
        raise _error("Remove sensitive identifiers from the input before staging.")
    return text


def _field_key(text: str) -> str:
    return "".join(c for c in text.casefold() if c.isalnum())


def _columns(raw: list[str]) -> list[str]:
    if not 1 <= len(raw) <= MAX_COLUMNS:
        raise _error()
    labels = [_text(name, 100) for name in raw]
    keys = {_field_key(name) for name in labels}
    if "" in keys or len(keys) != len(labels):
        raise _error("Each column must have a distinct non-empty label.")
    for key in keys:
        if key in {
            "constructor",
            "prototype",
            "proto",
            "ssn",
            "dob",
            "passport",
            "creditcard",
            "cardnumber",
            "governmentid",
        } or any(
            word in key for word in ("socialsecurity", "password", "recoverycode", "securityanswer")
        ):
            raise _error("Remove unnecessary sensitive or reserved columns.")
    return labels


def _pixels(image: dict) -> bytes:
    if not isinstance(image, dict) or set(image) != {"width", "height", "gray8"}:
        raise _error("Invalid screenshot package.")
    w, h = image["width"], image["height"]
    if any(type(d) is not int or not 1 <= d <= 1024 for d in (w, h)) or not isinstance(
        image["gray8"], str
    ):
        raise _error("Invalid screenshot dimensions.")
    try:
        raw = base64.b64decode(image["gray8"], validate=True)
    except ValueError:
        raise _error("Invalid screenshot package.") from None
    if len(raw) != w * h:
        raise _error("Invalid screenshot pixel count.")
    return raw


def _png(image: dict) -> str:
    """Encode bounded grayscale pixels into a fresh PNG with no ancillary data."""
    samples = _pixels(image)
    width, height = image["width"], image["height"]
    scanlines = b"".join(b"\0" + samples[i : i + width] for i in range(0, len(samples), width))

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))

    header = struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0)
    clean = (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(scanlines))
        + chunk(b"IEND", b"")
    )
    return base64.b64encode(clean).decode("ascii")


def _json_object(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise _error("Duplicate keys in the JSON input.")
    return obj


def _json_table(text: str, source: dict) -> tuple[list, list, dict | None]:
    data = json.loads(text, object_pairs_hook=_json_object)
    image = None
    if isinstance(data, dict):
        if data.get("package") == PACKAGE:
            kind = data.get("source")
            digest = data.get("source_sha256")
            if (
                kind not in ("pdf", "png")
                or not isinstance(digest, str)
                or not re.fullmatch("[a-f0-9]{64}", digest)
            ):
                raise _error("Invalid offline package.")
            source.update(format=kind, declared_source_sha256=digest)
            if kind == "png":
                image = data.get("image")
                _pixels(image)
            data = data.get("records")
        else:
            tables = [value for value in data.values() if isinstance(value, list)]
            if len(tables) != 1:
                raise _error("Choose one JSON array of flat records.")
            data = tables[0]
    if not isinstance(data, list) or not 1 <= len(data) <= MAX_ROWS or (image and len(data) != 1):
        raise _error()
    headers = {}
    for item in data:
        if not isinstance(item, dict) or not item:
            raise _error("Use flat JSON objects, one per record.")
        headers.update(dict.fromkeys(item))
        if len(headers) > MAX_COLUMNS or len(headers) * len(data) > MAX_CELLS:
            raise _error("Too many columns or cells.")
    return (
        _columns(list(headers)),
        [[_text(item.get(field)) for field in headers] for item in data],
        image,
    )


def _csv_table(text: str) -> tuple[list, list]:
    # Explicit delimiters avoid heuristic parsing of arbitrary documents.
    first = text.partition("\n")[0]
    delimiter = "\t" if "\t" in first and "," not in first else ","
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter, strict=True)
    columns = _columns(next(reader, []))
    if len(columns) == 1 and _field_key(columns[0]) not in FIELDS["broker"]:
        raise _error("Use a broker column or a delimited table.")
    rows = []
    for row in reader:
        if not row:
            continue
        if len(row) != len(columns):
            raise _error("Rows must have the same number of fields as the header.")
        if len(rows) >= MAX_ROWS or (len(rows) + 1) * len(columns) > MAX_CELLS:
            raise _error("Too many rows or cells.")
        rows.append([_text(value) for value in row])
    if not rows:
        raise _error("No records to import.")
    return columns, rows


def inspect_file(raw: bytes) -> tuple[dict, dict | None]:
    if not raw or len(raw) > MAX_BYTES:
        raise _error("Choose a non-empty file of at most 4 MiB.")
    if raw.lstrip().startswith((b"%PDF", b"\x89PNG", b"\xff\xd8")):
        raise _error("Use the isolated offline converter for PDF reports or redacted PNGs.")
    source = {"sha256": hashlib.sha256(raw).hexdigest()}
    try:
        text = raw.decode("utf-8-sig")
        if text.lstrip().startswith(("{", "[")):
            source["format"] = "json"
            columns, rows, image = _json_table(text, source)
        else:
            source["format"] = "csv"
            columns, rows = _csv_table(text)
            image = None
    except (ValueError, csv.Error, RecursionError):
        raise _error() from None
    suggestions = {}
    for field, keys in FIELDS.items():
        candidates = [name for name in columns if _field_key(name) in keys]
        if len(candidates) == 1:
            suggestions[field] = candidates[0]
    return {"source": source, "columns": columns, "rows": rows, "suggestions": suggestions}, image


def _reference(value: str) -> tuple[str, str | None]:
    """Inert references only. Never fetch, resolve, render links or retain tokens."""
    if not value:
        return "", None
    if re.search(r'[\s\\?#<>"@]', value):
        raise _error("Use HTTPS listing URLs without credentials, query strings or fragments.")
    try:
        url = urlsplit(value)
        host = url.hostname or ""
    except ValueError:
        raise _error("Invalid listing URL.") from None
    if (
        url.scheme != "https"
        or url.netloc.lower() != host
        or len(host) > 253
        or not re.fullmatch(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}", host)
        or host.rsplit(".", 1)[1]
        in {"localhost", "local", "internal", "lan", "home", "arpa", "onion", "localdomain"}
    ):
        raise _error("Use a public HTTPS listing URL.")
    return f"https://{host}{url.path or '/'}", host.removeprefix("www.")


def _index(catalog: dict) -> dict[str, set[str]]:
    names = defaultdict(set)
    for bid, row in catalog.items():
        for name in [row["name"], *row.get("aliases", [])]:
            names[_field_key(name)].add(bid)
    return names


def _match(name: str, host: str | None, catalog: dict, index: dict) -> tuple[str | None, str]:
    """Require unambiguous agreement, including aliases and optional local overlays."""
    options = index.get(_field_key(name), set())
    if host:
        options = {bid for bid in options if host in catalog[bid]["domains"]}
    if len(options) != 1:
        return None, "needs_review"
    return next(iter(options)), "name_and_domain" if host else "name_only"


def _claim(record: dict, number: int, catalog: dict, index: dict, has_image: bool) -> dict:
    name = record["broker"]
    if (
        not _field_key(name)
        or len(name) > 160
        or any(len(record[key]) > 100 for key in ("status", "verification"))
    ):
        raise _error(f"Review the broker name and short status labels on row {number}.")
    if any(
        value.startswith(("=", "+", "-", "@")) or "<" in value or ">" in value
        for value in record.values()
    ):
        raise _error(f"Remove markup or formulas on row {number}.")
    if record["date"]:
        try:
            day = date.fromisoformat(record["date"])
            if day.isoformat() != record["date"] or day > datetime.fromtimestamp(now(), UTC).date():
                raise ValueError
        except ValueError:
            raise _error(
                f"Use a past or current date in YYYY-MM-DD format on row {number}."
            ) from None
    url, host = _reference(record["url"])
    broker_id, confidence = _match(name, host, catalog, index)
    return {
        **record,
        "url": url,
        "row": number,
        "broker_id": broker_id,
        "confidence": confidence,
        "has_screenshot": has_image,
    }


def _key(record: dict) -> tuple:
    return (
        record["broker_id"] or "?" + record["broker"].casefold(),
        record["url"],
        record["date"],
        record["status"].casefold(),
        record["verification"].casefold(),
        record.get("image_digest"),
    )


def _batches(db: Session, profile: Profile):
    return db.scalars(
        select(Batch).where(Batch.profile_id == profile.id).order_by(Batch.at.desc(), Batch.id)
    ).all()


def _claims(batches: list[Batch]) -> list[dict]:
    return [
        {**claim, "import_id": batch.id}
        for batch in batches
        if batch.status == "committed"
        for claim in batch.content()["claims"]
    ]


def _mapped(data: Mapping, table: dict, previous: list[dict]) -> dict:
    fields = {k: v for k, v in data.mapping.items() if v}
    if (
        not fields.get("broker")
        or fields.keys() - FIELDS.keys()
        or len(fields) != len(set(fields.values()))
        or set(fields.values()) - set(table["columns"])
    ):
        raise _error("Map one broker column and use each selected column once.")
    positions = {k: table["columns"].index(v) for k, v in fields.items()}
    catalog = inventory()[0]
    names = _index(catalog)
    known = {_key(item) for item in previous}
    claims = []
    for number, row in enumerate(table["rows"], 1):
        record = {key: row[positions[key]] if key in fields else "" for key in FIELDS}
        image = table["source"]["format"] == "png"
        claim = _claim(record, number, catalog, names, image)
        if image:
            claim["image_digest"] = table["source"]["image_digest"]
        key = _key(claim)
        if key not in known:
            known.add(key)
            claims.append(claim)
    if len(claims) + len(previous) > MAX_PROFILE_ROWS:
        raise _error("The active import limit is 10,000 claims. Roll back old imports first.")
    return {"claims": claims, "mapping": fields, "source": table["source"]}


def _compare(claims: list[dict], cases: list[dict]) -> dict:
    """Treat conflicts as review leads. Count verification gaps at listing granularity."""

    available = set(inventory()[0])
    recognized = {c["broker_id"] for c in claims} & available
    gaps = {c["broker"].casefold(): c["broker"] for c in claims if c["broker_id"] not in available}
    visible = {c["broker_id"] for c in cases if c["exposure"] in {"confirmed", "reappeared"}}
    absent = {
        c["broker_id"]
        for c in cases
        if c["exposure"] == "absent" and c["verification"] == "verified"
    } - visible
    exposures = [c for c in claims if c["status"].casefold() in EXPOSED]
    removals = [c for c in claims if c["status"].casefold() in REMOVED]
    previously_visible = {c["broker_id"] for c in exposures}
    previously_removed = {c["broker_id"] for c in removals}
    conflicts = (previously_removed & visible) | (previously_visible & absent)
    verified_dates = {}
    for case in cases:
        if (
            case["broker_id"] not in absent
            or case.get("health") != "healthy"
            or not case.get("last_valid_at")
        ):
            continue
        day = datetime.fromtimestamp(case["last_valid_at"], UTC).date().isoformat()
        for url in case.get("urls", []):
            verified_dates[case["broker_id"], url] = day
    verification_gaps = 0
    for claim in claims:
        status = claim["status"].casefold()
        if status in REMOVED or (
            status not in EXPOSED and claim["verification"].casefold() in VERIFIED
        ):
            day = verified_dates.get((claim["broker_id"], claim["url"]))
            if not claim["date"] or not day or day < claim["date"]:
                verification_gaps += 1
                claim["verification_gap"] = True
    comparison = {
        "reported": len(recognized) + len(gaps),
        "recognized": len(recognized),
        "missing": len(gaps),
        "unique": len(available - recognized),
        "exposed": len(exposures),
        "removed": len(removals),
        "new_exposures": len(visible - previously_visible),
        "conflicts": len(conflicts),
        "verification_gaps": verification_gaps,
        "unclassified": len(claims) - len(exposures) - len(removals),
    }
    return {
        "comparison": comparison,
        "conflict_ids": sorted(conflicts),
        "new_exposure_ids": sorted(visible - previously_visible),
        "gaps": sorted(gaps.values(), key=str.casefold),
    }


def import_state(db: Session, profile: Profile, cases: list[dict]) -> dict:
    """Caller must authorize owner access. No input from this function enters case state."""
    batches = _batches(db, profile)
    claims = _claims(batches)
    return {
        "history": [batch.summary() for batch in batches],
        **_compare(claims, cases),
        "claims": claims,
    }


def _get(db: Session, profile: Profile, data: Ref) -> Batch:
    batch = db.scalar(
        select(Batch)
        .where(Batch.id == data.import_id, Batch.profile_id == profile.id)
        .with_for_update()
    )
    if not batch:
        raise HTTPException(404, "Import not found.")
    return batch


@router.post("/stage")
def stage(
    file: UploadFile,
    profile_id: Annotated[str, Form(max_length=100)],
    db: Session = Depends(get_db, scope="function"),
    user: User = Depends(current_user),
):
    profile = guard(db, access(db, user, profile_id, owner_only=True))
    existing = _batches(db, profile)
    if (
        sum(b.status == "staged" for b in existing) >= MAX_STAGED
        or sum(b.status == "committed" for b in existing) >= MAX_ACTIVE_BATCHES
    ):
        raise HTTPException(409, "Finish or roll back an existing import first.")
    table, image = inspect_file(file.file.read(MAX_BYTES + 1))
    batch = Batch(
        id=uid(),
        profile_id=profile.id,
        at=now(),
        format=table["source"]["format"],
        rows=len(table["rows"]),
    )
    if image:
        table["source"]["image_digest"] = hashlib.sha256(_pixels(image)).hexdigest()
        batch.image = seal(image, batch.context + ":image")
    batch.store("staged", table)
    db.add(batch)
    audit(db, user.id, profile.id, "import.staged", batch.id)
    return {
        "import_id": batch.id,
        "format": batch.format,
        "columns": table["columns"],
        "rows": batch.rows,
        "preview": [dict(zip(table["columns"], row, strict=True)) for row in table["rows"][:5]],
        "mapping": table["suggestions"],
    }


def _review(data: Mapping, db: Session, user: User, *, commit: bool) -> dict:
    profile = guard(db, access(db, user, data.profile_id, owner_only=True))
    batch = _get(db, profile, data)
    if commit and batch.status == "committed":
        if batch.content()["mapping"] == {k: v for k, v in data.mapping.items() if v}:
            return batch.summary()
        raise HTTPException(409, "This import has already been committed with another mapping.")
    if batch.status != "staged" or batch.at <= now() - DAY:
        raise HTTPException(409, "This staged import is no longer active.")
    table = batch.content()
    batches = _batches(db, profile)
    payload = _mapped(data, table, _claims(batches))
    check = hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    claims = payload["claims"]
    duplicates = batch.rows - len(claims)
    if not commit:
        table["review"] = check
        batch.store("staged", table)
        recognized = sum(bool(claim["broker_id"]) for claim in claims)
        return {
            "rows": batch.rows,
            "duplicates": duplicates,
            "recognized": recognized,
            "unrecognized": len(claims) - recognized,
            "preview": claims[:10],
        }
    if table.get("review") != check:
        raise HTTPException(409, "Preview this mapping and current matches before importing.")
    if sum(b.status == "committed" for b in batches) >= MAX_ACTIVE_BATCHES:
        raise HTTPException(409, "Roll back an old import first.")
    batch.duplicates = duplicates
    batch.at = now()
    batch.store("committed", payload)
    if not claims:
        batch.image = None
    audit(db, user.id, profile.id, "import.committed", batch.id)
    return batch.summary()


@router.post("/preview")
def preview(
    data: Mapping,
    db: Session = Depends(get_db, scope="function"),
    user: User = Depends(current_user),
):
    return _review(data, db, user, commit=False)


@router.post("/commit")
def commit(
    data: Mapping,
    db: Session = Depends(get_db, scope="function"),
    user: User = Depends(current_user),
):
    return _review(data, db, user, commit=True)


@router.post("/rollback")
def rollback(
    data: Ref, db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)
):
    profile = access(db, user, data.profile_id, owner_only=True)
    batch = _get(db, profile, data)
    if batch.status != "rolled_back":
        batch.payload = batch.image = None
        batch.status = "rolled_back"
        audit(db, user.id, profile.id, "import.rolled_back", batch.id)
    return batch.summary()


@router.post("/evidence")
def evidence(
    data: Evidence,
    db: Session = Depends(get_db, scope="function"),
    user: User = Depends(current_user),
):
    profile = access(db, user, data.profile_id, owner_only=True)
    batch = _get(db, profile, data)
    if batch.status != "committed" or data.row != 1 or not batch.image:
        raise HTTPException(404, "Image not found.")
    image = unseal(batch.image, batch.context + ":image")
    audit(db, user.id, profile.id, "import.evidence_viewed", batch.id)
    return {"mime": "image/png", "data": _png(image)}


@router.post("/provenance")
def provenance(
    data: Ref, db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)
):
    profile = access(db, user, data.profile_id, owner_only=True)
    batch = _get(db, profile, data)
    if batch.status != "committed":
        raise HTTPException(404, "Committed import not found.")
    content = batch.content()
    return {**batch.summary(), "source": content["source"], "mapping": content["mapping"]}


def purge(db: Session, profile: Profile, cutoff: int) -> None:
    for batch in _batches(db, profile):
        if batch.at < cutoff or (batch.status == "staged" and batch.at <= now() - DAY):
            db.delete(batch)
