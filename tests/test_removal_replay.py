"""TLS + IMAP replays. Only the public first-step labels come from the observations.

All hosts, field names, tokens, receipts and second steps are invented. The test
dispatcher has no path to a real broker or inbox. No fixture is a release rule.
"""

import imaplib
import json
import socket
import ssl
from concurrent.futures import ThreadPoolExecutor
from email.message import EmailMessage
from email.utils import formatdate
from threading import Barrier
from urllib.parse import parse_qs

import pytest
from fastapi import HTTPException

from app import autopilot, courier, identity, visit_mail, visit_worker, visits
from app.crypto import seal
from app.db import now
from app.workflows.web import Confirmation, Recipe, Step
from tests import renderer_pipe, test_web_visits
from tests.formsite import fictional_site
from tests.mailserver import MailServer, certificate
from tools import reviewed_https

home = test_web_visits.home
HOST = "profiles.example.test"
ORIGIN = "https://" + HOST
LISTING = ORIGIN + "/person/river-fixture"
EMAIL = "river@example.test"
TOKEN = "fixture_only_1234567890"
LINK = ORIGIN + "/verify?t=" + TOKEN
CONFIRM = Confirmation(
    sender="notices.example.test",
    sender_address="support@notices.example.test",
    subject="Confirm listing removal",
    instruction="Confirm removal",
    host=HOST,
    prefix="/verify?t=",
    hours=2,
    success="Fixture suppression confirmed",
)
RECEIPT = "Fixture removal submitted. Verify by email."
IDCRAWL = "optery-22236"


def message(
    link=LINK,
    *,
    sent=None,
    text="Confirm removal",
    verdict="pass",
    subject=CONFIRM.subject,
    sender=CONFIRM.sender_address,
):
    msg = EmailMessage()
    msg["Authentication-Results"] = f"mx.mail.test; dmarc={verdict} header.from={CONFIRM.sender}"
    msg["From"] = sender
    msg["To"] = EMAIL
    msg["Subject"] = subject
    msg["Date"] = formatdate(sent or now(), usegmt=True)
    msg.set_content(text + " " + link)
    msg.add_alternative(f'<p><a href="{link}">{text}</a></p>', subtype="html")
    return msg.as_bytes()


def recipe(site=IDCRAWL, c=CONFIRM):
    fields = (
        {"profile_url": "page", "email": "contact"}
        if site == IDCRAWL
        else (
            {"name": "person", "email": "contact"}
            if site == "fastpeoplesearch"
            else {"email": "contact"}
        )
    )
    return Recipe(
        version=2,
        revision=1,
        site=site,
        start=ORIGIN + "/start",
        hosts=(HOST,),
        listing_prefix=ORIGIN + "/person/",
        terms="",
        goal="removal",
        success=RECEIPT,
        failure=("Request rejected", "Verification failed"),
        confirmation=c,
        steps=(
            Step(action="goto", host=HOST),
            *(
                [Step(action="captcha", host=HOST, selector="#check", passed="#passed")]
                if site == IDCRAWL
                else []
            ),
            Step(
                action="fill",
                host=HOST,
                fields={k: f'input[name="{v}"]' for k, v in fields.items()},
            ),
            Step(
                action="click",
                host=HOST,
                selector="button",
                text="Submit",
                submit=True,
                post=ORIGIN + "/send",
                form_fields={v: k for k, v in fields.items()},
            ),
            Step(action="expect", host=HOST, selector="main"),
        ),
    )


@pytest.fixture
def inbox(tmp_path, monkeypatch):
    cert = certificate(tmp_path / "mail.pem")
    server = MailServer(cert)

    class LocalIMAP(imaplib.IMAP4_SSL):
        def _create_socket(self, timeout):
            raw = socket.create_connection(("127.0.0.1", server.ports[993]), timeout)
            return ssl.create_default_context(cafile=str(cert)).wrap_socket(
                raw, server_hostname=self.host
            )

    monkeypatch.setattr(courier.mail, "PublicIMAP", LocalIMAP)
    monkeypatch.setitem(courier.VERDICTS, "imap.mail.test", "mail.test")
    yield server
    server.close()


@pytest.fixture
def replay(db, home, adult, profile, tmp_path, monkeypatch, inbox):
    visits.stop(db, pid=profile.id)
    details = dict(email=EMAIL, profile_url=LISTING, phone="5555550101", name="River Example")
    identity.save_profile(
        db, adult, profile, {"identifiers": [dict(kind=k, value=v) for k, v in details.items()]}
    )
    db.add(
        autopilot.Mailbox(
            profile_id=profile.id,
            revision="loop",
            status="ok",
            validity=inbox.validity,
            encrypted=seal(
                dict(imap="imap.mail.test", address=EMAIL, password="app-password"),
                f"mailbox:{profile.id}:loop",
            ),
        )
    )
    db.commit()
    processes = []
    with fictional_site(tmp_path) as site:
        ctx = ssl.create_default_context(cafile=str(tmp_path / "fixture.crt"))
        ctx.check_hostname = False
        monkeypatch.setattr(reviewed_https, "resolve", site.resolve)
        monkeypatch.setattr(reviewed_https, "create_default_context", lambda: ctx)

        def connect(path, uid):
            assert path == visit_worker.RENDER and uid == 11001
            return renderer_pipe.open_renderer(processes)

        def relay(request, hosts):
            assert set(hosts) == {HOST}
            return reviewed_https.resource(**request)

        monkeypatch.setattr(visit_worker, "connect", connect)
        monkeypatch.setattr(visit_worker, "relay", relay)

        def approve(rule):
            monkeypatch.setitem(visits.PROGRAMS, rule.site, rule)
            assert not rule.qualified()
            row = visits.approve(db, profile, rule, visits.values(profile, rule))
            row.state = "queued"
            db.commit()
            return row

        def execute(row):
            db.commit()
            visit_worker.execute((row.profile_id, row.site))
            db.refresh(row)
            db.commit()
            return row.state

        yield site, approve, execute
    for process in processes:
        assert process.wait(timeout=10) == 0


# Observed public labels only. The provider's natural pass is simulated locally.
FIRST = """<h1>Remove My Information</h1><h2>Request Information Removal</h2>
<form action="/send" method="post"><label>IDCrawl Page URL<input name=page type=url></label>
<a href="#help">What is this?</a><label>Email Address<input type=email name=contact></label>
<div id=check>I'm not a robot</div><span id=passed>Passed</span>
<button type=submit>Submit</button></form>
<footer>Our terms prohibit automated submissions.</footer>
<script>localStorage.setItem('visit','same-grant'); document.cookie='attempt=fixture; Secure; SameSite=Strict'</script>"""


def test_idcrawl_same_grant_two_browsers_and_concurrent_mail(db, replay, inbox, adult):
    site, approve, execute = replay
    row = approve(recipe())
    site.pages["/start"] = FIRST
    site.pages["POST", "/send"] = f"<main>{RECEIPT}</main>"
    site.pages["/verify"] = f"""<main>Verification failed</main><script>
      if(localStorage.getItem('visit')==='same-grant' && document.cookie==='attempt=fixture')
        document.querySelector('main').innerText='{CONFIRM.success}'</script>"""
    assert execute(row) == "pending_mail"
    assert row.storage and "same-grant" not in row.storage
    assert visits.read(row)["captcha"] == "natural"
    assert len(site.posts()) == 1 and parse_qs(site.posts()[0][3]) == dict(
        page=[LISTING], contact=[EMAIL]
    )
    pid = row.profile_id
    inbox.receive(message())
    start = Barrier(2)

    def poll():
        start.wait(timeout=5)
        return visit_mail.poll(pid)

    with ThreadPoolExecutor(max_workers=2) as workers:
        results = [workers.submit(poll) for _ in range(2)]
        assert sorted(task.result(timeout=15) for task in results) == [0, 1]
    db.refresh(row)
    assert row.state == "queued" and TOKEN not in json.dumps(visits.status(pid, adult, db))
    assert execute(row) == "confirmed"
    assert not row.transient and not row.storage
    assert visits.report(row, visits.read(row))["signal"] == "confirmed"
    assert [path.split("?")[0] for _, _, path, _ in site.seen] == ["/start", "/send", "/verify"]
    assert visit_mail.poll(pid) == 0


def pending(db, rule, approve):
    """Stop just after a simulated initial request. No browser or real message."""
    row = approve(rule)
    d = visits.read(row)
    d.update(admitted=now() - 10, deadline=now() + 300, sent=True, removal_step=len(rule.steps))
    visits.save(row, d)
    row.state = "pending_mail"
    db.commit()
    return row


def continuation(bid):
    fields = {"profile_url": "record"} if bid == "fastpeoplesearch" else {"phone": "phone"}
    c = Confirmation(
        **(
            CONFIRM.model_dump()
            | dict(
                fields=fields,
                listing="output",
                button="button",
                label="Finish removal",
                post=ORIGIN + "/finish",
            )
        )
    )
    return recipe(bid, c)


@pytest.mark.parametrize("bid", ["fastpeoplesearch", "usphonebook"])
def test_mail_opens_a_form_not_a_receipt(db, replay, inbox, bid):
    site, approve, execute = replay
    rule = continuation(bid)
    fields = rule.confirmation.fields
    row = pending(db, rule, approve)
    name = next(iter(fields.values()))
    site.pages["/verify"] = f"""<output>{LISTING}</output>
    <form method=post action=/finish><input name={name}><button>Finish removal</button></form>"""
    site.pages["POST", "/finish"] = f"<main>{CONFIRM.success}</main>"
    inbox.receive(message())
    assert visit_mail.poll(row.profile_id) == 1
    assert execute(row) == "confirmed"
    assert [method for method, *_ in site.seen] == ["GET", "POST"]
    assert parse_qs(site.posts()[0][3]) == {name: [LISTING if name == "record" else "5555550101"]}
    assert not row.storage and not row.transient


@pytest.mark.parametrize(
    "wrong", ["listing", "destination", "extra", "stale", "redirect", "agreement"]
)
def test_form_drift_after_link_is_held(db, replay, inbox, wrong):
    site, approve, execute = replay
    row = pending(db, continuation("usphonebook"), approve)
    page = f"""<output>{LISTING}</output><form method=post action=/finish>
    <input name=phone><button>Finish removal</button></form>"""
    site.pages["/verify"] = {
        "listing": page.replace("river-fixture", "other"),
        "destination": page.replace("/finish", "/other"),
        "extra": page.replace("<button>", "<input name=address><button>"),
        "stale": page.replace("name=phone", "name=phone value=old"),
        "redirect": (302, "", ("Location", "/other")),
        "agreement": page + "<details>By submitting you agree to new terms.</details>",
    }[wrong]
    inbox.receive(message())
    assert visit_mail.poll(row.profile_id) == 1
    assert execute(row) == "uncertain"
    assert not site.posts() and len(site.seen) == 1
    with pytest.raises(HTTPException):
        visits.claim(db, (row.profile_id, row.site))


@pytest.mark.parametrize(
    "case",
    [
        "expiry",
        "uid_reset",
        "revision",
        "login",
        "account_team",
        "wrong_link",
        "verdict",
        "duplicate",
        "conflict",
        "late",
    ],
)
def test_mail_exceptions_never_open_a_link(db, replay, inbox, case):
    site, approve, _ = replay
    row = pending(db, recipe(), approve)
    pid = row.profile_id
    if case == "expiry":
        visits.save(row, visits.read(row) | dict(deadline=now()))
    elif case == "uid_reset":
        inbox.validity += 1
    elif case == "revision":
        box = db.get(autopilot.Mailbox, pid)
        config = autopilot.mailbox_settings(box)
        box.revision = "reconnected"
        box.encrypted = seal(config, f"mailbox:{pid}:{box.revision}")
    elif case in ("duplicate", "conflict"):
        inbox.receive(message())
    db.commit()
    if case == "conflict":
        assert visit_mail.poll(pid) == 1
        db.refresh(row)
        assert row.state == "queued"
        db.commit()
    inbox.receive(
        message(
            **{
                "login": dict(text="Sign in to your account"),
                "account_team": dict(sender="accounts@" + CONFIRM.sender),
                "wrong_link": dict(link=LINK.replace("/verify", "/signin")),
                "verdict": dict(verdict="fail"),
                "conflict": dict(link=LINK + "b"),
                "late": dict(sent=now() - 60),
            }.get(case, {})
        )
    )
    visit_mail.poll(pid)
    db.refresh(row)
    assert row.state == "mail_review"
    assert "link" not in visits.transient(row) and not row.storage
    assert not site.seen


def test_delayed_overlap_stays_ambiguous_after_old_deadline(db, replay, inbox, monkeypatch):
    _, approve, _ = replay
    old = pending(db, recipe(), approve)
    new = pending(db, continuation("usphonebook"), approve)
    at = now()
    visits.save(old, visits.read(old) | dict(deadline=at - 2))
    old.state = "mail_review"
    db.commit()
    inbox.receive(message(sent=at - 5))
    visit_mail.poll(new.profile_id)
    db.refresh(new)
    assert new.state == "mail_review" and not visits.transient(new).get("link")


@pytest.mark.parametrize(
    "change", ["revoke", "expired", "wrong_person", "changed_field", "lost_response", "second_get"]
)
def test_each_followup_effect_needs_current_authority(db, profile, adult, replay, inbox, change):
    _, approve, _ = replay
    rule = continuation("usphonebook")
    row = pending(db, rule, approve)
    key = (profile.id, rule.site)
    inbox.receive(message())
    assert visit_mail.poll(profile.id) == 1
    proof, cmd = visits.claim(db, key)
    assert cmd["confirming"]
    db.commit()
    visits.handle(db, key, proof, dict(op="step", index=0, url="about:blank"))
    navigation = dict(op="network", request=dict(url=LINK, method="GET", body="", headers={}))
    visits.handle(db, key, proof, navigation)
    db.commit()
    if change == "second_get":
        with pytest.raises(HTTPException):
            visits.handle(db, key, proof, navigation)
        return
    for index in (1, 2):
        visits.handle(db, key, proof, dict(op="step", index=index, url=LINK))
        db.commit()
    if change == "revoke":
        visits.stop(db, pid=profile.id)
    elif change == "expired":
        visits.save(row, visits.read(row) | dict(deadline=now()))
    elif change in ("changed_field", "wrong_person"):
        data = identity.identifiers(profile)
        for f in data:
            if f["kind"] == "profile_url" and change == "wrong_person":
                f["value"] = ORIGIN + "/person/other"
            if f["kind"] == "phone" and change == "changed_field":
                f["value"] = "5555550102"
        identity.save_profile(db, adult, profile, {"identifiers": data})
    db.commit()
    import base64

    write = dict(
        op="network",
        request=dict(
            url=ORIGIN + "/finish",
            method="POST",
            body=base64.b64encode(b"phone=5555550101").decode(),
            headers={"content-type": "application/x-www-form-urlencoded", "referer": LINK},
        ),
    )
    if change == "lost_response":
        visits.handle(db, key, proof, write)
        assert "referer" not in write["request"]["headers"]
        db.commit()
        row.until = 0
        visits.recover(db)
        assert row.state == "uncertain"
        with pytest.raises(HTTPException):
            visits.claim(db, key)
    with pytest.raises(HTTPException):
        visits.handle(db, key, proof, write)


@pytest.mark.parametrize(
    "bad",
    [
        "phone=5555550102",
        "phone=5555550101&address=unapproved",
        "phone=5555550101&phone=5555550101",
    ],
)
def test_duplicate_or_wrong_form_values_rejected(bad):
    import base64

    rule = continuation("usphonebook")
    form = rule.model_copy(update={"steps": rule.confirmation.steps()})
    d = dict(
        phase="confirm", opened=True, step=2, written=[], visits=1, values={"phone": "5555550101"}
    )
    with pytest.raises(HTTPException):
        visits.resource(
            form,
            d,
            dict(
                url=ORIGIN + "/finish",
                method="POST",
                headers={"content-type": "application/x-www-form-urlencoded"},
                body=base64.b64encode(bad.encode()).decode(),
            ),
        )
    assert not d["written"]


def test_wrong_profile_host_before_approval(db, profile, replay, adult):
    _, approve, _ = replay
    fields = identity.identifiers(profile)
    next(f for f in fields if f["kind"] == "profile_url")["value"] = (
        "https://other.test/person/river-fixture"
    )
    identity.save_profile(db, adult, profile, {"identifiers": fields})
    with pytest.raises(HTTPException):
        approve(recipe())


@pytest.mark.parametrize(
    "response",
    [
        (202, "<main>Thank you</main>"),
        (200, f"<main>{RECEIPT}</main><aside>Request rejected</aside>"),
        (302, "", ("Location", "/receipt")),
        (403, f"<main>{RECEIPT}</main>"),
    ],
)
def test_idcrawl_unproven_after_dispatch_stays_held(db, replay, response):
    site, approve, execute = replay
    row = approve(recipe())
    site.pages["/start"] = FIRST
    site.pages["POST", "/send"] = response
    site.pages["/receipt"] = f"<main>{RECEIPT}</main>"
    assert execute(row) == "uncertain" and len(site.posts()) == 1
    assert not row.storage and not row.transient
    with pytest.raises(HTTPException):
        visits.claim(db, (row.profile_id, row.site))


@pytest.mark.parametrize("page", ["", "Already used", "Verification failed"])
def test_scanned_or_blank_link_is_not_confirmation(db, inbox, replay, page):
    site, approve, execute = replay
    row = pending(db, recipe(), approve)
    site.pages["/verify"] = page
    inbox.receive(message())
    assert visit_mail.poll(row.profile_id) == 1
    assert execute(row) == "uncertain"
    assert not site.posts() and len(site.seen) == 1
    assert visit_mail.poll(row.profile_id) == 0


def test_queued_confirmation_cannot_cross_reconnect(db, inbox, replay):
    site, approve, _ = replay
    row = pending(db, recipe(), approve)
    inbox.receive(message())
    assert visit_mail.poll(row.profile_id) == 1
    db.refresh(row)
    assert row.state == "queued"
    db.get(autopilot.Mailbox, row.profile_id).validity += 1
    db.commit()
    with pytest.raises(HTTPException):
        visits.claim(db, (row.profile_id, row.site))
    assert not site.seen


def test_worker_prioritizes_expiring_mail_across_adults(monkeypatch):
    def due(pid, site, deadline=None):
        item = visits.WebVisit(profile_id=pid, site=site, until=1)
        visits.save(item, {"phase": "confirm" if deadline else "remove", "deadline": deadline})
        return item

    waiting = {("a", "same"): object()}
    items = [
        due("a", "extra"),
        due("a", "another"),
        due("b", "same"),
        due("a", "soon", 6),
        due("c", "last", 10),
        due("c", "first", 4),
    ]
    assert visit_worker.ready(items, waiting) == [("c", "first"), ("b", "same"), ("a", "soon")]
    assert len(visit_worker.ready([due("a", str(i)) for i in range(8)], waiting)) == 2
    assert visit_worker.ready([], {}) == []
