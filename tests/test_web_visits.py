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
    shared = p | {"address": "11 Synthetic Road"}
    assert live_browser.select_record([shared | {"state": "MO"}], shared) is None
    assert live_browser.select_record([shared | {"address": "22 Synthetic Road"}], shared) is None


def test_peopleconnect_is_login_only_across_products():
    from app import routes

    site = next(s for s in routes.guided() if s["id"] == RULE.site)
    assert "sign-in" in site["note"]
    assert RULE.goal == "verification_email" and RULE.confirmation is None
    assert RULE.disclosures() == [
        dict(host=host, fields=["email"], follow_up=False)
        for host in ("suppression.peopleconnect.us", "suppression-api.peopleconnect.us")
    ]
    for brand in ("intelius", "truthfinder", "instantcheckmate", "ussearch"):
        assert brand in visits.group(RULE.site)
        assert brand not in visits.PROGRAMS or not visits.PROGRAMS[brand].qualified()


@pytest.mark.skipif(not shutil.which("chromium"), reason="Requires Chromium")
@pytest.mark.parametrize("changed", [False, True])
def test_peopleconnect_js(db, home, changed):
    row, key = home
    proof, command = visits.claim(db, key)
    posted = []
    terms = RULE.terms + (" changed" if changed else "")
    html = f"""<form><h3>Enter your email address</h3>
    <label for=generated>Email Address</label><input id=generated type=email name=login-email><input type=checkbox name=consent id=c>
    <label for=c>{terms}</label><button type=submit>Continue</button></form>
    <script>document.querySelector('form').onsubmit=async e=>{{
      e.preventDefault();
      const response=await fetch('{RULE.steps[4].post}',{{method:'POST',
        credentials:'include',headers:{{'Content-Type':'application/json','App-Id':'test',
         'Device-Id':'fixture','Api-Key':'public-fixture','App-Version':'fixture'}},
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
            "access-control-allow-origin": RULE.start.rstrip("/"),
            "access-control-allow-credentials": "true",
            "access-control-allow-headers": "content-type,app-id,device-id,app-version,api-key",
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


def test_site_generated_headers_only_on_expected_write():
    from tools.reviewed_https import browser_headers

    headers = {key: "fixture" for key in ("app-id", "device-id", "api-key", "app-version")}
    noisy = headers | {
        "authorization": "unapproved",
        "host": "unapproved",
        "proxy-authorization": "unapproved",
    }
    url = RULE.steps[4].post
    sent = browser_headers(url, "POST", noisy)
    assert headers.items() <= sent.items() and "unapproved" not in sent.values()
    for target, method in [(url, "GET"), (url + "2", "POST"), (RULE.start, "POST")]:
        assert not noisy.keys() & browser_headers(target, method, noisy).keys()


@pytest.mark.skipif(not shutil.which("chromium"), reason="Requires Chromium")
def test_redirect_search_choose_and_send():
    from playwright.sync_api import sync_playwright

    from app.workflows.web import Recipe, Step

    start = "https://start.test/"
    site = "broker.test"
    route = "https://broker.test/"
    rule = Recipe(
        version=2,
        revision=1,
        site="example",
        start=start,
        hosts=("start.test", site),
        terms="",
        goal="removal",
        success="Request accepted",
        failure=("Could not send",),
        steps=(
            Step(action="goto", host="start.test"),
            Step(
                action="search",
                host=site,
                selector="button",
                text="Search",
                fields={"name": "input"},
                post=route + "find",
            ),
            Step(
                action="select_record",
                host=site,
                selector="article",
                value="a",
                match={"name": "h2", "city": "b", "state": "i"},
                corroborate=("name", "city", "state"),
            ),
            Step(action="fill", host=site, fields={"email": "input"}),
            Step(
                action="click",
                host=site,
                selector="button",
                text="Remove",
                post=route + "remove",
                submit=True,
            ),
            Step(action="expect", host=site),
        ),
    )
    details = {"name": "River Example", "city": "Example", "state": "TN", **DETAILS}
    pages = {
        route: """<form method=post action=/find><input name=name><button>Search</button></form>""",
        route
        + "find": """<article><h2>River Example</h2><b>Another</b><i>CA</i><a href=/wrong>Pick</a></article>
        <article><h2>River Example</h2><b>Example</b><i>TN</i><a href=/correct>Pick</a></article>""",
        route
        + "correct": """<form method=post action=/remove><input name=email><button>Remove</button></form>""",
        route + "remove": "Request accepted",
    }
    posts = []

    def serve(**msg):
        if msg["op"] == "step":
            step = rule.steps[msg["index"]]
            return {"fields": {k: details[k] for k in (*step.fields, *step.corroborate)}}
        assert msg["op"] == "network"
        q = msg["request"]
        if q["url"] == start:
            return dict(status=302, headers={"location": route}, body="")
        if q["method"] == "POST":
            posts.append((q["url"], base64.b64decode(q["body"])))
        return dict(
            status=200,
            headers={"content-type": "text/html"},
            body=base64.b64encode(pages[q["url"]].encode()).decode(),
        )

    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path=shutil.which("chromium"),
            args=["--host-resolver-rules=MAP * ~NOTFOUND", "--no-proxy-server"],
        )
        visit = live_browser.Visit(
            browser.new_context(offline=True),
            dict(program=rule.model_dump(mode="json"), watch=False),
            serve,
        )
        assert visit.execute() == "submitted"
        assert posts == [
            (route + "find", b"name=River+Example"),
            (route + "remove", b"email=river%40example.test"),
        ]
        browser.close()


def test_new_approval_discards_previous_browser_state(db, home, profile):
    row, key = home
    proof, _ = visits.claim(db, key)
    state = {"cookies": [{"name": "old-session"}], "origins": []}
    visits.handle(db, key, proof, dict(op="result", signal="failed", storage=state))
    db.commit()
    assert row.storage is None
    # Also cover grants created by an earlier build that retained failed state.
    row.storage = seal(state, row.context + ":storage")
    db.commit()
    old = visits.read(row)["id"]
    visits.approve(db, profile, RULE, DETAILS)
    assert visits.read(row)["id"] != old
    row.state = "queued"
    db.commit()
    assert visits.claim(db, key)[1]["storage"] is None
