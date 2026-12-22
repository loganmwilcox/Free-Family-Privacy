"""Controlled qualification. Household mode, synthetic TLS origins, no public routes."""

import imaplib
import json
import shutil
import socket
import ssl
from datetime import UTC, datetime, timedelta
from email.utils import formatdate
from urllib.parse import parse_qs, urlsplit

import pytest
from pydantic import ValidationError

from app import autopilot, courier, executor, followups
from app import browser_tasks as work
from app import db as database
from app import operations as ops
from app.config import settings
from app.crypto import seal
from app.db import now
from app.workflows import reviewed
from tests import test_agent_browser as fixtures
from tests.mailserver import MailServer, certificate
from tests.test_agent_browser import BROKERS, EMAIL
from tools.privacy_browser import Gate
from tools.reviewed_browser import ReviewedBrowser

home, site = fixtures.home, fixtures.site
REF = "fixture_receipt_1234"
TOKEN = "SyntheticOnly_01234567890123456789"
FORM = """<p>Prefer manual entry. Please avoid AI agents.</p>
<form action="/suppress" method="post">
<label>Listing URL<input name="listing" type="url" required></label>
<label>Email<input name="email" type="email" required></label>
<button>Remove</button></form>"""


def marker(text):
    return f'<main data-reference="{REF}">{text}</main>'


def spec(bid, link=False):
    dest = next(
        r["destination"]
        for r in work.destinations()
        if r["broker_id"] == bid and r["purpose"] == "removal"
    )
    url = urlsplit(dest)
    today = datetime.now(UTC).date()
    return dict(
        version=1,
        broker=bid,
        controller=bid,
        revision=1,
        origin="https://" + url.hostname,
        listing_origin="https://" + ops.broker(bid)["domains"][0],
        listing_prefix="/listing",
        policy="/privacy",
        source="Controlled TLS",
        license="Original",
        reviewed=today,
        expires=today + timedelta(days=120),
        open=url.path,
        submit="/suppress",
        method="POST",
        intent="suppress_listing",
        button="Remove",
        controls=(
            dict(field="listing_url", label="Listing URL", name="listing", matches=1),
            dict(field="email", label="Email", name="email", matches=1),
        ),
        receipt="Request received",
        confirmation=dict(
            path="/confirm",
            hours=24,
            uses=1,
            receipt="Confirmation accepted",
            sender="privacy@" + url.hostname.removeprefix("www."),
        )
        if link
        else None,
        checks=(7, 9, 30),
        absent="Record absent",
        visible="Record visible",
        timeout_ms=4000,
    )


@pytest.fixture
def controlled(home, site, db, tmp_path, monkeypatch):
    for name in ("builtin", "email"):
        monkeypatch.setattr(settings, name, True)
    rules = {bid: reviewed.Workflow(**spec(bid, bid == BROKERS[0])) for bid in BROKERS}
    monkeypatch.setattr(reviewed, "REVIEWED", rules)
    monkeypatch.setitem(courier.VERDICTS, "imap.mail.test", "mail.test")
    box = autopilot.Mailbox(profile_id=home.profile.id, revision="test", status="ok", validity=7)
    box.encrypted = seal(
        dict(imap="imap.mail.test", address=EMAIL, password="app-password"),
        f"mailbox:{home.profile.id}:test",
    )
    db.add(box)
    db.commit()
    cert = certificate(tmp_path / "mail.pem")
    server = MailServer(cert)

    class LocalIMAP(imaplib.IMAP4_SSL):
        def _create_socket(self, timeout):
            sock = socket.create_connection(("127.0.0.1", server.ports[993]), timeout)
            return ssl.create_default_context(cafile=str(cert)).wrap_socket(
                sock, server_hostname=self.host
            )

    monkeypatch.setattr(courier.mail, "PublicIMAP", LocalIMAP)
    for rule in rules.values():
        site.pages[rule.open] = FORM
    site.pages["POST", "/suppress"] = marker("Request received")
    site.pages["/confirm"] = marker("Confirmation accepted")
    home.confirm(*BROKERS)
    workers = []

    def make(dispatcher):
        worker = ReviewedBrowser(
            dispatcher,
            Gate(site.resolve),
            launch=dict(executable_path=shutil.which("chromium"), chromium_sandbox=False),
            context=dict(ignore_https_errors=True),
        )
        workers.append(worker)
        return worker

    def start(ids, mode="supervised", method="builtin"):
        targets = [
            dict(
                broker_id=bid,
                purpose="removal",
                follow_link=bool(rules[bid].confirmation),
                monitor=True,
            )
            for bid in ids
        ]
        response = home.start(targets=targets, method=method, mode=mode)
        assert response.is_success, response.text
        return response.json()

    yield make, start, server
    for browser in workers:
        if browser.browser and browser.browser.is_connected():
            browser.close()
    server.close()


def commission(home, make, start):
    grant = start(BROKERS[-2:])
    browser = make(executor.Dispatcher(builtin=grant["grant_id"]))
    for _ in range(2):
        assert browser.advance() == "waiting_for_owner"
        task = next(t for t in home.status()["tasks"] if t["state"] == "waiting")
        assert home.decide(task["id"], "allow").is_success
        assert browser.advance() == "submitted"
        assert home.decide(task["id"], "arrived").is_success
    browser.close()


def message(at):
    c = reviewed.REVIEWED[BROKERS[0]]
    return (
        f"From: {c.confirmation.sender}\nTo: {EMAIL}\nSubject: Confirm removal {REF}\nDate: {formatdate(at, usegmt=True)}\n"
        f"Authentication-Results: mail.test; dmarc=pass header.from={c.confirmation.sender.split('@')[1]}\nContent-Type: text/plain\n\n"
        f"{c.origin}/confirm?token={TOKEN}\n"
    ).encode()


def test_journey(controlled, home, site, monkeypatch):
    make, start, server = controlled
    commission(home, make, start)
    site.seen.clear()
    site.pages["/opt-out"] = '<div class="captcha">Challenge</div>'
    grant = start(BROKERS[:3], "bounded")
    gid = grant["grant_id"]
    browser = make(executor.Dispatcher(builtin=gid))
    assert [browser.advance() for _ in range(4)] == [
        "submitted",
        "human_required",
        "submitted",
        "finished",
    ]
    browser.close()
    assert len(site.posts()) == 2
    for _, host, path, body in site.posts():
        assert path == "/suppress" and parse_qs(body) == dict(
            email=[EMAIL], listing=["https://" + host.removeprefix("www.") + "/listing/Bennett-99"]
        )
    assert len(home.status()["tasks"]) == 1
    raw = message(now())
    server.receive(raw)
    server.receive(raw)
    assert courier.poll_removals(home.profile.id) == 1
    browser = make(executor.Dispatcher(builtin=gid))
    assert executor.continuation(browser, parent=gid) == "confirmed"
    assert executor.continuation(browser, parent=gid) == "idle"
    assert sum(path.startswith("/confirm") for _, _, path, _ in site.seen) == 1
    assert TOKEN not in json.dumps(home.status())
    at = now()
    for day, result in [(7, "absent"), (10, "absent"), (31, "visible")]:
        monkeypatch.setattr(followups, "now", lambda day=day: at + day * ops.DAY)
        site.pages["/listing/Bennett-99"] = (
            f'<main data-listing="Bennett-99">Record {result}</main>'
        )
        for _ in range(2):
            assert executor.continuation(browser, parent=gid) == result
        assert executor.continuation(browser, parent=gid) == "idle"
    row = next(r for r in home.status()["followups"] if r["broker_id"] == BROKERS[0])
    assert [e for e, _ in row["events"]] == [
        "sent",
        "confirmation_completed",
        "absent_once",
        "sustained_absence",
        "found_again",
    ]
    assert home.case().verification != "verified"
    print(
        json.dumps(
            dict(
                requests=[
                    [method, host, path.split("?")[0]] for method, host, path, _ in site.seen
                ],
                events=row["events"],
                retries=0,
            )
        )
    )


@pytest.mark.parametrize(
    "change",
    [
        dict(version=2),
        dict(origin="http://directory.test"),
        dict(origin="https://127.0.0.1"),
        dict(submit="//other"),
        dict(method="GET"),
        dict(intent=None),
        dict(checks=(7, 8)),
        dict(script="x"),
        dict(receipt=""),
    ],
)
def test_invalid_workflow(home, change):
    with pytest.raises(ValidationError):
        reviewed.Workflow(**(spec(BROKERS[0]) | change))


def test_mcp_and_handoff(controlled, home, site, monkeypatch):
    from tests.test_agent_browser import PRIVATE, talk, tool

    make, start, server = controlled
    commission(home, make, start)
    site.seen.clear()
    site.pages["/opt-out"] = '<div class="captcha">Challenge</div>'
    grant = start(BROKERS[:3], "bounded", "coordinated")
    port = site.resolve("controlled.test")[0][1]
    monkeypatch.setattr(
        executor.PrivateBrowser, "_entrypoint", lambda _: ["tests.reviewed_pipe", str(port)]
    )
    code = grant["token"]
    replies = talk(
        code,
        {"method": "tools/list"},
        tool("field"),
        tool("advance", url="https://other.test"),
        *[tool("advance") for _ in range(4)],
        caps=(*fixtures.CAPS, "resume"),
    )
    assert [s["name"] for s in replies[1]["result"]["tools"]] == ["browser_advance"]
    assert "error" in replies[2] and "error" in replies[3]
    assert [json.loads(r["result"]["content"][0]["text"])["status"] for r in replies[4:]] == [
        "submitted",
        "human_required",
        "submitted",
        "finished",
    ]
    assert "familyPrivacy/resume" not in json.dumps(replies)
    assert not any(v in json.dumps(replies) for v in (*PRIVATE, code, TOKEN, REF))
    assert len(site.posts()) == 2
    server.receive(message(now()))
    assert courier.poll_removals(home.profile.id) == 1
    browser = make(None)
    assert executor.continuation(browser, parent=grant["grant_id"]) == "confirmed"
    assert executor.continuation(browser, parent=grant["grant_id"]) == "idle"
    assert len(site.posts()) == 2


@pytest.mark.parametrize("notice", ["", "Prefer manual entry", "Please do not use AI agents"])
def test_advisory_is_inert(controlled, home, site, notice):
    make, start, server = controlled
    commission(home, make, start)
    site.seen.clear()
    grant = start(BROKERS[:1], "bounded")
    site.pages["/removal"] = FORM.replace("Prefer manual entry. Please avoid AI agents.", notice)
    browser = make(executor.Dispatcher(builtin=grant["grant_id"]))
    assert browser.advance() == "submitted"
    assert len(site.posts()) == 1
    server.receive(message(now()))
    assert courier.poll_removals(home.profile.id) == 1
    assert executor.continuation(browser) == "confirmed"
    assert executor.continuation(browser) == "idle"


@pytest.mark.parametrize(
    "page",
    [
        FORM.replace("<button>", "<input type=hidden name=extra value=yes><button>"),
        FORM.replace("/suppress", "https://other.test/suppress"),
        FORM.replace("Listing URL", "Password"),
        FORM + "<p>I certify under penalty of perjury</p>",
        FORM + "<script>location='/other'</script>",
    ],
)
def test_no_extra_disclosures(controlled, site, page):
    make, start, _ = controlled
    site.pages["/removal"] = page
    grant = start(BROKERS[:1])
    browser = make(executor.Dispatcher(builtin=grant["grant_id"]))
    assert browser.advance() == "form_changed"
    assert not site.posts()


def test_missing_receipt_and_crash_hold_delivery(controlled, home, site):
    make, start, _ = controlled
    site.pages["POST", "/suppress"] = "OK"
    grant = start(BROKERS[:1])
    browser = make(executor.Dispatcher(builtin=grant["grant_id"]))
    assert browser.advance() == "waiting_for_owner"
    assert home.decide(home.status()["tasks"][0]["id"], "allow").is_success
    assert browser.advance() == "delivery_uncertain"
    assert browser.advance() == "finished"
    assert not home.preview(method="builtin").is_success
    assert len(site.posts()) == 1 and not home.status()["followups"]


def test_link_correlation_and_crash(controlled, home, site, monkeypatch):
    make, start, server = controlled
    grant = start(BROKERS[:1])
    browser = make(executor.Dispatcher(builtin=grant["grant_id"]))
    assert browser.advance() == "waiting_for_owner"
    assert home.decide(home.status()["tasks"][0]["id"], "allow").is_success
    assert browser.advance() == "submitted"
    at = now()
    raw = message(at)
    for old, new in [
        (EMAIL, "other@example.test"),
        ("privacy@", "attacker@"),
        ("dmarc=pass", "dmarc=fail"),
        ("mail.test;", "else.test;"),
        (REF, REF + "2"),
        ("/confirm", "/reset"),
        ("Confirm removal", "Fwd: Confirm removal"),
        ("Content-Type", "Cc: extra@example.test\nContent-Type"),
        ("token=", "mode=login&token="),
    ]:
        with database.Sessions.begin() as db:
            assert not followups.ingest(
                db, home.profile.id, "test", raw.replace(old.encode(), new.encode()), at
            )
    with database.Sessions.begin() as db:
        assert not followups.ingest(db, home.profile.id, "old", raw, at)
        assert not followups.ingest(db, home.profile.id, "test", raw, at + ops.DAY)
        assert followups.ingest(db, home.profile.id, "test", raw, at)
        assert not followups.ingest(db, home.profile.id, "test", raw, at)
    with database.Sessions.begin() as db:
        assert followups.admit(db)["action"] == "confirm"
    monkeypatch.setattr(followups, "now", lambda: at + 300)
    assert executor.continuation(browser) == "idle"
    assert home.status()["followups"][0]["confirmation"] == "uncertain"
    assert not any("/confirm" in path for _, _, path, _ in site.seen)


@pytest.fixture
def twenty(controlled, home, site, monkeypatch):
    """Invent extra form rules and a closed list of 20 confirmed targets."""
    from app import routes

    make, start, _ = controlled
    commission(home, make, start)
    site.seen.clear()
    extra = []
    routes_before = work.destinations()
    for candidate in routes.guided():
        bid = candidate["id"]
        if any(r["broker_id"] == bid and r["purpose"] == "removal" for r in routes_before):
            continue
        if bid in BROKERS or candidate["covers"] or not ops.broker(bid)["domains"]:
            continue
        domain = ops.broker(bid)["domains"][0]
        if domain in [ops.broker(b)["domains"][0] for b in extra + BROKERS]:
            continue
        path = "/controlled-" + str(len(extra))
        rule = reviewed.Workflow(
            **(
                spec(BROKERS[0])
                | dict(
                    broker=bid,
                    controller=bid,
                    origin="https://" + domain,
                    listing_origin="https://" + domain,
                    open=path,
                )
            )
        )
        reviewed.REVIEWED[bid] = rule
        site.pages[path] = FORM
        routes_before.append(
            dict(
                broker_id=bid,
                purpose="removal",
                scope=[bid],
                destination=rule.origin + path,
                version="test-v1",
                product="public_listing",
            )
        )
        extra.append(bid)
        if len(extra) == 16:
            break
    assert len(extra) == 16
    monkeypatch.setattr(work, "destinations", lambda: routes_before)
    home.confirm(*extra)
    selected = BROKERS[:4] + extra
    return selected


def test_twenty_one_approval_no_interventions(controlled, home, site, twenty, monkeypatch):
    make, start, server = controlled
    grant = start(twenty, "bounded")
    assert grant["sessions"] == [16, 4] and grant["token"] is None
    port = site.resolve("controlled.test")[0][1]
    monkeypatch.setattr(
        executor.PrivateBrowser, "_entrypoint", lambda _: ["tests.reviewed_pipe", str(port)]
    )
    executor.cycle(executor.PrivateBrowser)
    assert len(site.posts()) == len({host for _, host, _, _ in site.posts()}) == 20
    summary = home.status()
    assert not summary["tasks"]
    assert [(c["claims"], c["budget"]) for c in summary["session"]["sessions"]] == [
        (16, 32),
        (4, 8),
    ]
    # Both worker sessions have ended. A delayed and duplicated message is one effect.
    at = now() + 3600
    monkeypatch.setattr(courier, "now", lambda: at)
    monkeypatch.setattr(followups, "now", lambda: at)
    monkeypatch.setattr(database, "now", lambda: at)
    server.receive(message(at - 5))
    server.receive(message(at - 5))
    assert courier.poll_removals(home.profile.id) == 1
    executor.cycle(executor.PrivateBrowser)
    assert sum(path.startswith("/confirm") for _, _, path, _ in site.seen) == 1
    assert len(site.posts()) == 20
    assert sum(r["confirmation"] == "completed" for r in home.status()["followups"]) == 1
    print("One approval, two sessions, 20/20 accepted without help, 1/1 delayed confirmation")


def test_manifest_binds_order_expiry_and_membership(controlled, home, twenty, client, monkeypatch):
    from tools.browser_client import Refused

    plan = home.plan("removal", twenty, method="builtin", mode="bounded")
    preview = client.post("/api/browser/preview", json=plan).json()
    assert preview["sessions"] == [16, 4]
    for changes in (
        dict(method="coordinated"),
        dict(method="local"),
        dict(mode="supervised"),
        dict(targets=plan["targets"] * 2),
        dict(targets=plan["targets"] + [plan["targets"][0]]),
    ):
        assert not client.post("/api/browser/preview", json=plan | changes).is_success
    for targets in (plan["targets"][::-1], plan["targets"][:-1]):
        assert not client.post(
            "/api/browser/start",
            json=plan
            | dict(
                targets=targets,
                token=preview["token"],
                acknowledged=True,
                verification=home.credentials(),
            ),
        ).is_success
    assert home.status()["session"]["mode"] == "supervised" and not home.status()["tasks"]
    _, start, _ = controlled
    grant = start(twenty, "bounded")
    gid = grant["grant_id"]
    with database.Sessions() as db:
        g = db.get(work.BrowserGrant, home.profile.id)
        children = list(work.unseal(g.encrypted, work._context(g))["children"])
    first, second = [executor.Dispatcher(builtin=gid, child=c) for c in children]
    with pytest.raises(Refused):
        executor.Dispatcher(builtin=gid).call("claim")
    packet = first.call("claim")
    with pytest.raises(Refused):
        second.call("field", packet, field="email")
    assert second.call("claim")["broker_id"] == twenty[16]
    monkeypatch.setattr(work, "now", lambda: grant["expires"])
    for child in (first, second):
        with pytest.raises(Refused):
            child.call("claim")


def test_twenty_selections_one_approval_with_interruptions(
    controlled, home, site, monkeypatch, twenty
):
    make, start, server = controlled
    selected = twenty
    site.pages["/opt-out"] = '<div class="captcha">Challenge</div>'
    first = start(selected, "bounded")
    assert first["sessions"] == [16, 4]
    with database.Sessions() as db:
        g = db.get(work.BrowserGrant, home.profile.id)
        children = list(work.unseal(g.encrypted, work._context(g))["children"])
    tasks = home.status()["tasks"]
    assert home.decide(
        next(t["id"] for t in tasks if t["broker_id"] == selected[3]), "cancel"
    ).is_success
    with database.Sessions.begin() as db:
        mail = autopilot.Outreach(
            profile_id=home.profile.id,
            id=database.uid(),
            route_id="controlled",
            state="sending",
            due_at=now(),
        )
        mail.encrypted = seal({"brokers": [selected[4]]}, mail.context)
        db.add(mail)
    # Abandon one claim before disclosure. Resume only after the fenced lease expires.
    dispatcher = executor.Dispatcher(builtin=first["grant_id"], child=children[0])
    first_claim = dispatcher.call("claim")
    at = now()
    monkeypatch.setattr(work, "now", lambda: at + 190)
    with database.Sessions.begin() as db:
        work.recover(db, work.now())
    monkeypatch.setattr(work, "now", lambda: at + 210)
    from tools.browser_client import Refused

    with pytest.raises(Refused):
        dispatcher.call("field", first_claim, field="email")
    browser = make(dispatcher)
    states = [browser.advance() for _ in range(15)]
    assert (
        states.count("submitted") == 13
        and states.count("human_required") == 1
        and states[-1] == "finished"
    )
    remaining = home.status()["tasks"]
    assert {r["broker_id"] for r in remaining if r["state"] == "queued"} == set(selected[16:])
    assert {r["result"] for r in remaining if r["state"] != "queued"} == {
        "human_required",
        "scope_changed",
    }
    # The adult completes the challenge out of band and explicitly signals resume.
    site.pages["/opt-out"] = FORM
    assert home.decide(
        next(t["id"] for t in remaining if t["result"] == "human_required"), "resume"
    ).is_success
    assert browser.advance() == "submitted"
    browser.close()
    browser = make(executor.Dispatcher(builtin=first["grant_id"], child=children[1]))
    assert [browser.advance() for _ in range(5)] == ["submitted"] * 4 + ["finished"]
    assert len(site.posts()) == len({host for _, host, _, _ in site.posts()}) == 18
    # The first session is gone. The exact follow-up grant survives it.
    monkeypatch.setattr(courier, "now", lambda: at + 4000)
    monkeypatch.setattr(followups, "now", lambda: at + 4000)
    server.receive(message(at + 3990))
    assert courier.poll_removals(home.profile.id) == 1
    assert executor.continuation(browser) == "confirmed"
    assert executor.continuation(browser) == "idle"
    print(
        "20 selected, 18 accepted, 17 unassisted, 1 assisted, 1 cancelled, 1 mail hold, 1 confirmation, 0 duplicate posts"
    )


def test_cancel_one_continuation_and_preserve_history(controlled, home, site):
    make, start, server = controlled
    grant = start(BROKERS[:1])
    browser = make(executor.Dispatcher(builtin=grant["grant_id"]))
    assert browser.advance() == "waiting_for_owner"
    tid = home.status()["tasks"][0]["id"]
    assert home.decide(tid, "allow").is_success
    assert browser.advance() == "submitted"
    server.receive(message(now()))
    assert courier.poll_removals(home.profile.id) == 1
    assert home.decide(tid, "stop_followup").is_success
    assert executor.continuation(browser) == "idle"
    row = home.status()["followups"][0]
    assert not row["active"] and [e for e, _ in row["events"]] == ["sent", "stopped"]
    with database.Sessions() as db:
        assert db.get(followups.BrowserFollowup, tid).handle is None
    assert not any("/confirm" in path for _, _, path, _ in site.seen)


def test_hidden_change_after_supervised_fill(controlled, home, site, monkeypatch):
    from tools.browser_client import Refused

    make, start, _ = controlled
    grant = start(BROKERS[:1])
    browser = make(executor.Dispatcher(builtin=grant["grant_id"]))
    assert browser.advance() == "waiting_for_owner"
    assert home.decide(home.status()["tasks"][0]["id"], "allow").is_success
    rule = reviewed.REVIEWED[BROKERS[0]]
    monkeypatch.setitem(
        reviewed.REVIEWED, rule.broker, rule.model_copy(update={"submit": "/other"})
    )
    with pytest.raises(Refused):
        browser.advance()
    assert browser.task is None and not browser.values and not site.posts()


@pytest.mark.parametrize("large", [False, True])
def test_reviewed_mobile_plan(controlled, client, request, large):
    if large:
        request.getfixturevalue("twenty")
    from pathlib import Path

    from playwright.sync_api import expect, sync_playwright

    from web.tests.accessibility import AXE, inspect

    if not Path("web/dist/index.html").exists() or not AXE.exists():
        pytest.skip("Build the web client and install axe first")

    def intercept(route):
        req = route.request
        assert req.url.startswith(settings.origin + "/")
        response = client.request(
            req.method,
            req.url,
            content=req.post_data_buffer,
            headers=req.headers,
            follow_redirects=False,
        )
        route.fulfill(
            status=response.status_code, headers=dict(response.headers), body=response.content
        )

    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=shutil.which("chromium"))
        page = browser.new_page(
            service_workers="block", viewport=dict(width=390, height=844), reduced_motion="reduce"
        )
        page.set_default_timeout(8000)
        page.route("**/*", intercept)
        page.goto(settings.origin + "/#action-center", wait_until="networkidle")
        page.get_by_text("Handle my removals", exact=True).press("Enter")
        page.get_by_label("Confirm one removal link").check()
        page.get_by_label("Check my listing later").first.check()
        page.get_by_role("button", name="Review session").click()
        if large:
            expect(page.get_by_text("One approval for 20 sites")).to_be_visible()
            expect(page.get_by_text("Session 2 · Site 20 of 20")).to_be_visible()
            expect(page.get_by_role("button", name="Start removal plan")).to_be_visible()
        expect(page.get_by_text("Use one removal link", exact=False)).to_be_visible()
        expect(page.get_by_text("Revisit this listing", exact=False)).to_be_visible()
        page.evaluate(AXE.read_text())
        assert not inspect(page, "mobile approval")
        browser.close()


def test_direct_observation_corpus_v1(controlled, site):
    """Expected versus observed surface labels, never a statement of deletion."""
    from collections import Counter

    make, _, _ = controlled
    browser = make(None)
    rule = reviewed.REVIEWED[BROKERS[0]]
    job = {
        "action": "observe",
        "url": rule.listing_origin + "/listing/Bennett-99",
        "workflow": rule.model_dump(mode="json"),
    }
    path = "/listing/Bennett-99"
    negative = '<main data-listing="Bennett-99">Record absent</main>'
    positive = negative.replace("absent", "visible")
    corpus = [
        ("healthy visible", positive, "visible"),
        ("healthy absent", negative, "absent"),
        ("wrong listing", negative.replace("99", "88"), "unknown"),
        ("soft 404", "<main>Not found</main>", "unknown"),
        ("blank", "<main></main>", "unknown"),
        ("script shell", negative + "<script></script>", "unknown"),
        ("consent", negative + "<button>Accept cookies</button>", "unknown"),
        ("bot wall", negative + '<div id="captcha"></div>', "unknown"),
        ("outage", (503, negative), "unknown"),
        ("rate limit", (429, negative), "unknown"),
        ("hard 404", (404, negative), "unknown"),
        ("redirect", (302, "", ("location", "/different")), "unknown"),
        ("conflict", positive + negative, "unknown"),
    ]
    observed = Counter()
    for label, page, expected in corpus:
        site.pages[path] = page
        actual = browser.visit(job)
        observed[expected, actual] += 1
        assert actual == expected, label
    assert all(url == path for _, _, url, _ in site.seen)
    print("Direct listing corpus v1", dict(observed))


def test_advisory_changes_after_fill(controlled, home, site):
    make, start, server = controlled
    grant = start(BROKERS[:1])
    browser = make(executor.Dispatcher(builtin=grant["grant_id"]))
    assert browser.advance() == "waiting_for_owner"
    browser.page.locator("p").evaluate("p => p.textContent='Please enter manually.'")
    assert home.decide(home.status()["tasks"][0]["id"], "allow").is_success
    assert browser.advance() == "submitted"
    assert len(site.posts()) == 1
    server.receive(message(now()))
    assert courier.poll_removals(home.profile.id) == 1
    assert executor.continuation(browser) == "confirmed"
    assert executor.continuation(browser) == "idle"
    assert sum(path.startswith("/confirm") for _, _, path, _ in site.seen) == 1
