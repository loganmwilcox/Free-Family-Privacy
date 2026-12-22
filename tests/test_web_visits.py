"""Networkless replay of the rendered public PeopleConnect form. No upstream traffic."""

import base64
import json
import shutil

import pytest
from fastapi import HTTPException

from app import identity, visits
from app.config import settings
from app.crypto import seal
from app.models import Installation
from tools import live_browser

RULE = visits.PROGRAMS["intelius"]
DETAILS = {"email": "river@example.test"}


@pytest.fixture()
def home(db, adult, profile, monkeypatch):
    monkeypatch.setattr(settings, "demo", False)
    db.get(Installation, 1).sentinel = seal({"demo": False}, "installation")
    profile.synthetic = False
    db.flush()
    identity.save_profile(
        db, adult, profile, {"identifiers": [dict(kind="email", value=DETAILS["email"])]}
    )
    db.commit()
    row = visits.approve(db, profile, RULE, DETAILS)
    row.state = "queued"
    db.commit()
    return row, (profile.id, RULE.site)


def test_fenced_revoke_and_recovery(db, home):
    row, key = home
    proof, _ = visits.claim(db, key)
    with pytest.raises(HTTPException):
        visits.claim(db, key)
    for i in range(5):
        packet = visits.handle(db, key, proof, dict(op="step", index=i, url=RULE.start))
        assert packet["fields"] == (DETAILS if i == 2 else {})
    assert row.state == "admitted"
    row.until = 0
    visits.recover(db)
    assert row.state == "uncertain"
    with pytest.raises(HTTPException):
        visits.claim(db, key)
    visits.stop(db, "truthfinder")
    with pytest.raises(HTTPException):
        visits.current(db, key, proof)
    assert row.state == "uncertain"


def test_selection():
    p = {"name": "River Example", "city": "Example", "state": "TN"}
    assert live_browser.select_record([p], p) == 0
    assert live_browser.select_record([p, p], p) is None
    assert live_browser.select_record([{"name": p["name"]}], p) is None
    assert live_browser.select_record([p | {"state": "MO"}], p) is None


@pytest.mark.skipif(not shutil.which("chromium"), reason="Requires Chromium")
@pytest.mark.parametrize("changed", [False, True])
def test_peopleconnect_js(db, home, changed):
    row, key = home
    proof, command = visits.claim(db, key)
    posted = []
    terms = RULE.terms + (" changed" if changed else "")
    html = f"""<form><h3>Enter your email address</h3>
    <input type=email name=login-email><input type=checkbox name=consent id=c>
    <label for=c>{terms}</label><button type=submit>Continue</button></form>
    <script>document.querySelector('form').onsubmit=async e=>{{
      e.preventDefault();
      const response=await fetch('{RULE.steps[4].post}',{{method:'POST',
        headers:{{'Content-Type':'application/json'}},
        body:JSON.stringify({{email:document.querySelector('input').value}})}});
      if(response.ok) document.body.innerText='{RULE.success}';
    }}</script>"""

    def request(**msg):
        response = visits.handle(db, key, proof, msg)
        if msg["op"] != "network":
            return response
        req = msg["request"]
        if req["method"] == "POST":
            posted.append(json.loads(base64.b64decode(req["body"])))
        headers = {
            "access-control-allow-origin": "*",
            "access-control-allow-headers": "content-type",
            "access-control-allow-methods": "POST",
            "content-type": "text/html",
        }
        return {
            "status": 200,
            "headers": headers,
            "body": base64.b64encode(
                (html if req["url"] == RULE.start else "{}").encode()
            ).decode(),
        }

    live_browser.run(
        command, request, {"executable_path": shutil.which("chromium"), "headless": True}
    )
    assert posted == ([] if changed else [DETAILS])
    assert row.state == ("changed" if changed else "verification_email")
    assert DETAILS["email"] not in json.dumps(visits.report(row, visits.read(row)))
    assert not RULE.qualified()


def test_provider_can_only_return_challenge_actions():
    from app.challenge import answer

    assert answer({"point": [0.2, 0.3]})
    assert answer({"point": [-1, 0.3]}) == {}
    assert answer({"answer": "go", "url": "https://example.test"}) == {}
    assert answer({"answer": "test"}) == {"answer": "test"}


def test_scope_stops_and_cross_adult(db, home):
    import secrets

    from app import operations
    from app.auth import create_user

    row, key = home
    proof, _ = visits.claim(db, key)
    second = create_user(db, "second", secrets.token_urlsafe(24))
    with pytest.raises(HTTPException):
        visits.status(key[0], second, db)
    assert "truthfinder" in operations.nonmail_holds(db, key[0])
    visits.stop(db, pid=key[0])
    with pytest.raises(HTTPException):
        visits.handle(db, key, proof, dict(op="step", index=0, url="about:blank"))
    assert not row.transient and row.state == "stopped"


@pytest.mark.skipif(not shutil.which("chromium"), reason="Requires Chromium")
@pytest.mark.parametrize("method", ["natural", "agent", "decline", "owner"])
def test_challenge_same_page(method):
    from playwright.sync_api import sync_playwright

    from app.workflows.web import Recipe

    start = "https://forms.test/"
    rule = Recipe.model_validate_json(
        json.dumps(
            dict(
                version=2,
                revision=1,
                site="example",
                start=start,
                hosts=["forms.test", "check.test"],
                terms="",
                goal="removal",
                success="Request accepted",
                failure=["Denied"],
                steps=[
                    dict(action="goto", host="forms.test"),
                    dict(
                        action="captcha",
                        host="forms.test",
                        selector="iframe",
                        frame="check.test",
                        passed="#passed",
                    ),
                    dict(
                        action="click",
                        host="forms.test",
                        selector="button",
                        text="Remove",
                        submit=True,
                    ),
                    dict(action="expect", host="forms.test"),
                ],
            )
        )
    )
    events = []

    def ask(**msg):
        op = msg["op"]
        events.append(op)
        if op == "step":
            return {"fields": {}}
        if op == "network":
            if msg["request"]["url"] == start:
                html = """<iframe src="https://check.test/" width=200 height=120></iframe>
                <div hidden id=passed>Ready</div>
                <button onclick="document.body.innerText='Request accepted'">Remove</button>
                <script>onmessage=()=>document.querySelector('#passed').hidden=false</script>"""
                if method == "natural":
                    html = html.replace("hidden id", "id")
            else:
                html = """<style>*{margin:0;width:100%;height:100%}</style><button onclick="parent.postMessage('ok','*')">Check</button>"""
            return {
                "status": 200,
                "headers": {"content-type": "text/html"},
                "body": base64.b64encode(html.encode()).decode(),
            }
        if op == "challenge":
            assert set(msg) == {"op", "image"} and msg["image"].startswith("iVBOR")
            return {"point": [0.5, 0.5]} if method == "agent" else {}
        if op == "screen":
            assert events.count("screen") <= 3
            return {"x": 74, "y": 52}
        if op == "captcha":
            assert msg["by"] == ("owner" if method == "decline" else method)
        return {}

    command = dict(program=rule.model_dump(mode="json"), watch=False)
    with sync_playwright() as api:
        b = api.chromium.launch(executable_path=shutil.which("chromium"))
        visit = live_browser.Visit(b.new_context(), command, ask)
        if method == "owner":
            visit.attempts = 3
        assert visit.execute() == "submitted"
        assert events.count("challenge") == int(method in ("agent", "decline"))
        assert events.count("resume") == int(method in ("owner", "decline"))
        b.close()
