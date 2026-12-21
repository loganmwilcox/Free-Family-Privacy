"""All migration inputs here are invented fixtures for a generic interchange."""

import base64
import hashlib
import io
import json
import secrets
import subprocess
import sys

import pytest
from fastapi import HTTPException, UploadFile
from PIL import Image, PngImagePlugin
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject
from pypdf.generic import NameObject as Name
from sqlalchemy import select

from app import migration, operations
from app.auth import create_user
from app.cases import Case
from app.db import Audit, now
from app.identity import Delegation, Profile
from app.migration import DAY, MAX_BYTES, Batch, Evidence, Mapping, Ref
from tools import import_documents

CSV = b"""Vendor,Result,Profile URL,Date,Verification,Discard
Atlas Search,Exposed,https://atlas.test/x,2025-01-01,,unused-private-cell
Atlas Search,Exposed,https://ATLAS.test/x,2025-01-01,,unused-private-cell
Atlas Search,Exposed,https://atlas.test/y,2025-01-01,,unused-private-cell
Beacon Data,Removed,https://beacon.test/q,2025-03-01,Verified,
Missing Brand,Pending,,,,
"""


def staged(db, user, profile, raw=CSV):
    operations.installation(db, create=True)
    file = UploadFile(file=io.BytesIO(raw), filename="ignored.private")
    result = migration.stage(file, profile.id, db, user)
    fields = result["mapping"]
    if "Vendor" in result["columns"]:
        fields["broker"] = "Vendor"
    return Mapping(profile_id=profile.id, import_id=result["import_id"], mapping=fields)


def test_schema_preview_and_rollback(db, adult, profile):
    data = staged(db, adult, profile)
    row = db.get(Batch, data.import_id)
    assert "Atlas Search" not in row.payload and "unused-private-cell" not in row.payload
    with pytest.raises(HTTPException) as failure:
        migration.commit(data, db, adult)
    assert failure.value.status_code == 409
    staged_state = migration.import_state(db, profile, [])
    assert not staged_state["claims"] and staged_state["history"][0]["status"] == "staged"
    preview = migration.preview(data, db, adult)
    assert (
        preview["duplicates"] == 1 and preview["recognized"] == 3 and preview["unrecognized"] == 1
    )
    altered = data.model_copy(update={"mapping": {"broker": "Vendor"}})
    with pytest.raises(HTTPException):
        migration.commit(altered, db, adult)
    committed = migration.commit(data, db, adult)
    assert committed == migration.commit(data, db, adult)
    assert "unused-private-cell" not in json.dumps(row.content())
    assert "unused-private-cell" not in json.dumps(migration.import_state(db, profile, []))
    assert committed["duplicates"] == 1 and committed["status"] == "committed"
    ref = Ref(profile_id=profile.id, import_id=data.import_id)
    origin = migration.provenance(ref, db, adult)
    assert origin["source"]["sha256"] == hashlib.sha256(CSV).hexdigest()
    assert origin["mapping"]["broker"] == "Vendor"
    assert db.scalar(select(Case)) is None
    cases = [
        {"broker_id": "demo-atlas", "exposure": "absent", "verification": "verified"},
        {"broker_id": "demo-beacon", "exposure": "reappeared", "verification": "unverified"},
        {"broker_id": "demo-drift", "exposure": "confirmed", "verification": "limited"},
    ]
    result = migration.import_state(db, profile, cases)
    counts = result["comparison"]
    assert (counts["reported"], counts["recognized"], counts["missing"]) == (3, 2, 1)
    assert counts["unique"] == len(operations.inventory()[0]) - 2
    assert (counts["exposed"], counts["removed"], counts["unclassified"]) == (2, 1, 1)
    assert (counts["conflicts"], counts["verification_gaps"], counts["new_exposures"]) == (2, 1, 2)
    assert result["gaps"] == ["Missing Brand"]
    assert all(c["confidence"] == "name_and_domain" for c in result["claims"] if c["broker_id"])
    cases[1].update(exposure="absent", verification="first_check")
    assert migration.import_state(db, profile, cases)["comparison"]["verification_gaps"] == 1
    cases[1].update(
        verification="verified",
        urls=["https://beacon.test/different"],
        last_valid_at=now(),
        health="healthy",
    )
    assert migration.import_state(db, profile, cases)["comparison"]["verification_gaps"] == 1
    cases[1].update(urls=["https://beacon.test/q"], last_valid_at=1)
    assert migration.import_state(db, profile, cases)["comparison"]["verification_gaps"] == 1
    cases[1].update(last_valid_at=now())
    assert migration.import_state(db, profile, cases)["comparison"]["verification_gaps"] == 0
    again = staged(db, adult, profile)
    another = migration.preview(again, db, adult)
    assert another["duplicates"] == 5 and not another["preview"]
    migration.commit(again, db, adult)
    assert len(migration.import_state(db, profile, [])["claims"]) == 4
    profile.suspended = True
    db.flush()
    assert migration.rollback(ref, db, adult)["status"] == "rolled_back"
    assert migration.rollback(ref, db, adult)["status"] == "rolled_back"
    assert not row.payload and not row.image
    assert not migration.import_state(db, profile, [])["claims"]
    with pytest.raises(HTTPException):
        migration.provenance(ref, db, adult)
    for record in db.scalars(select(Audit)):
        assert "atlas.test" not in str(record.target) + record.event


def test_cross_owner_and_delegation_do_not_grant_import_access(db, adult, profile):
    other = create_user(db, "synthetic-b", secrets.token_urlsafe(24), admin=True)
    own = db.scalar(select(Profile).where(Profile.owner_id == other.id))
    db.add(Delegation(profile_id=profile.id, user_id=other.id))
    data = staged(db, adult, profile)
    ref = Ref(profile_id=profile.id, import_id=data.import_id)
    with pytest.raises(HTTPException):
        staged(db, other, profile)
    for method in (
        migration.preview,
        migration.commit,
        migration.rollback,
        migration.evidence,
        migration.provenance,
    ):
        for pid in (own.id, profile.id):
            with pytest.raises(HTTPException) as error:
                method(data.model_copy(update={"profile_id": pid}), db, other)
            assert error.value.status_code == 404
    assert not migration.import_state(db, own, [])["history"]
    operations.installation(db).stopped = True
    db.flush()
    with pytest.raises(HTTPException):
        migration.preview(data, db, adult)
    migration.rollback(ref, db, adult)


def test_ambiguous_input_and_deadline(db, adult, profile):
    records = [{"Broker": "Beacon Data", "URL": "https://atlas.test/listing"}]
    data = staged(db, adult, profile, json.dumps({"rows": records}).encode())
    result = migration.preview(data, db, adult)["preview"][0]
    assert not result["broker_id"] and result["confidence"] == "needs_review"
    batch = db.get(Batch, data.import_id)
    batch.at = now() - DAY - 10
    with pytest.raises(HTTPException):
        migration.commit(data, db, adult)
    migration.purge(db, profile, now() - 90 * DAY)
    assert not migration.import_state(db, profile, [])["history"]


@pytest.mark.parametrize(
    "raw",
    [
        b"",
        b"\xff",
        b"\x89PNG",
        b"%PDF-1.4",
        b"Name,NAME\nx,y",
        b"Name,\nx,y",
        b"Broker,Status\nx,y,z",
        b'Broker,Status\n"unterminated,record',
        b'{"one": [], "two": []}',
        b'[{"site":"x","site":"y"}]',
        b'[{"site":{"secret":"x"}}]',
        b'["not an object"]',
        b'[{"site":"\\ud800"}]',
        b"Broker,Password\nDemo,private",
        b"broker,__proto__\nx,y",
        b"Name\n" + b"0" * 9,
        b"Broker\n" + b"A" * 2049,
        b"site\n" + b"x\n" * 2501,
        b"[" * 1400,
        b'{"package":"family-privacy-offline-v1","source":"png","source_sha256":"wrong"}',
    ],
)
def test_bad_uploads_are_generic(raw):
    with pytest.raises(HTTPException) as problem:
        migration.inspect_file(raw)
    assert problem.value.status_code == 422 and "private" not in problem.value.detail


def test_file_size_cap():
    with pytest.raises(HTTPException):
        migration.inspect_file(b"a" * (MAX_BYTES + 1))


@pytest.mark.parametrize(
    "value",
    [
        "https://127.0.0.1/test",
        "https://[::1]/",
        "https://host.local/path",
        "https://host.internal/path",
        "https://[invalid",
        "http://atlas.test",
        "https://atlas.test:443/path",
        "https://atlas.test/user?token=secret",
        "https://atlas.test/#user",
        "https://atlas.test@beacon.test/path",
        "https://atlas.test\\@evil.invalid",
        "javascript:alert(1)",
        "file:///foo",
        "https://169.254.169.254/latest",
    ],
)
def test_url_rejections(value):
    with pytest.raises(HTTPException):
        migration._reference(value)


def test_safe_preview_mapping_and_validation(db, adult, profile):
    for row in [
        {"broker": "<script>x"},
        {"broker": "=SUM(1)"},
        {"broker": "Demo", "date": "2050-01-01"},
    ]:
        request = staged(db, adult, profile, json.dumps([row]).encode())
        with pytest.raises(HTTPException):
            migration.preview(request, db, adult)
    for mapping in (
        {"broker": "missing"},
        {"broker": "broker", "url": "broker"},
        {"url": "broker"},
    ):
        with pytest.raises(HTTPException):
            migration.preview(request.model_copy(update={"mapping": mapping}), db, adult)


def convert(args, raw):
    result = subprocess.run(
        [sys.executable, "-I", "-B", "tools/import_documents.py", *args],
        input=raw,
        capture_output=True,
        timeout=10,
        check=True,
    )
    assert not result.stderr
    return result.stdout


def test_redacted_screenshot_encryption_and_sanitization(db, adult, profile):
    image = Image.new("RGBA", (2, 3), (0, 20, 30, 0))
    label = PngImagePlugin.PngInfo()
    label.add_text("PrivateField", "unused-private-cell")
    f = io.BytesIO()
    image.save(f, format="PNG", pnginfo=label)
    raw = f.getvalue()
    with pytest.raises(ValueError):
        import_documents.png(raw, redacted=False, broker="Atlas Search", status="unknown")
    output = convert(["png", "--redacted", "--broker", "Atlas Search", "--status", "removed"], raw)
    assert b"unused-private-cell" not in output
    request = staged(db, adult, profile, output)
    ref = Evidence(profile_id=profile.id, import_id=request.import_id, row=1)
    assert migration.preview(request, db, adult)["preview"][0]["has_screenshot"]
    with pytest.raises(HTTPException):
        migration.evidence(ref, db, adult)
    migration.commit(request, db, adult)
    row = db.get(Batch, request.import_id)
    assert row.image.startswith("v1.") and "gray8" not in row.image
    retrieved = migration.evidence(ref, db, adult)
    final = Image.open(io.BytesIO(base64.b64decode(retrieved["data"])))
    assert final.size == image.size and final.getpixel((0, 0)) == 255 and not final.info
    migration.rollback(ref, db, adult)
    assert not row.image
    with pytest.raises(HTTPException):
        migration.evidence(ref, db, adult)
    for malformed in [
        {"width": 2000, "height": 1, "gray8": "AA=="},
        {"width": 1, "height": 3, "gray8": "AA=="},
        {"width": 1, "height": 1, "gray8": "^"},
    ]:
        with pytest.raises(HTTPException):
            migration.inspect_file(json.dumps(json.loads(output) | {"image": malformed}).encode())


def test_pdf_explicit_delimited_table_and_rejection():
    writer = PdfWriter()
    page = writer.add_blank_page(width=594, height=850)
    font = DictionaryObject(
        {
            Name("/Type"): Name("/Font"),
            Name("/Subtype"): Name("/Type1"),
            Name("/BaseFont"): Name("/Helvetica"),
        }
    )
    page[Name("/Resources")] = DictionaryObject(
        {Name("/Font"): DictionaryObject({Name("/F1"): font})}
    )
    stream = DecodedStreamObject()
    stream.set_data(
        b"BT /F1 12 Tf 10 810 Td (Broker|Status) Tj 0 -24 Td (Atlas Search|removed) Tj ET"
    )
    page[Name("/Contents")] = stream
    raw = io.BytesIO()
    writer.write(raw)
    raw = raw.getvalue()
    result = convert(["pdf", "--delimiter", "|"], raw)
    table, image = migration.inspect_file(result)
    assert table["rows"] == [["Atlas Search", "removed"]] and not image
    assert table["source"]["declared_source_sha256"] == hashlib.sha256(raw).hexdigest()
    assert table["source"]["format"] == "pdf"
    # Active or unrecognized documents stay out of the service.
    with pytest.raises(HTTPException):
        migration.inspect_file(raw)
    with pytest.raises(ValueError):
        import_documents.pdf_lines(b"not a document")


def test_cookie_csrf_multipart_to_comparison_and_rollback(db, client):
    password = secrets.token_urlsafe(32)
    user = create_user(db, "synthetic-upload", password)
    profile = db.scalar(select(Profile).where(Profile.owner_id == user.id))
    db.commit()
    identity = {"profile_id": profile.id}
    upload = {
        "data": identity,
        "files": {"file": ("inventory.private", CSV, "application/octet-stream")},
    }
    assert client.post("/api/import/stage", **upload).status_code == 401
    session = client.post("/api/login", json={"username": user.username, "password": password})
    assert session.status_code == 200
    assert client.post("/api/import/stage", **upload).status_code == 403
    client.headers["X-CSRF-Token"] = session.json()["csrf"]
    staged = client.post("/api/import/stage", **upload)
    assert staged.status_code == 200 and staged.json()["format"] == "csv"
    ref = {**identity, "import_id": staged.json()["import_id"]}
    data = {**ref, "mapping": {**staged.json()["mapping"], "broker": "Vendor"}}
    assert client.post("/api/import/preview", json=data).json()["recognized"] == 3
    assert client.post("/api/import/commit", json=data).status_code == 200
    state = client.get("/api/state")
    assert state.headers["cache-control"] == "no-store"
    assert state.json()["imports"]["comparison"]["missing"] == 1
    assert not state.json()["cases"]
    request = {
        **identity,
        "broker_id": "demo-atlas",
        "action": "delete",
        "received_on": "2025-07-01",
    }
    assert client.post("/api/rights/preview", json=request).json()["basis"] == "voluntary"
    assert client.post("/api/rights/preview", json={**request, "basis": "TN"}).status_code == 422
    tracked = client.post("/api/rights/track", json=request)
    assert tracked.status_code == 200 and tracked.json()["status"] == "open"
    assert (
        client.post(
            "/api/rights/update", json={**identity, "id": tracked.json()["id"], "action": "close"}
        ).status_code
        == 200
    )
    assert client.post("/api/import/rollback", json=ref).status_code == 200
    after = client.get("/api/state").json()
    assert not after["imports"]["claims"] and after["rights"]["tracked"][0]["status"] == "closed"
