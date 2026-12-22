"""Consent, pilot scope and encrypted setup checkpoints. Synthetic, no internet."""

import json
from dataclasses import replace

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app import autopilot, courier, identity, routes
from app.autopilot import Approve, Grant, Mailbox, Plan, Setup
from app.crypto import seal
from app.db import now
from app.operations import DAY
from tests.test_autopilot import SENDER, body, connect, requests

pytest_plugins = ["tests.test_autopilot"]


@pytest.fixture()
def choices(db, house, monkeypatch):
    """A tiny release route book with exact and overlapping contacts."""
    book = {
        key: routes.Route(
            key,
            f"desk@{key}.test",
            "listed" if key == "directory" else "filed",
            ("alpha" if key == "duplicate" else key,),
            (key.capitalize(),),
            0,
            () if key == "directory" else (1,),
        )
        for key in ("alpha", "beta", "gamma", "delta", "duplicate", "directory")
    }
    monkeypatch.setattr(routes, "book", lambda: book)
    connect(db, house.id)
    return body(house, kinds=("first_name", "last_name"), pilot=["alpha"])


def activate(db, adult, choices):
    plan = Plan(**choices)
    result = autopilot.preview(plan, adult, db)
    autopilot.enable(Approve(**choices, token=result["token"]), adult, db)
    db.commit()
    return result


def test_pilot_reviews_exact_contacts_and_one_letter_each(db, house, adult, choices):
    result = activate(db, adult, choices | {"pilot": ["beta", "alpha"]})
    assert result["recipients"] == 2 and result["reminder_days"] is None
    assert {r["mailbox"] for r in result["destinations"]} == {"desk@alpha.test", "desk@beta.test"}
    for item in result["destinations"]:
        assert item["names"][0] in item["letter"] and SENDER in item["letter"]
        assert "Testville" not in item["letter"]
    assert {r.route_id for r in requests(db)} == {"alpha", "beta"}
    out = []
    start = now()
    for offset in (0, 300, 600, 46 * DAY, 366 * DAY):
        courier.send_one(house.id, at=start + offset, transport=lambda _, msg: out.append(msg))
    assert [m["To"] for m in out] == ["desk@alpha.test", "desk@beta.test"]
    db.expire_all()
    plan, _, _ = autopilot.standing(db, house)
    assert not plan["include_new"] and not plan["summary"]
    assert not autopilot.enqueue(db, house, plan, start + 366 * DAY)
    assert not autopilot.allowed_routes(plan | {"include_new": True}).keys() - {"alpha", "beta"}
    assert len(requests(db)) == 2


@pytest.mark.parametrize(
    "changes",
    [
        {"pilot": []},
        {"pilot": ["alpha", "beta", "gamma", "delta"]},
        {"pilot": ["alpha", "alpha"]},
        {"pilot": ["alpha", "duplicate"]},
        {"pilot": ["directory"]},
        {"pilot": ["missing"]},
        {"pilot": ["forged@recipient.test"]},
        {"groups": ["filed", "listed"]},
        {"include_new": True},
    ],
)
def test_pilot_cannot_expand_or_target_unreviewed_mail(db, adult, choices, changes):
    with pytest.raises((HTTPException, ValidationError)):
        autopilot.preview(Plan(**(choices | changes)), adult, db)
    assert not requests(db)


@pytest.mark.parametrize("change", ["expand", "swap", "replace_sender", "changed_route"])
def test_review_binds_pilot_scope_sender_and_recipients(db, adult, house, choices, change):
    token = autopilot.preview(Plan(**choices), adult, db)["token"]
    if change == "expand":
        choices.pop("pilot")
    elif change == "swap":
        choices["pilot"] = ["beta"]
    elif change == "replace_sender":
        box = db.get(Mailbox, house.id)
        config = autopilot.mailbox_settings(box)
        box.revision = "replacement"
        box.encrypted = seal(config, f"mailbox:{house.id}:{box.revision}")
    else:
        book = routes.book()
        book["alpha"] = replace(book["alpha"], names=("New controller",))
    with pytest.raises(HTTPException) as stale:
        autopilot.enable(Approve(**choices, token=token), adult, db)
    assert stale.value.status_code == 409
    assert not requests(db)


def test_changed_route_is_held_during_pilot_and_before_delivery(db, house, adult, choices):
    activate(db, adult, choices)
    intent = courier.claim(house.id, now())
    assert intent
    book = routes.book()
    book["alpha"] = replace(book["alpha"], filings=(5,))
    with pytest.raises(courier.Withdrawn):
        courier._authorize_delivery(house.id, intent)
    db.expire_all()
    assert autopilot.overview(db, house)["held_routes"] == 1


def test_same_sender_reconnected_does_not_restart_dispatch(db, house, adult, choices):
    activate(db, adult, choices)
    autopilot.connect(
        autopilot.Connect(
            profile_id=house.id, address=SENDER, password="new-synthetic-secret", provider="gmail"
        ),
        adult,
        db,
    )
    db.flush()
    db.get(Mailbox, house.id).status = "ok"
    db.commit()
    assert not courier.claim(house.id, now() + DAY)
    assert autopilot.overview(db, house)["review"]


def test_draft_resumes_without_authorizing_and_disappears_after_edit(db, house, adult, choices):
    draft = Plan(**choices)
    assert autopilot.setup(Setup(profile_id=house.id, action="save", draft=draft), adult, db)
    db.commit()
    db.expire_all()
    state = autopilot.state(house.id, adult, db)
    assert state["draft"]["pilot"] == ["alpha"]
    assert "token" not in state["draft"] and not state["approved"]
    assert not db.get(Grant, house.id) and not requests(db)
    assert "alpha" not in house.vault and "Bennett" not in house.vault
    assert "app-password" not in json.dumps(state)
    assert not courier.claim(house.id, now())
    fields = identity.identifiers(house)
    fields[0]["value"] = "Synthetic"
    identity.save_profile(db, adult, house, {"identifiers": fields})
    db.commit()
    assert autopilot.state(house.id, adult, db)["draft"] is None


def test_enabling_clears_unapproved_choices(db, house, adult, choices):
    autopilot.setup(Setup(profile_id=house.id, action="save", draft=Plan(**choices)), adult, db)
    activate(db, adult, choices)
    state = autopilot.state(house.id, adult, db)
    assert not state["draft"] and state["plan"]["pilot"] == ["alpha"]
    assert state["pilot"] and state["enabled"]


def test_local_completion_does_not_require_or_enable_mail(db, house, adult, monkeypatch):
    monkeypatch.setattr(autopilot.settings, "email", False)
    autopilot.setup(Setup(profile_id=house.id, action="finish"), adult, db)
    db.commit()
    db.expire_all()
    state = autopilot.overview(db, house)
    assert state["local_only"] and not state["enabled"] and not state["approved"]
    assert not db.get(Mailbox, house.id) and not requests(db)


def test_draft_rejects_nested_other_profile(db, house, adult, choices):
    draft = Plan(**(choices | {"profile_id": "another"}))
    with pytest.raises(HTTPException):
        autopilot.setup(Setup(profile_id=house.id, action="save", draft=draft), adult, db)
    assert not autopilot.state(house.id, adult, db)["draft"]


def test_pilot_does_not_even_claim_a_legacy_later_cycle(db, adult, house, choices):
    activate(db, adult, choices)
    row = requests(db)[0]
    row.cycle = 2
    db.commit()
    assert courier.claim(house.id, now() + 300) is None
    db.refresh(row)
    assert row.state == "queued" and not row.attempts
