"""Owner-controlled, offline Tennessee and voluntary timelines."""

import secrets
from datetime import date

import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import select

from app import operations, rights
from app.auth import create_user
from app.db import now
from app.identity import Delegation
from app.rights import TN, RequestPlan, RightsRecord, Update


@pytest.fixture(autouse=True)
def calendar(monkeypatch):
    monkeypatch.setattr(rights, "_today", lambda: date(2026, 7, 1))


def request_plan(**updates):
    return RequestPlan(
        **({"profile_id": "synthetic", "broker_id": "demo-atlas", "action": "access"} | updates)
    )


def test_no_automatic_statutory_claim():
    for action in set(rights.ACTIONS) - {"appeal"}:
        view = rights.plan(request_plan(action=action))
        assert "voluntary" in view["draft"]
        assert "Tennessee" not in view["draft"]
        assert not view["escalation"]
        assert view["due_on"] is None and view["remind_on"] is None
    receipt = rights.plan(request_plan(received_on="2026-05-01"))
    assert receipt["due_on"] == "2026-05-31"
    assert "household reminder" in " ".join(receipt["notes"])
    with pytest.raises(ValidationError):
        request_plan(basis="CA")
    with pytest.raises(HTTPException):
        rights.plan(request_plan(action="unknown"))


@pytest.mark.parametrize("missing", list(TN.requirements))
def test_all_tennessee_conditions_required(missing):
    with pytest.raises(HTTPException):
        rights.plan(
            request_plan(basis="TN", checks=[key for key in TN.requirements if key != missing])
        )


@pytest.mark.parametrize("bad", ["2025-06-30", "2026-06-31", "2026-07-02"])
def test_request_timing_fails_closed(bad):
    with pytest.raises(HTTPException):
        rights.plan(request_plan(basis="TN", checks=list(TN.requirements), received_on=bad))


def test_rights_and_appeal_are_distinct():
    details = dict(basis="TN", checks=list(TN.requirements), received_on="2025-07-01")
    request = rights.plan(request_plan(**details))
    assert "Tennessee" in request["draft"]
    assert (request["due_on"], request["remind_on"]) == ("2025-08-15", "2025-08-08")
    with pytest.raises(HTTPException):
        rights.plan(request_plan(action="appeal", **details))
    details["checks"].append("denial")
    appeal = rights.plan(request_plan(action="appeal", **details))
    assert appeal["due_on"] == "2025-08-30"
    assert "attorney general" in " ".join(appeal["escalation"])


def test_tracking_extension_and_cleanup(db, adult, profile):
    operations.installation(db, create=True)
    data = request_plan(
        profile_id=profile.id, basis="TN", checks=list(TN.requirements), received_on="2026-05-20"
    )
    first = rights.track(data, db, adult)
    assert first == rights.track(data, db, adult)
    state = rights.rights_state(db, profile)
    assert state["tracked"] == [first] == state["reminders"]
    row = db.get(RightsRecord, first["id"])
    assert first["broker_id"] not in row.payload
    task = operations.task(db, profile.id, "deadline", first["broker_id"], reference=first["id"])
    key = dict(profile_id=profile.id, id=first["id"], action="extend")
    for day, reason in [("2026-05-01", True), ("2026-05-26", False), ("2026-07-02", True)]:
        with pytest.raises(HTTPException):
            rights.update(Update(**key, notice_on=day, reason_given=reason), db, adult)
    extension = Update(**key, notice_on="2026-06-30", reason_given=True)
    extended = rights.update(extension, db, adult)
    assert extended["due_on"] == "2026-08-18" and extended["extended"]
    assert not rights.rights_state(db, profile)["reminders"]
    assert task.completed_at and not task.active_key
    with pytest.raises(HTTPException):
        rights.update(extension, db, adult)
    rights.purge(db, profile, now() + 1)
    assert rights.rights_state(db, profile)["tracked"]
    denial = rights.update(Update(**(key | {"action": "deny"})), db, adult)
    assert denial["status"] == "denied"
    rights.purge(db, profile, now() + 1)
    assert not db.scalar(select(RightsRecord))


def test_appeal_and_voluntary_periods_have_no_extension(db, adult, profile):
    operations.installation(db, create=True)
    for fields in [{}, {"basis": "TN", "action": "appeal", "checks": [*TN.requirements, "denial"]}]:
        data = request_plan(profile_id=profile.id, received_on="2025-08-01", **fields)
        item = rights.track(data, db, adult)
        with pytest.raises(HTTPException):
            rights.update(
                Update(
                    profile_id=profile.id,
                    id=item["id"],
                    action="extend",
                    reason_given=True,
                    notice_on="2025-08-10",
                ),
                db,
                adult,
            )


def test_household_delegate_cannot_draft_or_close(db, adult, profile):
    operations.installation(db, create=True)
    other = create_user(db, "synthetic2", secrets.token_urlsafe(24), admin=True)
    db.add(Delegation(profile_id=profile.id, user_id=other.id))
    data = request_plan(profile_id=profile.id, received_on="2026-05-20")
    item = rights.track(data, db, adult)
    for method in (rights.track, rights.preview):
        with pytest.raises(HTTPException) as exc:
            method(data, db, other)
        assert exc.value.status_code == 404
    with pytest.raises(HTTPException):
        rights.update(Update(profile_id=profile.id, id=item["id"], action="close"), db, other)
    with pytest.raises(HTTPException):
        rights.track(request_plan(profile_id=profile.id), db, adult)
    with pytest.raises(HTTPException):
        rights.preview(request_plan(profile_id=profile.id, broker_id="unknown"), db, adult)
    profile.suspended = True
    db.flush()
    with pytest.raises(HTTPException):
        rights.preview(data, db, adult)
