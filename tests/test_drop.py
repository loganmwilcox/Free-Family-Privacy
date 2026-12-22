"""No state or broker contact. All dates, identities and dispatch intents are synthetic."""

from dataclasses import replace
from datetime import date, datetime

import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import select

from app import autopilot, courier, drop, operations, routes
from app.db import now
from app.models import DropFiling, Task
from tests import test_autopilot as mail

house = mail.house


@pytest.fixture
def filing(db, house, adult, monkeypatch):
    monkeypatch.setattr(drop, "_today", lambda: date(2026, 12, 22))
    result = drop.record(
        drop.Record(
            profile_id=house.id,
            confirmed_ca_filing=True,
            filed_on="2026-02-01",
            reference="sample-ref",
        ),
        adult,
        db,
    )
    db.commit()
    return result


def test_calendar_checkpoints_are_private_scoped_and_replaced(db, house, adult, filing):
    assert "reference" not in filing
    assert drop.read(house.id, adult, db)["reference"] == "sample-ref"
    assert "sample-ref" not in db.get(DropFiling, house.id).encrypted
    assert "sample-ref" not in str(autopilot.state(house.id, adult, db))
    assert filing["check_45"] == "2026-03-18" and filing["verify_90"] == "2026-05-02"
    tasks = operations.tasks(db, house.id)
    assert {t["kind"] for t in tasks} == set(drop.CHECKS)
    for task in tasks:
        assert datetime.fromtimestamp(task["due_at"], drop.ZONE).hour == 9
    body = dict(
        profile_id=house.id,
        revision=filing["revision"],
        confirmed_ca_filing=True,
        filed_on="2026-11-28",
    )
    updated = drop.record(drop.Record(**body), adult, db)
    assert updated["check_45"] == "2027-01-12" and not updated["can_review"]
    assert len(operations.tasks(db, house.id)) == 2
    with pytest.raises(HTTPException):
        drop.remove(drop.Current(profile_id=house.id, revision=filing["revision"]), adult, db)
    drop.remove(drop.Current(profile_id=house.id, revision=updated["revision"]), adult, db)
    assert not operations.tasks(db, house.id)
    assert db.scalar(select(Task)) is None and not drop.read(house.id, adult, db)


def test_record_requires_explicit_valid_filing(db, house, adult, monkeypatch):
    monkeypatch.setattr(drop, "_today", lambda: date(2026, 12, 22))
    for changes in (
        {"filed_on": "2026-12-23"},
        {"filed_on": "2026-02-30"},
        {"filed_on": "2025-01-01"},
        {"confirmed_ca_filing": False},
        {"confirmed_ca_filing": 1},
        {"reference": "<script>"},
    ):
        with pytest.raises((HTTPException, ValidationError)):
            drop.record(
                drop.Record(
                    **(
                        {
                            "profile_id": house.id,
                            "confirmed_ca_filing": True,
                            "filed_on": "2026-01-01",
                        }
                        | changes
                    )
                ),
                adult,
                db,
            )
    assert not drop.read(house.id, adult, db)


def test_draft_requires_registered_broker_and_an_observation_after_check(
    db, house, adult, filing, monkeypatch
):
    body = dict(
        profile_id=house.id,
        revision=filing["revision"],
        broker_id="beenverified",
        still_visible=True,
    )
    with pytest.raises(HTTPException):
        drop.complaint(drop.Complaint(**(body | {"broker_id": "spokeo"})), adult, db)
    with pytest.raises(HTTPException):
        drop.complaint(drop.Complaint(**(body | {"still_visible": False})), adult, db)
    draft = drop.complaint(drop.Complaint(**body), adult, db)
    assert "sample-ref" not in str(draft) and "2026-02-01" in draft["body"]
    monkeypatch.setattr(drop, "_today", lambda: date(2026, 5, 2))
    with pytest.raises(HTTPException):
        drop.complaint(drop.Complaint(**body), adult, db)
    assert not mail.requests(db)


@pytest.fixture
def plan(db, house, monkeypatch):
    book = {
        group: routes.Route(
            group,
            f"privacy@{group}.test",
            group,
            (group,),
            (group,),
            0,
            (1,) if group == "filed" else (),
        )
        for group in routes.DEFAULT_GROUPS
    }
    monkeypatch.setattr(routes, "book", lambda: book)
    mail.connect(db, house.id)
    return mail.body(
        house,
        groups=list(routes.DEFAULT_GROUPS),
        jurisdiction="CA",
        include_new=True,
        skip_drop_filed=True,
    )


def test_skip_requires_current_filing_and_ca_recurring_scope(db, adult, plan):
    with pytest.raises(HTTPException):
        autopilot.preview(autopilot.Plan(**plan), adult, db)


def test_drop_filter_binds_route_digest_and_refuses_stale_delivery(db, house, adult, filing, plan):
    for changes in ({"jurisdiction": "TN"}, {"pilot": ["filed"]}, {"groups": ["filed"]}):
        with pytest.raises(HTTPException):
            autopilot.preview(autopilot.Plan(**(plan | changes)), adult, db)
    ordinary = plan | {"skip_drop_filed": False}
    old = autopilot.preview(autopilot.Plan(**ordinary), adult, db)
    assert old["recipients"] == 3
    autopilot.enable(autopilot.Approve(**ordinary, token=old["token"]), adult, db)
    assert len(mail.requests(db)) == 3
    preview = autopilot.preview(autopilot.Plan(**plan), adult, db)
    assert preview["token"] != old["token"] and preview["recipients"] == 2
    with pytest.raises(HTTPException):
        autopilot.enable(autopilot.Approve(**plan, token=old["token"]), adult, db)
    autopilot.enable(autopilot.Approve(**plan, token=preview["token"]), adult, db)
    db.commit()
    assert {r.route_id for r in mail.requests(db)} == {"listed", "corroborated"}
    saved, fields, sender = autopilot.standing(db, house)
    assert autopilot.digest(fields, sender, saved | {"skip_drop_filed": False}) != saved["digest"]
    book = routes.book()
    book["added"] = replace(book["filed"], id="added", brokers=("new",))
    assert set(autopilot.allowed_routes(saved)) == {"listed", "corroborated"}
    intent = courier.claim(house.id, now() + 1)
    assert intent
    drop.remove(drop.Current(profile_id=house.id, revision=filing["revision"]), adult, db)
    db.commit()
    with pytest.raises(courier.Withdrawn):
        courier._authorize_delivery(house.id, intent)
    assert not courier.claim(house.id, now() + 3600)
    assert autopilot.overview(db, house)["review"]
    drop.record(
        drop.Record(profile_id=house.id, confirmed_ca_filing=True, filed_on="2026-02-01"), adult, db
    )
    with pytest.raises(HTTPException):
        autopilot.enable(autopilot.Approve(**plan, token=preview["token"]), adult, db)
    with pytest.raises(HTTPException):
        autopilot.standing(db, house)
