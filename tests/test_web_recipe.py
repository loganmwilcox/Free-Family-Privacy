"""Offline contracts and validation. No release workflow is added by these tests."""

import json
from datetime import UTC, datetime, timedelta

import pytest
from fastapi import HTTPException

from app import visits
from app.workflows import web
from tests.test_removal_replay import CONFIRM, HOST, ORIGIN, recipe
from tools import web_recipe


def test_validate_author_explain_and_diff(capsys, tmp_path):
    path = str(web.ROOT / "intelius.recipe.json")
    web_recipe.main(["schema"])
    assert json.loads(capsys.readouterr().out)["additionalProperties"] is False
    web_recipe.main(["validate", path])
    assert json.loads(capsys.readouterr().out)["digest"] == web.PROGRAMS["intelius"].digest
    web_recipe.main(["author", path])
    draft = tmp_path / "draft.json"
    draft.write_text(capsys.readouterr().out)
    web_recipe.main(["explain", str(draft)])
    explain = json.loads(capsys.readouterr().out)
    assert explain["revision"] == 3 and not explain["expires"] and not explain["mail_scope"]
    assert explain["goal"] == "verification_email"
    assert explain["disclosures"][-1]["host"] == "suppression-api.peopleconnect.us"
    web_recipe.main(["diff", path, str(draft)])
    assert '+  "revision": 3' in capsys.readouterr().out
    draft.write_text('{"password":"do-not-print"}')
    with pytest.raises(SystemExit):
        web_recipe.main(["validate", str(draft)])
    assert "do-not-print" not in capsys.readouterr().err
    with pytest.raises(SystemExit):
        web_recipe.main(["replay", str(draft)])


def test_release_needs_current_exact_revision_and_final_signal(monkeypatch, tmp_path):
    monkeypatch.setattr(web, "ROOT", tmp_path)
    today = datetime.now(UTC).date()
    rule = recipe().model_copy(update=dict(reviewed=today, expires=today + timedelta(days=1)))
    proof = dict(
        site=rule.site,
        step=len(rule.steps),
        signal="confirmed",
        digest=rule.digest,
        mode="qualification",
    )
    path = tmp_path / f"{rule.site}.result.json"
    path.write_text("[]")
    assert not rule.qualified()
    for defect in [
        dict(site="sibling"),
        dict(digest="0" * 64),
        dict(step=2),
        dict(signal="submitted"),
        dict(mode="standing"),
    ]:
        path.write_text(json.dumps(proof | defect))
        assert not rule.qualified()
    path.write_text(json.dumps(proof))
    assert rule.qualified()
    assert not rule.model_copy(update=dict(revision=2)).qualified()
    stale = rule.model_copy(
        update=dict(reviewed=today - timedelta(days=4), expires=today - timedelta(days=1))
    )
    path.write_text(json.dumps(proof | dict(digest=stale.digest)))
    assert not stale.active() and not stale.qualified()
    path.write_text(json.dumps(proof))
    (tmp_path / f"{rule.site}.disabled").touch()
    assert not rule.active() and not rule.qualified()
    assert web.PROGRAMS["intelius"].active()


@pytest.mark.parametrize(
    "change",
    [
        {"subject": "Account sign-in"},
        {"sender_address": "help@another.test"},
        {"prefix": "/../login/"},
        {"button": "button", "label": "Yes", "post": "https://other.test/submit"},
        {"listing": "p"},
        {"fields": {"phone": "phone"}},
    ],
)
def test_reject_invalid_followup(change):
    with pytest.raises(ValueError):
        web.Confirmation.model_validate(CONFIRM.model_dump() | change)


def test_alternatives_use_only_smallest_approved_property_search():
    # The public controls are alternatives. No final selection, removal action
    # or receipt was observed. Synthetic endpoints exist only in this test.
    alternatives = [
        web.Step(
            action="search",
            host=HOST,
            get=ORIGIN + "/by-name",
            fields={"name": "#name", "city": "#location"},
            labels={"name": "Full Name", "city": "City or State"},
            form_fields={"n": "name", "location": "city"},
        ),
        web.Step(
            action="search",
            host=HOST,
            get=ORIGIN + "/by-address",
            fields={"address": "#address"},
            labels={"address": "Search Any Address"},
            form_fields={"addr": "address"},
        ),
        web.Step(
            action="search",
            host=HOST,
            get=ORIGIN + "/by-phone",
            fields={"phone": "#phone"},
            labels={"phone": "Phone"},
            form_fields={"p": "phone"},
        ),
    ]
    assert web.minimum_search(alternatives, {"name"}) is None
    assert web.minimum_search(alternatives, {"name", "city"}) is alternatives[0]
    assert web.minimum_search(alternatives, {"address", "phone"}) is alternatives[1]
    chosen = web.minimum_search(alternatives, {"name", "city", "phone"})
    assert chosen is alternatives[2]
    rule = recipe().model_copy(update=dict(steps=(chosen,)))
    data = dict(step=0, values={"phone": "5555550101"}, visits=0, written=[], phase="remove")
    request = dict(url=chosen.get + "?p=5555550101", method="GET", body="")
    for wrong in [
        "?name=Other",
        "?p=5555550102",
        "?p=5555550101&p=5555550101",
        "?p=5555550101&city=Other",
        "/else?p=5555550101",
    ]:
        with pytest.raises(HTTPException):
            visits.resource(rule, data, request | dict(url=chosen.get + wrong))
    visits.resource(rule, data, request)
    assert data["written"] == [0] and request["url"] == ORIGIN + "/by-phone?p=5555550101"
    with pytest.raises(HTTPException):
        visits.resource(rule, data, request)
