"""Controlled qualification. Household mode, synthetic TLS origins, no public routes."""

import imaplib
import json
import re
import shutil
import socket
import ssl
from datetime import UTC, datetime, timedelta
from email.utils import formatdate
from urllib.parse import parse_qs, parse_qsl, urlsplit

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
from tests import renderer_pipe
from tests import test_agent_browser as fixtures
from tests.mailserver import MailServer, certificate
from tests.test_agent_browser import BROKERS, EMAIL
from tools import reviewed_https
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
    workers, processes = [], []
    context = ssl.create_default_context(cafile=str(tmp_path / "fixture.crt"))
    context.check_hostname = False
    monkeypatch.setattr(reviewed_https, "resolve", site.resolve)
    monkeypatch.setattr(reviewed_https, "create_default_context", lambda: context)

    def fetch(url, fields):
        import http.client

        try:
            return reviewed_https.fetch(url, fields)
        except (http.client.HTTPException, OSError):
            return {"status": 503, "body": ""}

    def connect(path, uid):
        assert path == executor.RENDER and uid == 11001
        return renderer_pipe.open_renderer(processes)

    monkeypatch.setattr(executor, "connect", connect)
    monkeypatch.setattr(executor, "document", fetch)

    def make(dispatcher, *, inspect_dom=False):
        # Keep parser-only jobs and direct DOM injection inside the local
        # fixture. The packaged worker has no command for either operation.
        if renderer_pipe.packaged() and not inspect_dom:
            worker = executor.PrivateBrowser(dispatcher)
            workers.append(worker)
            return worker
        worker = ReviewedBrowser(
            dispatcher,
            lambda method, url, body: fetch(
                url, dict(parse_qsl(body)) if method == "POST" else None
            ),
            launch=dict(executable_path=shutil.which("chromium"), chromium_sandbox=False),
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
        if isinstance(browser, executor.PrivateBrowser) or (
            browser.browser and browser.browser.is_connected()
        ):
            browser.close()
    for process in processes:
        assert process.wait(timeout=12) == 0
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


@pytest.mark.parametrize(
    "notice",
    [
        "",
        "Prefer manual entry",
        "Please do not use AI agents",
        "Our terms of service prohibit automated submissions.",
    ],
)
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
        FORM + "<p>Our terms prohibit automation. By submitting you agree to our terms.</p>",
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
def twenty(controlled, home, site):
    return selected_sites(controlled, home, site, 20)


def selected_sites(controlled, home, site, count):
    """Test-only rules for exact release routes, using the production resolver."""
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
        url = urlsplit(candidate["url"])
        if url.path in ("/opt-out", "/suppress", "/confirm") or not url.path:
            continue
        path = url.path
        if (
            domain not in (url.hostname, url.hostname.removeprefix("www."))
            or url.query
            or url.fragment
        ):
            continue
        if not re.fullmatch(r"/[a-zA-Z0-9_-]+(/[a-zA-Z0-9_-]+)*", path):
            continue
        rule = reviewed.Workflow(
            **(
                spec(BROKERS[0])
                | dict(
                    broker=bid,
                    controller=bid,
                    origin="https://" + url.hostname,
                    listing_origin="https://" + domain,
                    open=path,
                )
            )
        )
        reviewed.REVIEWED[bid] = rule
        if bid not in {r["broker_id"] for r in work.executor_destinations()}:
            del reviewed.REVIEWED[bid]
            continue
        site.pages[path] = FORM
        extra.append(bid)
        if len(extra) == count - 4:
            break
    assert len(extra) == count - 4
    assert work.destinations() == routes_before
    home.confirm(*extra)
    selected = BROKERS[:4] + extra
    return selected


def test_32_target_limit_and_separate_remainder(controlled, home, site, monkeypatch):
    _, start, server = controlled
    selected = selected_sites(controlled, home, site, 33)
    rejected = home.preview(ids=selected, method="builtin", mode="bounded")
    assert rejected.status_code == 422
    assert not home.status()["tasks"] and not site.posts()
    at = now()
    grant = start(selected[:32], "bounded")
    assert grant["sessions"] == [16, 16] and grant["expires"] <= now() + 1800
    executor.cycle(executor.PrivateBrowser)
    assert len(site.posts()) == len({host for _, host, _, _ in site.posts()}) == 32
    assert all(
        host != urlsplit(reviewed.REVIEWED[selected[-1]].origin).hostname
        for _, host, _, _ in site.seen
    )
    assert [(c["claims"], c["budget"]) for c in home.status()["session"]["sessions"]] == [
        (16, 32),
        (16, 32),
    ]
    # The last request needs a separate preview and approval. Preview has no side effect.
    assert home.preview(ids=selected[32:], method="builtin", mode="bounded").is_success
    assert not home.status()["tasks"]
    later = at + 3600
    for module in (courier, followups, database):
        monkeypatch.setattr(module, "now", lambda: later)
    server.receive(message(later - 10))
    server.receive(message(later - 10))
    assert courier.poll_removals(home.profile.id) == 1
    executor.cycle(executor.PrivateBrowser)
    assert sum(path.startswith("/confirm") for _, _, path, _ in site.seen) == 1
    assert len(site.posts()) == 32
    assert sum(r["confirmation"] == "completed" for r in home.status()["followups"]) == 1


def test_twenty_one_approval_no_interventions(controlled, home, site, twenty, monkeypatch):
    make, start, server = controlled
    grant = start(twenty, "bounded")
    assert grant["sessions"] == [16, 4] and grant["token"] is None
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


CHECK_REF = "PrivateCheck_01234567890123456"
STATUS = "/check-state/" + CHECK_REF
PASSED = f'<main data-reference="{CHECK_REF}">Verification complete</main>'
PENDING = PASSED.replace("complete", "pending")
CHECKED_FORM = FORM.replace("<form ", f'<form data-check="{CHECK_REF}" ')


def human_gate(site):
    rule = reviewed.REVIEWED[BROKERS[1]]
    reviewed.REVIEWED[BROKERS[1]] = reviewed.Workflow(
        **(
            rule.model_dump()
            | dict(
                human_check=dict(
                    verify="/human",
                    status="/check-state",
                    prompt="Human check needed",
                    passed="Verification complete",
                    pending="Verification pending",
                )
            )
        )
    )
    site.pages["/opt-out"] = (
        f'<main class="captcha" data-reference="{CHECK_REF}">Human check needed</main>'
    )
    site.pages[STATUS] = PENDING


def test_twenty_selections_one_approval_with_interruptions(
    controlled, home, site, monkeypatch, twenty
):
    make, start, server = controlled
    selected = twenty
    human_gate(site)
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
    task = next(t for t in remaining if t["result"] == "human_required")
    assert task["state"] == "handoff" and not task["released"]
    assert not home.decide(task["id"], "resume").is_success
    assert not any(r[2] == STATUS for r in site.seen)
    assert home.decide(task["id"], "open_check").json()["url"] == (
        reviewed.REVIEWED[BROKERS[1]].origin + "/human/" + CHECK_REF
    )
    assert not home.decide(task["id"], "open_check").is_success
    browser.close()
    browser = make(executor.Dispatcher(builtin=first["grant_id"], child=children[1]))
    assert [browser.advance() for _ in range(5)] == ["submitted"] * 4 + ["finished"]
    browser.close()
    # Independent work ran while the owner was away. No additional click to resume.
    assert len(site.posts()) == 17
    monkeypatch.setattr(work, "now", lambda: at + 241)
    browser = make(dispatcher)
    assert browser.advance() == "check_pending"
    assert browser.advance() == "waiting"
    assert len(site.posts()) == 17
    browser.close()
    # Simulate a successful private verification at the controlled service.
    site.pages[STATUS] = PASSED
    site.pages["/opt-out"] = CHECKED_FORM
    monkeypatch.setattr(work, "now", lambda: at + 272)
    executor.cycle(make)
    assert CHECK_REF not in json.dumps(home.status())
    assert sum(r[2] == STATUS for r in site.seen) == 2
    browser = make(None)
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


def test_ambiguous_links_require_owner_check_without_losing_monitoring(controlled, home, site):
    make, start, server = controlled
    grant = start(BROKERS[:1])
    browser = make(executor.Dispatcher(builtin=grant["grant_id"]))
    assert browser.advance() == "waiting_for_owner"
    tid = home.status()["tasks"][0]["id"]
    assert home.decide(tid, "allow").is_success
    assert browser.advance() == "submitted"
    raw = message(now())
    server.receive(raw)
    server.receive(raw.replace(TOKEN.encode(), b"B" * 32))
    courier.poll_removals(home.profile.id)
    row = home.status()["followups"][0]
    assert row["confirmation"] == "ambiguous" and row["due"] and row["active"]
    with database.Sessions() as db:
        assert db.get(followups.BrowserFollowup, tid).handle is None
        assert any(t["kind"] == "confirm" for t in ops.tasks(db, home.profile.id))
    assert executor.continuation(browser) == "idle"
    assert not any("/confirm" in path for _, _, path, _ in site.seen)


def test_stop_during_visit_discards_late_receipt(controlled, home, monkeypatch):
    make, start, server = controlled
    grant = start(BROKERS[:1])
    browser = make(executor.Dispatcher(builtin=grant["grant_id"]))
    assert browser.advance() == "waiting_for_owner"
    tid = home.status()["tasks"][0]["id"]
    assert home.decide(tid, "allow").is_success
    assert browser.advance() == "submitted"
    server.receive(message(now()))
    assert courier.poll_removals(home.profile.id) == 1

    def stop_during_visit(job):
        assert job["action"] == "confirm"
        assert home.decide(tid, "stop_followup").is_success
        return "confirmed"

    monkeypatch.setattr(browser, "visit", stop_during_visit)
    assert executor.continuation(browser) == "discarded"
    assert executor.continuation(browser) == "idle"
    row = home.status()["followups"][0]
    assert not row["active"] and row["confirmation"] == "uncertain"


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
    assert_cleared(browser)
    assert not site.posts()


def assert_cleared(browser):
    if isinstance(browser, executor.PrivateBrowser):
        assert browser.packet is browser.rule is browser.pending is browser.job is None
    else:
        assert browser.task is None
    assert not browser.values


@pytest.mark.parametrize("large", [False, True])
def test_reviewed_mobile_plan(controlled, client, request, large, site, home, monkeypatch):
    if large:
        request.getfixturevalue("twenty")
        human_gate(site)
    from pathlib import Path

    from playwright.sync_api import expect, sync_playwright

    from web.tests.accessibility import AXE, inspect

    if not Path("web/dist/index.html").exists() or not AXE.exists():
        pytest.skip("Build the web client and install axe first")

    private_url = reviewed.REVIEWED[BROKERS[1]].origin + "/human/" + CHECK_REF
    opened = []

    def intercept(route):
        req = route.request
        if req.url == private_url:
            assert not req.headers.get("referer") and not req.headers.get("cookie")
            opened.append(req.url)
            return route.fulfill(content_type="text/html", body="<p>Private verification here</p>")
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
        page.context.route("**/*", intercept)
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
        if large:
            _, _, server = controlled
            creds = home.credentials()
            form = page.locator("form").filter(has_text="One approval for 20 sites")
            form.get_by_label("Current password").fill(creds["password"])
            form.get_by_label("Fresh authenticator code").fill(creds["otp"])
            form.get_by_label("I approve only").check()
            form.get_by_role("button", name="Start removal plan").click()
            expect(page.get_by_text("Session 2 · 4 sites · 0 of 8 attempts used")).to_be_visible()
            executor.cycle(executor.PrivateBrowser)
            assert len(site.posts()) == 19
            page.reload(wait_until="networkidle")
            expect(page.get_by_text("Needs you · 1", exact=True)).to_be_visible()
            assert CHECK_REF not in page.content()
            page.evaluate(AXE.read_text())
            assert not inspect(page, "mobile private handoff")
            with page.context.expect_page() as result:
                page.get_by_role("button", name="Open private check").press("Enter")
            private = result.value
            expect(private.get_by_text("Private verification here")).to_be_visible()
            assert private.evaluate("window.opener === null")
            assert opened == [private_url]
            expect(page.get_by_text("Waiting for verification", exact=True)).to_be_visible()
            assert not page.get_by_role("button", name="Resume after the check").count()
            # The stand-in represents a person completing verification privately.
            # Neither the application nor its browser handles the challenge answer.
            private.close()
            page.close()
            site.pages[STATUS] = PASSED
            site.pages["/opt-out"] = CHECKED_FORM
            at = now()
            monkeypatch.setattr(work, "now", lambda: at + 31)
            executor.cycle(executor.PrivateBrowser)
            assert len(site.posts()) == len({host for _, host, _, _ in site.posts()}) == 20
            assert not home.status()["tasks"]
            monkeypatch.setattr(courier, "now", lambda: at + 3700)
            monkeypatch.setattr(followups, "now", lambda: at + 3700)
            monkeypatch.setattr(database, "now", lambda: at + 3700)
            server.receive(message(at + 3600))
            assert courier.poll_removals(home.profile.id) == 1
            executor.cycle(executor.PrivateBrowser)
            assert sum(path.startswith("/confirm") for _, _, path, _ in site.seen) == 1
            print(
                "Mobile one approval, 20 accepted, 19 without help, 1 private handoff, 0 restarts by owner, 1 delayed confirmation"
            )
        browser.close()


def test_direct_observation_corpus_v1(controlled, site):
    """Expected versus observed surface labels, never a statement of deletion."""
    from collections import Counter

    make, _, _ = controlled
    browser = make(None, inspect_dom=True)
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
    browser = make(executor.Dispatcher(builtin=grant["grant_id"]), inspect_dom=True)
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


@pytest.fixture
def handoff(controlled, home, site):
    make, start, _ = controlled
    commission(home, make, start)
    site.seen.clear()
    human_gate(site)
    grant = start([BROKERS[1]], "bounded")
    dispatcher = executor.Dispatcher(builtin=grant["grant_id"])
    browser = make(dispatcher)
    assert browser.advance() == "human_required"
    task = home.status()["tasks"][0]
    assert task["state"] == "handoff" and not task["released"]
    assert browser.advance() == "finished"
    assert not site.posts()
    return dispatcher, browser, task["id"]


@pytest.mark.parametrize(
    "failure",
    [
        "wrong_reference",
        "changed_form",
        "expired",
        "revoke",
        "redirect",
        "pending",
        "crash",
        "pause",
        "changed_rule",
    ],
)
def test_check_requires_matching_evidence_and_fresh_scope(
    handoff, home, site, client, monkeypatch, failure
):
    from tools.browser_client import Refused

    dispatcher, browser, tid = handoff
    assert home.decide(tid, "open_check").is_success
    at = now()
    monkeypatch.setattr(work, "now", lambda: at + 31)
    site.pages[STATUS] = PASSED
    site.pages["/opt-out"] = CHECKED_FORM
    if failure == "expired":
        monkeypatch.setattr(work, "now", lambda: at + 1900)
    if failure == "revoke":
        assert client.post("/api/browser/revoke", json={"profile_id": home.profile.id}).is_success
    if failure in ("expired", "revoke"):
        with pytest.raises(Refused):
            browser.advance()
        assert len(site.seen) == 1
    elif failure == "crash":
        packet = dispatcher.call("claim")
        assert packet["check_url"].endswith(STATUS)
        with pytest.raises(Refused):
            dispatcher.call("field", packet, field="email")
        monkeypatch.setattr(work, "now", lambda: at + 300)
        assert browser.advance() == "finished"
        with pytest.raises(Refused):
            dispatcher.call("result", packet, outcome="check_passed")
    elif failure == "pending":
        site.pages[STATUS] = PENDING
        for i in range(work.CHECK_LIMIT):
            monkeypatch.setattr(work, "now", lambda i=i: at + 31 * (i + 1))
            assert browser.advance() == "check_pending"
        assert browser.advance() == "finished"
        assert home.status()["tasks"][0]["result"] == "check_unconfirmed"
    elif failure in ("wrong_reference", "redirect"):
        site.pages[STATUS] = (
            PASSED.replace(CHECK_REF, REF)
            if failure == "wrong_reference"
            else (302, "", ("location", "/unapproved"))
        )
        assert browser.advance() == "check_unknown"
        assert browser.advance() == "finished"
        assert len(site.seen) == 2
    else:
        assert browser.advance() == "check_passed"
        if failure == "pause":
            assert client.post(
                "/api/brokers/" + BROKERS[1] + "/pause", json={"paused": True}
            ).is_success
        if failure == "changed_rule":
            rule = reviewed.REVIEWED[BROKERS[1]]
            reviewed.REVIEWED[BROKERS[1]] = rule.model_copy(update={"revision": 2})
        if failure == "changed_form":
            site.pages["/opt-out"] = FORM
            assert browser.advance() == "form_changed"
        assert browser.advance() == "finished"
    assert not site.posts()
    assert all(not t["released"] for t in home.status()["tasks"])


def test_check_never_releases_after_stop_at_admission(handoff, home, site, client, monkeypatch):
    from tools.browser_client import Refused

    dispatcher, browser, tid = handoff
    assert home.decide(tid, "open_check").is_success
    at = now()
    monkeypatch.setattr(work, "now", lambda: at + 31)
    site.pages[STATUS] = PASSED
    site.pages["/opt-out"] = CHECKED_FORM
    assert browser.advance() == "check_passed"
    real = dispatcher.call

    def call(action, *args, **kwargs):
        if action == "admit":
            assert browser.values["email"] == EMAIL
            assert client.post("/api/stop", json=dict(stopped=True)).is_success
        return real(action, *args, **kwargs)

    monkeypatch.setattr(dispatcher, "call", call)
    with pytest.raises(Refused):
        browser.advance()
    assert not site.posts()
    assert_cleared(browser)


def test_revoking_parent_fences_both_workers(controlled, home, twenty, site, client):
    from tools.browser_client import Refused

    _, start, _ = controlled
    plan = start(twenty, "bounded")
    with database.Sessions() as db:
        grant = db.get(work.BrowserGrant, home.profile.id)
        children = work.unseal(grant.encrypted, work._context(grant))["children"]
    workers = [executor.Dispatcher(builtin=plan["grant_id"], child=key) for key in children]
    packets = [worker.call("claim") for worker in workers]
    assert client.post("/api/browser/revoke", json=dict(profile_id=home.profile.id)).is_success
    for worker, packet in zip(workers, packets, strict=True):
        with pytest.raises(Refused):
            worker.call("field", packet, field="email")
        with pytest.raises(Refused):
            worker.call("claim")
    status = home.status()
    assert not status["session"] and len(status["tasks"]) == 20
    assert all(t["result"] == "stopped" and not t["released"] for t in status["tasks"])
    assert not site.seen


def test_reviewed_routes_cannot_broaden_other_clients_or_follow_moved_targets(twenty, monkeypatch):
    from app import routes

    bid = twenty[-1]
    assert not any(r["broker_id"] == bid and r["purpose"] == "removal" for r in work.destinations())
    source = routes.guided()

    def exposed():
        return any(r["broker_id"] == bid for r in work.executor_destinations())

    assert exposed()
    for change in (dict(covers=["sibling"]), dict(url="https://elsewhere.test/moved")):
        monkeypatch.setattr(
            routes,
            "guided",
            lambda change=change: tuple(r | change if r["id"] == bid else r for r in source),
        )
        assert not exposed()
    sibling = next(r for r in source if r["id"] == bid) | dict(id="unrelated")
    monkeypatch.setattr(routes, "guided", lambda: (*source, sibling))
    assert not exposed()
