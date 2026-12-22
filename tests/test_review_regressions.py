"""Defects found in the independent review of scoped fallbacks. Synthetic data only."""

import base64
import shutil
from pathlib import Path

import pytest
from fastapi import HTTPException
from playwright.sync_api import sync_playwright
from sqlalchemy import select

from app import autopilot, visits
from app.crypto import seal, unseal
from app.db import now
from app.visit_clients import release
from tests import test_removal_replay as replays
from tests import test_standing as standing_tests
from tests import test_web_fallback as fallback
from tools import live_browser

home, standing, joint, server = (
    fallback.home,
    fallback.standing,
    fallback.joint,
    fallback.server,
)
inbox, replay = replays.inbox, replays.replay
ORIGIN, RECEIPT = replays.ORIGIN, replays.RECEIPT


@pytest.fixture(scope="module")
def chromium():
    with sync_playwright() as api:
        browser = api.chromium.launch(
            executable_path=shutil.which("chromium"), args=live_browser.OFFLINE
        )
        yield browser
        browser.close()


@pytest.mark.parametrize(
    ("markup", "held"),
    [
        ("<div>Email</div><div>I represent the person listed</div>", True),
        ("<span>Email</span><details><p>Phone</p><p>You promise to pay</p></details>", True),
        ("<label>Email<br>You acknowledge a charge</label>", True),
        ("<style>span{display:block}</style><span>Email</span><span>I warrant it</span>", True),
        ("<p>River</p><p>Example</p>", False),
        ("<p>I agree to the <a>Terms</a>, always.</p>", False),
    ],
)
def test_adjacent_blocks_cannot_hide_a_new_agreement(chromium, markup, held):
    page = chromium.new_page()
    page.set_content(markup)
    visit = object.__new__(live_browser.Visit)
    visit.page = page
    visit.rule = dict(terms="I agree to the Terms, always.", steps=[])
    if held:
        with pytest.raises(live_browser.Drift):
            visit.check_disclosure()
    else:
        visit.check_disclosure()
    page.close()


@pytest.mark.parametrize(
    ("extra", "expected"),
    [
        ("navigator.sendBeacon('https://metrics.test/b', 'x')", "submitted"),
        ("fetch('https://metrics.test/b', {method:'POST',body:'x'}).catch(()=>0)", "submitted"),
        ("document.body.append(Object.assign(new Image(), {src:'/late.png'}))", "submitted"),
        ("fetch('/other', {method:'POST',body:'x'}).catch(()=>0)", "drift"),
        ("location.href='https://metrics.test/away'", "drift"),
    ],
)
def test_blocked_side_traffic_cannot_turn_a_receipt_uncertain(chromium, extra, expected):
    """A dropped beacon or image discloses nothing. A new write or navigation is drift."""
    rule = replays.recipe("usphonebook")
    sent = []

    def ask(**msg):
        if msg["op"] == "step":
            step = rule.steps[msg["index"]]
            return {"fields": {k: replays.EMAIL for k in step.fields}}
        q = msg["request"]
        sent.append((q["method"], q["url"]))
        if q["url"].endswith("/late.png"):
            return {"deny": True}
        page = (
            f"<main>{RECEIPT}</main><script>{extra}</script>"
            if q["method"] == "POST"
            else "<form method=post action=/send><input name=contact type=email>"
            "<button>Submit</button></form>"
        )
        return dict(
            status=200,
            headers={"content-type": "text/html"},
            body=base64.b64encode(page.encode()).decode(),
        )

    context = chromium.new_context()
    visit = live_browser.Visit(
        context, dict(program=rule.model_dump(mode="json"), watch=False), ask
    )
    if expected == "drift":
        with pytest.raises((live_browser.Drift, live_browser.Error)):
            visit.execute()
    else:
        assert visit.execute() == expected
    assert [s for s in sent if s[0] == "POST"] == [("POST", ORIGIN + "/send")]
    assert not any("metrics.test" in url or url.endswith("/other") for _, url in sent)
    context.close()


def searching():
    rule = replays.recipe("usphonebook")
    search = visits.Recipe.model_fields["steps"].annotation.__args__[0](
        action="search",
        host=replays.HOST,
        selector="button",
        text="Search",
        get=ORIGIN + "/find",
        fields={"phone": "input[name=p]"},
        form_fields={"p": "phone"},
    )
    return rule.model_copy(update=dict(steps=(rule.steps[0], search, *rule.steps[1:])))


@pytest.mark.parametrize("refused", ["/find", "/late.png", "/late.js"])
def test_only_a_refused_search_counts_as_a_refusal(chromium, refused):
    """A refusal can start the approved email. A missing asset never may."""
    rule = searching()
    asset = {"/late.png": "<img src=/late.png>", "/late.js": "<script src=/late.js></script>"}

    def ask(**msg):
        if msg["op"] == "step":
            return {"fields": {"phone": "5555550101", "email": replays.EMAIL}}
        url = msg["request"]["url"]
        page = "<form action=/find><input name=p><button>Search</button></form>"
        if "/find" in url:
            page = asset.get(refused, "") + (
                "<form method=post action=/send><input name=contact type=email>"
                "<button>Submit</button></form>"
            )
        if url.endswith("/send"):
            page = f"<main>{RECEIPT}</main>"
        return dict(
            status=403 if refused in url else 200,
            headers={"content-type": "text/html"},
            body=base64.b64encode(page.encode()).decode(),
        )

    context = chromium.new_context()
    visit = live_browser.Visit(
        context, dict(program=rule.model_dump(mode="json"), watch=False), ask
    )
    try:
        outcome = visit.execute()
    except (live_browser.Drift, live_browser.Error):
        outcome = "blocked" if visit.rejected else "changed"
    assert outcome == {"/find": "blocked", "/late.png": "submitted", "/late.js": "changed"}[refused]
    context.close()


def test_search_results_may_load_their_own_assets_only():
    rule = searching()
    d = dict(step=1, values={"phone": "5555550101"}, visits=0, written=[], phase="remove")

    def get(path, method="GET", body=""):
        visits.resource(rule, d, dict(url=ORIGIN + path, method=method, body=body, headers={}))

    with pytest.raises(HTTPException):
        get("/results.css")
    get("/find?p=5555550101")
    get("/results.css")
    for path in ("/find", "/find?p=5555550101", "/track?p=5555550101"):
        with pytest.raises(HTTPException):
            get(path)
    with pytest.raises(HTTPException):
        get("/results.css", method="POST")
    assert d["written"] == [1]


def test_absence_needs_the_approved_search():
    rule = searching().model_copy(update={"absent": "No listings"})
    row = visits.WebVisit(profile_id="p", site=rule.site, state="running")
    d = dict(phase="remove", sent=False, step=0, written=[], owner=None)
    with pytest.raises(HTTPException):
        visits.finish(None, row, d, rule, dict(signal="absent"))


def test_cloud_packet_omits_followup_only_details(db, replay, inbox):
    _, approve, _ = replay
    rule = replays.continuation("usphonebook")
    row = approve(rule)
    d = visits.read(row) | dict(show=True, provider="Example")
    assert set(d["values"]) == {"email", "phone", "profile_url"}
    row.state = "pairing"
    packet = release(db, row, d, rule)
    assert packet["fields"] == {"email": replays.EMAIL}


def test_partial_claim_survives_a_later_question(db, joint, server):
    row, key, prepare = joint
    prepare([fallback.PRIMARY], approve=True)
    fallback.block(db, key)
    assert fallback.courier.send_one(key[0])
    (sent,) = fallback.mail.requests(db, state="sent")
    for category, action in (("needs_you", "partial"), ("needs_you", "confirm_email")):
        autopilot.note_reply(db, sent, category, "primary.test", now(), action_type=action)
    autopilot.note_reply(db, sent, "done", "primary.test", now())
    assert sent.state == "needs_you"
    assert unseal(sent.encrypted, sent.context)["reply"]["action_type"] == "scope_review"


def test_fallback_without_a_letter_stays_with_the_owner(db, joint):
    """An earlier resolved request suppresses the letter. Never report a send."""
    row, key, prepare = joint
    route = fallback.PRIMARY
    prepare([route], approve=True)
    earlier = autopilot.Outreach(
        id="earlier",
        profile_id=key[0],
        route_id=route.id,
        cycle=1,
        due_at=0,
        state="resolved",
        sent_at=now() - 60,
    )
    earlier.encrypted = seal(
        dict(brokers=list(route.brokers), names=[], scope=autopilot.route_scope(route)),
        earlier.context,
    )
    db.add(earlier)
    db.commit()
    fallback.block(db, key)
    assert row.state == "blocked" and visits.read(row)["task"]
    assert not autopilot.terms(db.get(autopilot.Grant, key[0])).get("fallback_active")
    assert not db.scalar(select(autopilot.Outreach).where(autopilot.Outreach.state == "queued"))


def test_relisted_removal_keeps_state_for_its_own_confirmation(db, standing):
    row, key, rule = standing
    d = visits.read(row)
    visits.save(row, d | dict(phase="recheck", clear=True))
    db.commit()
    proof, _ = visits.claim(db, key)
    for i in range(len(rule.steps)):
        visits.handle(db, key, proof, dict(op="step", index=i, url=rule.start))
    storage = {"cookies": [], "origins": []}
    visits.handle(db, key, proof, dict(op="result", signal="submitted", storage=storage))
    db.commit()
    assert row.state == "pending_mail" and row.storage
    at = now()
    standing_tests.visit_mail.receive(db, row, [standing_tests.message(at)], "google.com", at)
    assert visits.claim(db, key)[1]["storage"] == storage


def test_replay_browser_cannot_open_its_own_connections(monkeypatch):
    """A preconnect bypasses request interception, so the launch itself is offline."""
    seen = {}

    class Stop(Exception):
        pass

    class Api:
        chromium = property(lambda self: self)

        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def launch(self, **options):
            seen.update(options)
            raise Stop

    monkeypatch.setattr(live_browser, "sync_playwright", Api)
    with pytest.raises(Stop):
        live_browser.run({}, None, {"headless": True})
    assert seen["args"] == live_browser.OFFLINE


def test_extension_refuses_a_contradictory_record(chromium):
    root = Path(__file__).parents[1] / "extension"
    code = (root / "runner.js").read_text()
    func = code[code.index("async function page(") : code.index('$("start").onclick')]
    page = chromium.new_page()
    page.route("**/*", lambda route: route.fulfill(body="", content_type="text/html"))
    page.goto("https://atlas.test/")
    person = dict(name="River Example", city="Example", state="TN", address="1 Synthetic Road")
    step = dict(
        action="select_record",
        host="atlas.test",
        selector="article",
        value="a",
        fields={},
        match=dict(name="h2", city="b", state="i", address="u"),
    )
    program = dict(steps=[step], terms="", failure=[], absent="", success="Done")

    def choose(**changes):
        row = person | changes
        page.set_content(
            f"<article><h2>{row['name']}</h2><b>{row['city']}</b><i>{row['state']}</i>"
            f"<u>{row['address']}</u><a onclick='window.picked=1'>Pick</a></article>"
        )
        page.evaluate("window.picked=0;window.runRecipe=(" + func + ");0")
        state = page.evaluate("args=>runRecipe(...args)", [step, person, program, now() + 100])
        return state, page.evaluate("window.picked")

    assert choose() == ("done", 1)
    assert choose(state="MO") == ("changed", 0)
    assert choose(address="2 Synthetic Road") == ("changed", 0)
    page.close()
