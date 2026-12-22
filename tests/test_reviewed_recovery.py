"""Defects found in review: notices, outages, lost workers, mail timing and shared workers.

Invented identities and local TLS services only. The fixtures refuse any other destination.
"""

import secrets
from urllib.parse import parse_qs

import pyotp
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app import auth, autopilot, cases, courier, executor, followups, identity
from app import browser_tasks as work
from app import db as database
from app import operations as ops
from app.config import settings
from app.crypto import seal
from app.db import now
from app.main import app
from tests import test_reviewed as base
from tests.test_reviewed import BROKERS, EMAIL, FORM, marker, message
from tools.browser_client import Refused
from tools.reviewed_browser import binding, sentences, settled

home, site, controlled, handoff = base.home, base.site, base.controlled, base.handoff

PASSIVE = [
    "See our Terms of Service.",
    "Terms and Conditions",
    "Terms | Privacy | User Agreement",
    "Our terms of use prohibit bots.",
    "Automated requests are not accepted under our terms.",
    "Our Terms and Conditions do not allow A.I. agents, scripts or crawlers.",
    "Do not use AI agents to submit on your behalf.",
    "We do not accept requests from authorized agents or bots.",
    "Please submit this form manually. Our terms ban scripts.",
    "Automated submissions may be rejected.",
    "We prefer that a person completes this form by hand.",
    "This site uses automation to detect AI.",
    "Users must follow our terms, which forbid automation.",
    "You can opt out by submitting this form.",
    "By submitting this form you are requesting removal.",
    "We do not sell or share your details with third parties.",
    "We will acknowledge your request by email.",
    "We accept removal requests from residents of every state.",
    "This site publishes public records.",
]
BINDING = [
    "By submitting you agree to our terms.",
    "Our terms prohibit automation and by submitting you agree to them.",
    "You accept the Terms of Service.",
    "Submission is acceptance of our terms.",
    "By clicking you accept all of our terms and conditions.",
    "Use of this form is subject to our terms.",
    "By submitting you confirm you are not a bot.",
    "By continuing you are not a robot or an AI agent.",
    "I am not using automation.",
    "I certify that I am the person listed.",
    "I consent to receive calls.",
    "By clicking you give us permission to contact you.",
    "Automated requests are not accepted and a processing fee applies.",
    "Automation is not allowed. Subscribe to our newsletter.",
    "This form is for authorized agents only.",
    "Our terms have changed.",
    "Review our updated terms before you automate requests.",
    "We may share your details with third parties.",
    "We do not sell your details, but may pass them to our partners.",
    "You must sign in to submit manually.",
]


@pytest.mark.parametrize("notice", PASSIVE)
def test_passive_wording_is_inert(notice):
    assert not any(binding(s) for s in sentences(notice))


@pytest.mark.parametrize("notice", BINDING)
def test_agreements_attestations_and_changed_disclosures_hold(notice):
    assert any(binding(s) for s in sentences(notice))
    # A passive neighbour in the same paragraph cannot hide one.
    assert any(binding(s) for s in sentences("Our terms prohibit bots. " + notice))


def test_result_pages_keep_every_sentence_about_the_outcome():
    assert settled("Request received\nPlease avoid AI agents. Our terms prohibit bots.") == (
        "Request received"
    )
    for outcome in (
        "Automated request detected.",
        "Your automated submission was discarded.",
        "This request came from a bot and is void.",
        "By submitting you agree to our terms.",
        "Call us to finish.",
    ):
        assert settled("Request received\n" + outcome) != "Request received"


def begin(controlled, ids=BROKERS[:1]):
    make, start, _ = controlled
    return make(executor.Dispatcher(builtin=start(ids)["grant_id"]))


def allow(home, broker=None):
    task = next(
        t
        for t in home.status()["tasks"]
        if t["state"] == "waiting" and broker in (None, t["broker_id"])
    )
    assert home.decide(task["id"], "allow").is_success
    return task["id"]


def send(controlled, home):
    browser = begin(controlled)
    assert browser.advance() == "waiting_for_owner"
    allow(home)
    assert browser.advance() == "submitted"
    return browser


def kinds(home):
    with database.Sessions() as db:
        return {t["kind"] for t in ops.tasks(db, home.profile.id) if t["status"] == "open"}


def test_notices_on_every_page_leave_the_journey_automatic(controlled, home, site, monkeypatch):
    _, _, server = controlled
    notice = "<p>Our terms prohibit bots and AI agents. Please apply manually.</p>"
    site.pages["/removal"] = FORM + notice
    site.pages["POST", "/suppress"] = marker("Request received") + notice
    site.pages["/confirm"] = marker("Confirmation accepted") + notice
    site.pages["/listing/Bennett-99"] = (
        '<main data-listing="Bennett-99">Record absent</main>' + notice
    )
    browser = send(controlled, home)
    server.receive(message(now()))
    assert courier.poll_removals(home.profile.id) == 1
    assert executor.continuation(browser) == "confirmed"
    at = now()
    monkeypatch.setattr(followups, "now", lambda: at + 7 * ops.DAY + 5)
    assert executor.continuation(browser) == "absent"
    assert len(site.posts()) == 1


@pytest.mark.parametrize("notice", [BINDING[1], BINDING[6], BINDING[15], BINDING[17]])
def test_binding_text_stops_before_disclosure(controlled, home, site, notice):
    site.pages["/removal"] = FORM + f"<p>{notice}</p>"
    assert begin(controlled).advance() == "form_changed"
    assert not site.posts() and not home.status()["tasks"][0]["released"]


def test_ambiguous_result_text_is_not_a_receipt(controlled, home, site):
    site.pages["POST", "/suppress"] = marker("Request received") + "<p>Bot detected.</p>"
    browser = begin(controlled)
    assert browser.advance() == "waiting_for_owner"
    allow(home)
    assert browser.advance() == "delivery_uncertain"
    assert browser.advance() == "finished" and len(site.posts()) == 1


def test_outage_retries_itself_and_a_moved_form_does_not(controlled, home, site, monkeypatch):
    site.pages["/removal"] = (503, "busy")
    browser = begin(controlled)
    assert browser.advance() == "retry_later"
    assert home.status()["tasks"][0]["state"] == "queued"
    assert browser.advance() == "waiting"
    at = now()
    monkeypatch.setattr(work, "now", lambda: at + 20)
    site.pages["/removal"] = FORM
    assert browser.advance() == "waiting_for_owner"
    browser.close()
    assert home.decide(home.status()["tasks"][0]["id"], "cancel").is_success
    site.pages["/opt-out"] = (302, "", ("location", "/elsewhere"))
    assert begin(controlled, BROKERS[1:2]).advance() == "form_changed"
    assert not any(path == "/elsewhere" for _, _, path, _ in site.seen) and not site.posts()


def test_status_outage_does_not_abandon_a_finished_human_check(handoff, home, site, monkeypatch):
    _, browser, tid = handoff
    assert home.decide(tid, "open_check").is_success
    site.pages["/opt-out"] = base.CHECKED_FORM
    at = now()
    for step, (page, expected) in enumerate(
        [((503, "busy"), "check_pending"), (base.PASSED, "check_passed")], 1
    ):
        site.pages[base.STATUS] = page
        monkeypatch.setattr(work, "now", lambda step=step: at + 31 * step)
        assert browser.advance() == expected
    assert browser.advance() == "submitted" and len(site.posts()) == 1


def test_lost_response_is_one_send_and_never_replayed(controlled, home, site, monkeypatch):
    site.pages["POST", "/suppress"] = 0  # The server reads the request, then drops the line.
    browser = begin(controlled)
    assert browser.advance() == "waiting_for_owner"
    allow(home)
    assert browser.advance() == "delivery_uncertain"
    at = now()
    monkeypatch.setattr(work, "now", lambda: at + 1000)
    assert browser.advance() == "finished"
    assert len(site.posts()) == 1 and home.status()["tasks"][0]["state"] == "uncertain"


def test_worker_lost_after_fill_requeues_but_never_after_admission(
    controlled, home, site, monkeypatch
):
    make, start, _ = controlled
    base.commission(home, make, start)
    site.seen.clear()
    dispatcher = executor.Dispatcher(builtin=start(BROKERS[:1], "bounded")["grant_id"])
    lost = dispatcher.call("claim")
    for field in lost["fields"]:
        lost = dispatcher.call("field", lost, field=field)
    at = now()
    monkeypatch.setattr(work, "now", lambda: at + 200)
    with database.Sessions.begin() as db:
        work.recover(db, work.now())
    task = home.status()["tasks"][0]
    assert task["state"] == "queued" and not task["released"]
    with pytest.raises(Refused):
        dispatcher.call("admit", lost)
    monkeypatch.setattr(work, "now", lambda: at + 240)
    again = dispatcher.call("claim")
    for field in again["fields"]:
        again = dispatcher.call("field", again, field=field)
    assert dispatcher.call("admit", again)["admitted"]
    monkeypatch.setattr(work, "now", lambda: at + 500)
    browser = make(dispatcher)
    assert browser.advance() == "finished"
    assert home.status()["tasks"][0]["state"] == "uncertain" and not site.posts()


def test_confirmation_sent_before_the_receipt_was_recorded(controlled, home, db, monkeypatch):
    """The site mails at once. The courier may even read past it before the receipt lands."""
    _, _, server = controlled
    box = db.get(autopilot.Mailbox, home.profile.id)
    before = box.cursor or 0
    browser = begin(controlled)
    assert browser.advance() == "waiting_for_owner"
    allow(home)
    call = browser.gateway.call

    def slow(action, *args, **kwargs):
        if action == "result":
            server.receive(message(now() - 4))
            with database.Sessions.begin() as session:
                session.get(autopilot.Mailbox, home.profile.id).cursor = before + 1
        return call(action, *args, **kwargs)

    monkeypatch.setattr(browser.gateway, "call", slow)
    assert browser.advance() == "submitted"
    assert courier.poll_removals(home.profile.id) == 1
    assert executor.continuation(browser) == "confirmed"


def test_old_mail_with_the_same_reference_is_refused(controlled, home):
    send(controlled, home)
    at = now()
    with database.Sessions.begin() as db:
        for sent in (at - 3600, at + 3600):
            assert not followups.ingest(db, home.profile.id, "test", message(sent), at)


@pytest.mark.parametrize("change", ["failed", "replaced"])
def test_mailbox_change_keeps_approved_listing_checks(
    controlled, home, site, db, monkeypatch, change
):
    browser = send(controlled, home)
    db.expire_all()
    if change == "failed":
        db.get(autopilot.Mailbox, home.profile.id).status = "failed"
        db.commit()
        with database.Sessions.begin() as session:
            followups.expire(session, now())
    else:
        with database.Sessions.begin() as session:
            followups.stop(session, pid=home.profile.id, mail_only=True)
    row = home.status()["followups"][0]
    assert row["confirmation"] == "mailbox_changed" and row["active"] and len(row["due"]) == 3
    assert "confirm" in kinds(home)
    at = now()
    monkeypatch.setattr(followups, "now", lambda: at + 7 * ops.DAY + 5)
    site.pages["/listing/Bennett-99"] = '<main data-listing="Bennett-99">Record absent</main>'
    assert executor.continuation(browser) == "absent"
    assert not any(path.startswith("/confirm") for _, _, path, _ in site.seen)


@pytest.mark.parametrize("explicit", [False, True])
def test_only_an_unrequested_end_leaves_a_task(controlled, home, db, client, explicit):
    send(controlled, home)
    assert "confirm" not in kinds(home)
    if explicit:
        assert client.post("/api/browser/revoke", json={"profile_id": home.profile.id}).is_success
    else:
        db.expire_all()
        home.profile.policy_version += 1
        db.commit()
        with database.Sessions.begin() as session:
            followups.expire(session, now())
    row = home.status()["followups"][0]
    assert not row["active"] and not row["due"]
    assert ({"confirm", "recheck"} <= kinds(home)) is (not explicit)


def test_last_unsettled_check_returns_to_the_owner(controlled, home, site, monkeypatch):
    browser = send(controlled, home)
    site.pages["/listing/Bennett-99"] = '<main data-listing="Bennett-99">Record visible</main>'
    at = now()
    for day, last in ((7, False), (9, False), (30, True)):
        monkeypatch.setattr(followups, "now", lambda day=day: at + day * ops.DAY + 5)
        assert executor.continuation(browser) == "visible"
        assert ("recheck" in kinds(home)) is last
    assert home.case().verification != "verified" and len(site.posts()) == 1


@pytest.fixture
def neighbour(controlled, home, db):
    """A second adult with a separate account, browser session, listing and email."""
    password, secret = secrets.token_urlsafe(24), pyotp.random_base32()
    user = auth.create_user(db, "neighbour", password)
    user.totp = seal(secret, "totp:" + user.id)
    person = db.scalar(select(identity.Profile).filter_by(owner_id=user.id))
    person.synthetic = False
    fields = dict(
        first_name="Jordan",
        last_name="Sample",
        email="jordan@example.test",
        birth_year="1980",
        city="Testville",
        state="TN",
    )
    identity.save_profile(
        db,
        user,
        person,
        dict(
            authorized=True,
            identifiers=[
                dict(kind=k, value=v, discover=True, brokers=BROKERS if k == "email" else [])
                for k, v in fields.items()
            ],
        ),
    )
    bid = BROKERS[2]
    url = f"https://{ops.broker(bid)['domains'][0]}/listing/Sample-77"
    facts = dict(name="Jordan Sample", email=fields["email"], birth_year="1980", url=url)
    cases.record(db, person, bid, facts, now())
    db.commit()
    web = TestClient(app, headers={"origin": settings.origin})
    login = web.post(
        "/api/login",
        json=dict(username="neighbour", password=password, otp=pyotp.TOTP(secret).now()),
    )
    assert login.is_success, login.text
    web.headers["X-CSRF-Token"] = login.json()["csrf"]
    plan = home.plan(ids=(bid,), method="builtin") | dict(profile_id=person.id)
    preview = web.post("/api/browser/preview", json=plan)
    assert preview.is_success, preview.text
    db.refresh(user)
    user.last_step = -1
    db.commit()
    started = web.post(
        "/api/browser/start",
        json=plan
        | dict(
            token=preview.json()["token"],
            acknowledged=True,
            verification=dict(password=password, otp=pyotp.TOTP(secret).now()),
        ),
    )
    assert started.is_success, started.text

    def tasks():
        return web.get("/api/browser", params=dict(profile_id=person.id)).json()["tasks"]

    def decide(task_id, choice):
        return web.post(
            "/api/browser/decision",
            json=dict(profile_id=person.id, task_id=task_id, decision=choice),
        )

    return tasks, decide


def test_waiting_adult_delays_no_one_else(controlled, home, site, neighbour, monkeypatch):
    """Two adults, one dispatcher and real worker processes. The first owner answers last."""
    make, start, server = controlled
    tasks, decide = neighbour
    done = send(controlled, home)
    done.close()
    server.receive(message(now()))
    assert courier.poll_removals(home.profile.id) == 1
    site.seen.clear()
    start(BROKERS[1:2])
    port = site.resolve("controlled.test")[0][1]
    monkeypatch.setattr(
        executor.PrivateBrowser, "_entrypoint", lambda _: ["tests.reviewed_pipe", str(port)]
    )
    log = []

    def idle(_):
        """Runs only while every open form waits for its owner."""
        assert len(log) < 40
        theirs = next((t for t in tasks() if t["state"] == "waiting"), None)
        mine = next((t for t in home.status()["tasks"] if t["state"] == "waiting"), None)
        if theirs:
            log.append("second")
            assert not home.decide(theirs["id"], "allow").is_success
            assert decide(theirs["id"], "allow").is_success
        elif mine and not tasks():
            # The other adult and the approved email link are finished before this answer.
            assert any(path.startswith("/confirm") for _, _, path, _ in site.seen)
            log.append("first")
            assert home.decide(mine["id"], "allow").is_success
        else:
            log.append("idle")

    monkeypatch.setattr(executor.time, "sleep", idle)
    executor.cycle(executor.PrivateBrowser)
    assert [x for x in log if x != "idle"] == ["second", "first"]
    bodies = {host: parse_qs(body) for _, host, _, body in site.posts()}
    assert len(site.posts()) == len(bodies) == 2
    own = {body["email"][0]: body["listing"][0].rsplit("/", 1)[1] for body in bodies.values()}
    assert own == {EMAIL: "Bennett-99", "jordan@example.test": "Sample-77"}


def test_one_failing_worker_leaves_other_lanes_running(monkeypatch):
    monkeypatch.setattr(settings, "builtin", True)
    monkeypatch.setattr(settings, "demo", False)
    monkeypatch.setattr(executor, "_grants", lambda: {"bad": [None], "good": ["a", "b"]})
    monkeypatch.setattr(executor, "continuation", lambda _: "idle")
    seen, closed = [], []

    class Fake:
        def __init__(self, dispatcher):
            self.gate = dispatcher
            self.states = iter(["submitted", "finished"])

        def advance(self):
            if self.gate.builtin == "bad":
                raise RuntimeError("worker failed")
            state = next(self.states)
            seen.append((self.gate.child, state))
            return state

        def close(self):
            closed.append(self)

    executor.cycle(Fake)
    assert seen == [("a", "submitted"), ("a", "finished"), ("b", "submitted"), ("b", "finished")]
    assert len(closed) == 4  # Both lanes, two sessions for one, and the follow-up browser.
