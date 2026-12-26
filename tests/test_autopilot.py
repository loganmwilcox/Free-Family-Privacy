import json
import socket
import ssl
from email import message_from_bytes, policy

import pytest
from fastapi import HTTPException
from sqlalchemy import select

from app import autopilot, courier, identity, mail, routes
from app import db as database
from app import operations as ops
from app.autopilot import Grant, Mailbox, Outreach
from app.config import settings
from app.db import now
from app.models import Task
from app.operations import DAY
from tests.mailserver import MailServer, certificate

SENDER = "adult@mail.test"


@pytest.fixture()
def house(db, adult, profile, monkeypatch):
    """A household profile (not the demo) with a full set of fictional details."""
    monkeypatch.setattr(settings, "demo", False)
    monkeypatch.setattr(settings, "email", True)
    from app.crypto import seal

    system = db.get(ops.Installation, 1)
    system.sentinel = seal({"demo": False}, "installation")
    profile.synthetic = False
    db.commit()
    identity.save_profile(
        db,
        adult,
        profile,
        {
            "name": "Avery Bennett",
            "identifiers": [
                {"kind": "first_name", "value": "Avery"},
                {"kind": "last_name", "value": "Bennett"},
                {"kind": "email", "value": "old@example.test"},
                {"kind": "city", "value": "Testville"},
                {"kind": "state", "value": "TN"},
                {"kind": "birth_date", "value": "1985-02-03"},
                {"kind": "phone", "value": "615-555-0100"},
            ],
        },
    )
    adult.totp = None
    db.commit()
    return profile


def connect(db, pid, status="ok"):
    from app.crypto import seal

    row = Mailbox(profile_id=pid, revision="r1", status=status, cursor=0, retry_at=0)
    row.encrypted = seal(
        {
            "address": SENDER,
            "password": "app-password",
            "imap": "imap.mail.test",
            "smtp": "smtp.mail.test",
            "port": 465,
        },
        f"mailbox:{pid}:r1",
    )
    db.add(row)
    db.commit()


def body(profile, kinds=("first_name", "last_name", "city", "state"), **extra):
    ids = [f["id"] for f in identity.identifiers(profile) if f["kind"] in kinds]
    return {"profile_id": profile.id, "fields": ids, "groups": ["filed"], **extra}


def approve(db, adult, profile, **extra):
    plan = autopilot.Plan(**body(profile, **extra))
    token = autopilot.preview(plan, adult, db)["token"]
    autopilot.enable(autopilot.Approve(**plan.model_dump(), token=token), adult, db)
    db.commit()


@pytest.fixture()
def running(db, adult, house):
    connect(db, house.id)
    approve(db, adult, house)
    return house


@pytest.fixture()
def server(tmp_path, monkeypatch):
    cert = certificate(tmp_path / "mail.pem")
    server = MailServer(cert)
    dial = socket.create_connection
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda host, port, *a, **k: [(socket.AF_INET, 1, 6, "", ("127.0.0.1", port))],
    )
    monkeypatch.setattr(
        socket,
        "create_connection",
        lambda address, timeout=None, **k: dial(
            ("127.0.0.1", server.ports[address[1]]), timeout=timeout
        ),
    )
    monkeypatch.setattr(mail, "_public_address", lambda value: True)
    trust = ssl.create_default_context
    monkeypatch.setattr(ssl, "create_default_context", lambda: trust(cafile=str(cert)))
    yield server
    server.close()


def requests(db, **filters):
    db.expire_all()
    return list(db.scalars(select(Outreach).filter_by(**filters).order_by(Outreach.due_at)))


def ready(db, pid):
    """Skip the random spacing between messages."""
    db.get(Grant, pid, populate_existing=True).next_send_at = 0
    db.commit()


def reply(row, text, sender="privacy@broker.example.com", subject=None, extra=""):
    subject = subject or "Re: " + autopilot.subject_line(row.id)
    return (
        f"From: {sender}\nTo: {SENDER}\nSubject: {subject}\n{extra}"
        f"MIME-Version: 1.0\nContent-Type: text/plain; charset=utf-8\n\n{text}\n"
    ).encode()


# --- Consent ------------------------------------------------------------------


def test_nothing_is_sent_without_an_exact_approval(db, adult, house):
    sent = []
    assert not courier.send_one(house.id, transport=lambda *a: sent.append(a))
    connect(db, house.id)
    assert not courier.send_one(house.id, transport=lambda *a: sent.append(a))
    plan = autopilot.Approve(**body(house), token="0" * 64)
    with pytest.raises(HTTPException) as error:
        autopilot.enable(plan, adult, db)
    assert error.value.status_code == 409
    assert not sent and not requests(db)


def test_preview_shows_only_chosen_details(db, adult, house):
    connect(db, house.id)
    result = autopilot.preview(autopilot.Plan(**body(house)), adult, db)
    assert result["recipients"] == 493
    assert "Name: Avery Bennett" in result["letter"] and "City: Testville" in result["letter"]
    for private in ("615-555", "old@example.test", "1985"):
        assert private not in result["letter"]


def test_sensitive_kinds_and_partial_names_are_refused(db, adult, house):
    connect(db, house.id)
    for kinds in (("first_name", "last_name", "birth_date"), ("first_name",)):
        with pytest.raises(HTTPException):
            autopilot.preview(autopilot.Plan(**body(house, kinds=kinds)), adult, db)


@pytest.mark.parametrize("change", ["identity", "pause", "stop", "consent", "switch", "letter"])
def test_every_stop_prevents_the_next_send(db, adult, running, monkeypatch, change):
    if change == "identity":
        fields = identity.identifiers(running)
        next(f for f in fields if f["kind"] == "city")["value"] = "Elsewhere"
        identity.save_profile(db, adult, running, {"identifiers": fields})
    elif change == "pause":
        identity.save_profile(db, adult, running, {"suspended": True})
    elif change == "consent":
        identity.save_profile(db, adult, running, {"authorized": False})
    elif change == "stop":
        ops.installation(db, lock=True).stopped = True
    elif change == "switch":
        body = autopilot.Switch(profile_id=running.id, enabled=False)
        autopilot.switch(body, adult, db)
    else:
        monkeypatch.setattr(autopilot, "LETTER_VERSION", "changed")
    db.commit()
    sent = []
    assert not courier.send_one(running.id, transport=lambda *a: sent.append(a))
    assert not sent
    if change in ("identity", "letter"):
        assert "Review" in autopilot.overview(db, running)["review"]


def test_unrelated_identity_edit_does_not_interrupt(db, adult, running):
    fields = identity.identifiers(running)
    next(f for f in fields if f["kind"] == "phone")["value"] = "615-555-0199"
    identity.save_profile(db, adult, running, {"identifiers": fields})
    db.commit()
    assert courier.send_one(running.id, transport=lambda *a: None)


def test_paused_broker_is_passed_over(db, running):
    first = requests(db)[0]
    route = routes.book()[first.route_id]
    ops.installation(db, lock=True).paused = json.dumps([route.brokers[0]])
    db.commit()
    seen = []
    courier.send_one(running.id, transport=lambda _, m: seen.append(m["To"]))
    assert seen and seen[0] != route.mailbox


def test_new_routes_wait_unless_opted_in(db, adult, house):
    connect(db, house.id)
    approve(db, adult, house, include_new=False)
    grant = db.get(Grant, house.id)
    plan = autopilot.terms(grant)
    dropped = plan["routes"].pop()
    assert dropped not in autopilot.allowed_routes(plan)
    assert dropped in autopilot.allowed_routes(plan | {"include_new": True})


# --- Delivery -----------------------------------------------------------------


def test_delivers_over_tls_with_the_approved_content(db, running, server):
    assert courier.send_one(running.id)
    row = requests(db, state="sent")[0]
    message = message_from_bytes(server.sent[0], policy=policy.default)
    assert message["To"] == routes.book()[row.route_id].mailbox
    assert row.id in message["Subject"] and message["Message-ID"] == f"<fp.{row.id}@mail.test>"
    assert "Bcc" not in message and "Cc" not in message
    text = message.get_content()
    assert "Avery Bennett" in text and "Delete the personal information" in text
    assert "615-555" not in text and "1985" not in text


def test_starttls_delivery(db, running, server):
    box = {
        "address": SENDER,
        "password": "app-password",
        "smtp": "smtp.mail.test",
        "imap": "imap.mail.test",
        "port": 587,
    }
    courier.deliver(box, courier.compose("a@b.test", SENDER, "Avery", "Hi", "Text"))
    assert len(server.sent) == 1


def test_lost_connection_after_data_is_never_resent(db, running, server):
    server.drop_after_data = True
    courier.send_one(running.id)
    row = requests(db, state="uncertain")[0]
    server.drop_after_data = False
    for _ in range(3):
        ready(db, running.id)
        courier.send_one(running.id)
    recipient = routes.book()[row.route_id].mailbox
    assert sum(f"To: {recipient}".encode() in m for m in server.sent) == 1


def test_refused_address_ends_but_quota_does_not(db, running, server):
    server.rcpt = "550 5.1.1 no such user"
    courier.send_one(running.id)
    assert len(requests(db, state="bounced")) == 1
    ready(db, running.id)
    server.rcpt = "550 5.4.5 Daily user sending limit exceeded"
    courier.send_one(running.id)
    assert len(requests(db, state="bounced")) == 1
    box = db.get(Mailbox, running.id, populate_existing=True)
    assert box.error == "limited" and box.retry_at > now() + DAY - 60
    assert not server.sent


def test_bad_password_stops_and_tells_the_adult(db, running, server):
    server.password = "rotated"
    courier.send_one(running.id)
    box = db.get(Mailbox, running.id, populate_existing=True)
    assert (box.status, box.error) == ("failed", "sign_in")
    assert db.scalar(select(Task.kind)) == "mailbox"
    assert not requests(db, state="sent") and len(requests(db, state="queued")) == 493
    ready(db, running.id)
    assert not courier.send_one(running.id)


def test_crash_between_intent_and_result_is_uncertain(db, running):
    job = courier.claim(running.id, now())
    assert job
    courier.recover(now())
    assert requests(db, state="sending")
    courier.recover(now() + courier.STUCK_AFTER + 60)
    assert requests(db, state="uncertain")[0].id == job["id"]
    courier.settle(running.id, job, "accepted", now())
    assert requests(db, id=job["id"])[0].state == "uncertain"


def test_daily_limit_and_spacing(db, adult, house):
    connect(db, house.id)
    approve(db, adult, house, daily=5)
    sent = []
    assert courier.send_one(house.id, transport=lambda *a: sent.append(a))
    assert not courier.send_one(house.id, transport=lambda *a: sent.append(a))
    for _ in range(8):
        ready(db, house.id)
        courier.send_one(house.id, transport=lambda *a: sent.append(a))
    assert len(sent) == 5


def test_private_mail_hosts_are_refused(monkeypatch):
    monkeypatch.setattr(
        socket, "getaddrinfo", lambda *a, **k: [(socket.AF_INET, 1, 6, "", ("10.0.0.5", 465))]
    )
    with pytest.raises(courier.NotSent):
        courier._dial("smtp.gmail.com", 465, 1)
    with pytest.raises(courier.NotSent):
        courier._dial("smtp.gmail.com", 25, 1)


# --- Repeating ----------------------------------------------------------------


def test_one_reminder_then_a_new_cycle(db, running):
    out = []

    def send(_, message):
        out.append(message)

    start = now()
    courier.send_one(running.id, transport=send, at=start)
    row = requests(db, state="sent")[0]
    for other in requests(db, state="queued"):
        other.state = "skipped"
    db.commit()
    assert not courier.send_one(running.id, transport=send, at=start + 44 * DAY)
    assert courier.send_one(running.id, transport=send, at=start + 46 * DAY)
    assert not courier.send_one(running.id, transport=send, at=start + 60 * DAY)
    assert out[1]["Subject"].startswith("Reminder:") and row.id in out[1]["In-Reply-To"]
    assert "have not received an outcome" in out[1].get_content()

    plan, _, _ = autopilot.standing(db, running)
    assert autopilot.enqueue(db, running, plan, start + 170 * DAY) == 0
    assert autopilot.enqueue(db, running, plan, start + 181 * DAY) == 1
    assert requests(db, cycle=2)[0].route_id == row.route_id


def test_moved_contact_does_not_repeat_a_current_request(db, running, monkeypatch):
    courier.send_one(running.id, transport=lambda *a: None)
    row = requests(db, state="sent")[0]
    old = routes.book()[row.route_id]
    changed = dict(routes.book())
    del changed[old.id]
    changed["m-new"] = routes.Route(
        "m-new", "new@broker.example.com", "filed", old.brokers, old.names, 0
    )
    monkeypatch.setattr(routes, "book", lambda: changed)
    plan, _, _ = autopilot.standing(db, running)
    assert autopilot.enqueue(db, running, plan, now()) == 0


# --- Replies ------------------------------------------------------------------


@pytest.mark.parametrize(
    "text,expected",
    [
        ("We have received your request and will respond within 45 days.", "acknowledged"),
        ("Your personal information has been deleted from our systems.", "done"),
        ("We have removed your data. For more information, visit our privacy page.", "done"),
        ("Your opt-out request has been processed.", "done"),
        ("We will notify you once your data has been deleted.", "acknowledged"),
        ("Your data has not been deleted.", "acknowledged"),
        ("We will delete any personal data associated with you.", "acknowledged"),
        ("We were unable to locate any records matching your details.", "no_record"),
        ("We do not have any personal information about you.", "no_record"),
        ("If we cannot locate your record we will let you know.", "acknowledged"),
        ("Please verify your identity by replying with your ZIP code.", "needs_you"),
        ("Click here to confirm your request.", "needs_you"),
        ("Please complete the form on our website.", "needs_you"),
        ("We need additional information to process this.", "needs_you"),
        ("We cannot process your request until you verify your identity.", "denied"),
        ("Your request has been denied.", "denied"),
        ("You are not required to create an account. We received your request.", "acknowledged"),
    ],
)
def test_triage(text, expected):
    assert courier.triage(courier.visible(text)) == expected


def test_quoted_letter_and_markup_do_not_influence_triage():
    quoted = "Thanks, we got it.\n\nOn Mon, Dec 21, 2026 Avery wrote:\n> has been deleted"
    assert courier.triage(courier.visible(quoted)) == "acknowledged"
    raw = (
        b"From: a@b.example.com\nSubject: x\nContent-Type: text/html\n\n"
        b"<style>has been deleted</style><p>We got it.</p><script>denied</script>"
        b"<blockquote>your data has been deleted</blockquote>"
    )
    assert courier.read_reply(raw)[1] == "acknowledged"


def test_replies_update_the_right_request(db, running, server, monkeypatch):
    monkeypatch.setitem(courier.VERDICTS, "imap.mail.test", "mail.test")
    monkeypatch.setattr(
        courier,
        "DELIVERY_SERVICES",
        {("mail.test", "mailer-daemon@mail.test", "dns; mx.mail.test")},
    )
    for _ in range(4):
        ready(db, running.id)
        courier.send_one(running.id)
    # The unqualified completion below can describe only a single product.
    done, asks, dead, quiet = sorted(
        requests(db, state="sent"), key=lambda r: len(routes.book()[r.route_id].brokers)
    )
    assert len(routes.book()[done.route_id].brokers) == 1
    server.receive(b"From: friend@example.com\nSubject: Dinner?\n\nPrivate note\n")
    server.receive(reply(done, "Your information has been deleted."))
    server.receive(
        reply(
            asks,
            "Please verify your identity.",
            subject="Ticket 991",
            extra=f"In-Reply-To: <fp.{asks.id}@mail.test>\n",
        )
    )
    server.receive(
        (
            f"From: Mail Delivery <mailer-daemon@mail.test>\nTo: {SENDER}\nSubject: Delivery failed\n"
            "Authentication-Results: mx.mail.test; dkim=pass header.d=mail.test\n"
            'MIME-Version: 1.0\nContent-Type: multipart/report; report-type=delivery-status; boundary="b"\n\n--b\n'
            "Content-Type: text/plain\n\nAddress not found\n--b\nContent-Type: message/delivery-status\n\n"
            "Reporting-MTA: dns; mx.mail.test\n\n"
            f"Final-Recipient: rfc822; {routes.book()[dead.route_id].mailbox}\n"
            "Action: failed\nStatus: 5.1.1\n\n--b\nContent-Type: message/rfc822\n\n"
            f"Subject: {autopilot.subject_line(dead.id)}\n\nHello\n--b--\n"
        ).encode()
    )
    forged = reply(quiet, "Deleted", subject="Re: [FP-00000000-0000-4000-8000-000000000000]")
    server.receive(forged)
    db.get(Mailbox, running.id).checked_at = 0
    db.commit()
    assert courier.poll(running.id) == 3
    states = {r.id: r.state for r in requests(db)}
    assert [states[r.id] for r in (done, asks, dead, quiet)] == [
        "done",
        "needs_you",
        "bounced",
        "sent",
    ]
    # The unrelated and forged messages were never opened.
    assert server.fetched == [2, 3, 4]
    assert [t.kind for t in db.scalars(select(Task))] == ["autopilot_reply"]
    box = db.get(Mailbox, running.id, populate_existing=True)
    assert box.cursor == 5
    counts = autopilot.counts(db, running.id)
    assert (counts["settled"], counts["attention"], counts["undelivered"]) == (1, 1, 1)


def test_later_receipt_cannot_undo_an_outcome_and_handling_closes_the_task(db, adult, running):
    courier.send_one(running.id, transport=lambda *a: None)
    row = requests(db, state="sent")[0]
    autopilot.note_reply(db, row, "needs_you", "broker.example.com", now())
    autopilot.note_reply(db, row, "acknowledged", "broker.example.com", now())
    assert row.state == "needs_you"
    body = autopilot.Settle(profile_id=running.id, action="resolve")
    autopilot.settle(row.id, body, adult, db)
    db.commit()
    assert row.state == "resolved"
    assert db.scalar(select(Task.completed_at))


def test_stop_during_a_poll_discards_the_result(db, running, server):
    courier.send_one(running.id)
    row = requests(db, state="sent")[0]
    server.receive(reply(row, "Your information has been deleted."))
    db.get(Mailbox, running.id).checked_at = 0
    db.commit()

    def stopping(*args):
        result = courier.fetch(*args)
        with database.Sessions.begin() as other:
            ops.installation(other, lock=True).stopped = True
        return result

    assert courier.poll(running.id, reader=stopping) == 0
    assert requests(db, id=row.id)[0].state == "sent"


def test_renumbered_mailbox_looks_back_once(db, running, server):
    courier.send_one(running.id)
    row = requests(db, state="sent")[0]
    server.receive(reply(row, "Your information has been deleted."))
    box = db.get(Mailbox, running.id)
    box.validity, box.cursor, box.checked_at = 1, 900, 0
    db.commit()
    assert courier.poll(running.id) == 1


# --- Mailbox and API ----------------------------------------------------------


def test_mailbox_check_and_reconnect(db, house, server):
    connect(db, house.id, status="pending")
    server.receive(b"From: friend@example.com\nSubject: Old\n\nOld mail\n")
    assert courier.check_mailbox(house.id)
    box = db.get(Mailbox, house.id, populate_existing=True)
    assert (box.status, box.cursor) == ("ok", 1)
    server.password = "changed"
    box.status = "pending"
    db.commit()
    courier.check_mailbox(house.id)
    assert db.get(Mailbox, house.id, populate_existing=True).error == "sign_in"


def test_password_is_sealed_and_never_returned(db, adult, house):
    body = autopilot.Connect(
        profile_id=house.id, address="synthetic@gmail.com", password="abcd efgh ijkl mnop"
    )
    autopilot.connect(body, adult, db)
    row = db.get(Mailbox, house.id)
    # Every group but "abcd", which is also valid hex and can start a random record ID.
    secret = ("abcdefghijklmnop", "abcd efgh", "efgh", "ijkl", "mnop")
    assert not any(part in row.encrypted for part in secret)
    assert autopilot.mailbox_settings(row)["password"] == "abcdefghijklmnop"
    returned = json.dumps(autopilot.state(house.id, adult, db))
    assert not any(part in returned for part in secret)


@pytest.mark.parametrize("address", ["a@outlook.com", "a@unknown.example.com"])
def test_unsupported_providers_explain_themselves(db, adult, house, address):
    body = autopilot.Connect(profile_id=house.id, address=address, password="x")
    with pytest.raises(HTTPException) as error:
        autopilot.connect(body, adult, db)
    assert error.value.status_code == 422


def test_other_adults_cannot_read_or_change_autopilot(db, running):
    from app.auth import create_user

    other = create_user(db, "someone", "a long synthetic passphrase")
    db.commit()
    subject = {"profile_id": running.id}
    row = requests(db)[0]
    for call in (
        lambda: autopilot.state(running.id, other, db),
        lambda: autopilot.disconnect(autopilot.Subject(**subject), other, db),
        lambda: autopilot.switch(autopilot.Switch(**subject, enabled=False), other, db),
        lambda: autopilot.settle(row.id, autopilot.Settle(**subject, action="skip"), other, db),
        lambda: autopilot.guided(
            autopilot.Done(**subject, broker_id="intelius", done=True), other, db
        ),
    ):
        with pytest.raises(HTTPException) as error:
            call()
        assert error.value.status_code == 404


def test_guided_check_returns_after_six_months(db, adult, house):
    body = {"profile_id": house.id, "broker_id": "intelius"}
    autopilot.guided(autopilot.Done(**body, done=True), adult, db)
    assert autopilot.overview(db, house)["guided_done"] == 1
    check = db.get(autopilot.GuidedCheck, (house.id, "intelius"))
    assert check.due_at - check.done_at == 180 * DAY
    check.due_at = now() - 1
    db.flush()
    assert autopilot.overview(db, house)["guided_done"] == 0


def test_monthly_summary_goes_only_to_the_adult(db, running):
    out = []

    def send(_, message):
        out.append(message)

    assert not courier.summarize(running.id, transport=send)
    db.get(Grant, running.id).summary_at = now() - 31 * DAY
    db.commit()
    assert courier.summarize(running.id, transport=send)
    assert not courier.summarize(running.id, transport=send)
    assert len(out) == 1 and SENDER in out[0]["To"]
    assert not any(r.names[0] in out[0].get_content() for r in list(routes.book().values())[:50])


def test_restore_disables_sending(db, running):
    courier.claim(running.id, now())
    db.expire_all()
    autopilot.after_restore(db)
    db.commit()
    assert not db.get(Grant, running.id, populate_existing=True).enabled
    assert requests(db, state="uncertain")
    assert not courier.send_one(running.id, transport=lambda *a: None)


def test_demo_cannot_send(monkeypatch):
    monkeypatch.setattr(settings, "email", True)
    with pytest.raises(RuntimeError):
        settings.validate()


def test_loopback_http_is_allowed_for_a_household(monkeypatch):
    monkeypatch.setattr(settings, "demo", False)
    monkeypatch.setattr(settings, "recurring", False)
    monkeypatch.setattr(settings, "secure_cookie", False)
    for origin, good in (
        ("http://127.0.0.1:3101", True),
        ("http://localhost:3101", True),
        ("http://192.168.1.4:3101", False),
        ("http://testserver", False),
    ):
        monkeypatch.setattr(settings, "origin", origin)
        if good:
            settings.validate()
        else:
            with pytest.raises(RuntimeError):
                settings.validate()


def test_one_refused_broker_cannot_stall_the_queue(db, running, server):
    server.rcpt = "550 5.7.1 message blocked"
    courier.send_one(running.id)
    refused = db.scalar(select(Outreach.id).where(Outreach.attempts == 1))
    server.rcpt = "250 ok"
    ready(db, running.id)
    assert not courier.send_one(running.id, at=now() + 60)
    assert courier.send_one(running.id, at=now() + DAY + 60)
    assert refused and requests(db, id=refused)[0].state == "queued"
    assert requests(db, state="sent")[0].id != refused


def test_outage_never_counts_against_a_broker(db, running, monkeypatch):
    def down(*args, **kwargs):
        raise OSError("no network")

    monkeypatch.setattr(socket, "getaddrinfo", down)
    for hour in range(1, 9):
        ready(db, running.id)
        assert courier.send_one(running.id, at=now() + hour * 3600)
    assert len(requests(db, state="queued")) == 493
    assert not any(r.attempts for r in requests(db))
    assert db.get(Mailbox, running.id, populate_existing=True).status == "ok"


def test_temporary_sign_in_failure_is_not_a_wrong_password(db, running, server):
    server.refusal = b"454 4.7.0 Temporary authentication failure\r\n"
    server.password = "anything"
    courier.send_one(running.id)
    box = db.get(Mailbox, running.id, populate_existing=True)
    assert (box.status, box.error) == ("ok", "unavailable")
    assert len(requests(db, state="queued")) == 493


def test_default_groups_reach_everything_but_europe(db, adult, house):
    connect(db, house.id)
    chosen = [g["id"] for g in autopilot.state(house.id, adult, db)["groups"] if g["default"]]
    assert chosen == ["filed", "corroborated", "listed"]
    plan = autopilot.Plan(**{**body(house), "groups": chosen})
    assert autopilot.preview(plan, adult, db)["recipients"] == 896


@pytest.mark.parametrize("change", ["global", "profile", "route", "grant", "mailbox"])
def test_final_check_after_durable_intent(db, running, monkeypatch, change):
    original = courier.claim

    def claim(pid, at):
        job = original(pid, at)
        if change == "global":
            ops.installation(db).stopped = True
        elif change == "profile":
            running.authorized = False
        elif change == "grant":
            db.get(Grant, pid).enabled = False
        elif change == "route":
            ops.installation(db).paused = json.dumps([job["route"].brokers[0]])
        else:
            db.get(Mailbox, pid).status = "failed"
        db.commit()
        return job

    monkeypatch.setattr(courier, "claim", claim)
    sent = []
    assert not courier.send_one(running.id, transport=lambda *args: sent.append(True))
    assert not sent
    db.expire_all()
    assert not requests(db, state="sending") and not requests(db, state="sent")


def test_uncertain_is_not_repeated_next_cycle(db, running):
    def lost(*args):
        raise OSError

    start = now()
    courier.send_one(running.id, transport=lost, at=start)
    plan, _, _ = autopilot.standing(db, running)
    assert requests(db, state="uncertain")
    assert autopilot.enqueue(db, running, plan, start + 366 * DAY) == 0


def test_uncertain_reminder_and_late_reply_are_held(db, running):
    at = now()
    assert courier.send_one(running.id, at=at, transport=lambda *args: None)
    for row in requests(db, state="queued"):
        row.state = "skipped"
    db.commit()

    def lost(*args):
        raise OSError

    assert courier.send_one(running.id, at=at + 50 * DAY, transport=lost)
    row = requests(db, state="uncertain")[0]
    for reply_type in ("acknowledged", "done", "bounced"):
        autopilot.note_reply(db, row, reply_type, "office@example.test", at + 51 * DAY)
        assert row.state == "uncertain"
    plan, _, _ = autopilot.standing(db, running)
    assert not autopilot.enqueue(db, running, plan, at + 366 * DAY)


@pytest.mark.parametrize("summary", [False, True])
def test_revoke_during_smtp_session_prevents_data(db, running, monkeypatch, summary):
    class Session:
        def mail(self, *args):
            return 250, b"OK"

        def rcpt(self, *args):
            db.get(Grant, running.id).enabled = False
            db.commit()
            return 250, b"OK"

        def data(self, *args):
            pytest.fail("SMTP data after revocation")

        def quit(self):
            pass

    monkeypatch.setattr(courier, "_session", lambda _: Session())
    db.get(Grant, running.id).summary_at = now() - 31 * DAY
    db.commit()
    assert not (courier.summarize if summary else courier.send_one)(running.id)
    db.expire_all()
    assert not db.get(Grant, running.id).enabled


def test_no_overdue_reminder_after_new_cycle(db, running):
    at = now()
    assert courier.send_one(running.id, at=at, transport=lambda *_: None)
    for row in requests(db, state="queued"):
        row.state = "skipped"
    db.commit()
    plan, _, _ = autopilot.standing(db, running)
    assert autopilot.enqueue(db, running, plan, at + 190 * DAY) == 1
    db.commit()
    intent = courier.claim(running.id, at + 191 * DAY)
    assert intent and not intent["reminder"]
    assert intent["id"] == requests(db, cycle=2)[0].id


def test_moved_automatic_destination_needs_new_approval(db, adult, house, monkeypatch):
    from dataclasses import replace

    original = routes.Route("m-new", "role@new.test", "filed", ("new",), ("New",), 0)
    book = {}
    monkeypatch.setattr(routes, "book", lambda: book)
    connect(db, house.id)
    book["m-first"] = replace(original, id="m-first", brokers=("first",))
    approve(db, adult, house, include_new=True)
    plan, _, _ = autopilot.standing(db, house)
    book.clear()
    book[original.id] = original
    assert autopilot.enqueue(db, house, plan, now()) == 1
    db.commit()
    for key in ("m-new", "m-moved"):
        book.clear()
        book[key] = replace(original, id=key, mailbox="different@new.test")
        assert not autopilot.enqueue(db, house, plan, now() + 366 * DAY)
        assert not courier.claim(house.id, now() + 366 * DAY)
    approve(db, adult, house, include_new=True)
    assert courier.claim(house.id, now())["route"].mailbox == "different@new.test"


def test_unexpected_smtp_ack_is_uncertain(db, running, monkeypatch):
    class Session:
        def mail(self, *_):
            return 250, b"OK"

        rcpt = mail

        def data(self, *_):
            return 354, b"Unexpected"

        def quit(self):
            pass

    monkeypatch.setattr(courier, "_session", lambda _: Session())
    assert courier.send_one(running.id)
    assert len(requests(db, state="uncertain")) == 1


def test_cross_destination_hold_checked_at_claim_and_final_admission(db, house, adult, monkeypatch):
    book = {
        key: routes.Route(key, f"{key}@shared.test", "filed", ("shared",), ("Shared",), 0)
        for key in ("one", "two")
    }
    monkeypatch.setattr(routes, "book", lambda: book)
    connect(db, house.id)
    approve(db, adult, house)
    assert not autopilot.terms(db.get(Grant, house.id))["include_new"]
    at = now()
    first = courier.claim(house.id, at)
    assert first
    assert not courier.claim(house.id, at + 300)
    courier.settle(house.id, first, "uncertain", at)
    assert not courier.claim(house.id, at + 300)
    assert autopilot.counts(db, house.id)["review"] == 1
    row = db.get(Outreach, first["id"], populate_existing=True)
    row.state = "resolved"
    db.commit()
    second = courier.claim(house.id, at + 300)
    assert second and second["id"] != first["id"]
    row.state = "needs_you"
    db.commit()
    with pytest.raises(courier.Withdrawn):
        courier._authorize_delivery(house.id, second)


def test_prior_cycle_question_is_visible_and_fences_pending_repeat(db, running, adult):
    at = now()
    assert courier.send_one(running.id, transport=lambda *_: None, at=at)
    for row in requests(db, state="queued"):
        row.state = "skipped"
    plan, _, _ = autopilot.standing(db, running)
    assert autopilot.enqueue(db, running, plan, at + 190 * DAY) == 1
    db.commit()
    earlier = requests(db, state="sent")[0]
    earlier.state = "needs_you"
    db.commit()
    assert not courier.claim(running.id, at + 191 * DAY)
    state = autopilot.state(running.id, adult, db)
    assert state["counts"]["review"] == 1
    assert any(r["id"] == earlier.id for r in state["requests"])


@pytest.mark.parametrize("state", ["bounced", "skipped"])
def test_legacy_retry_requires_explicit_approval_and_current_route(db, running, adult, state):
    from app.crypto import seal, unseal

    row = requests(db)[0]
    row.state = state
    details = unseal(row.encrypted, row.context)
    del details["scope"]
    row.encrypted = seal(details, row.context)
    grant = db.get(Grant, running.id)
    old = autopilot.terms(grant)
    del old["scope"]
    grant.encrypted = seal(old, f"grant:{running.id}")
    db.commit()
    retry = autopilot.Settle(profile_id=running.id, action="retry")
    with pytest.raises(HTTPException):
        autopilot.settle(row.id, retry, adult, db)
    approve(db, adult, running)
    assert row.state == state
    assert autopilot.settle(row.id, retry, adult, db)["state"] == "queued"
    assert autopilot.matches_scope(row, routes.book()[row.route_id])
    row.due_at = 1
    db.commit()
    assert courier.claim(running.id, now())["id"] == row.id


@pytest.mark.parametrize(
    "answer,state,error",
    [
        ("550 5.4.5 Daily user sending limit exceeded", "queued", "limited"),
        ("451 4.3.0 try later", "queued", "unavailable"),
        ("554 5.6.0 message refused", "bounced", None),
    ],
)
def test_refusal_before_message_data_is_not_an_uncertain_send(
    db, running, server, answer, state, error
):
    server.data = answer
    courier.send_one(running.id)
    assert not server.sent and not requests(db, state="uncertain")
    touched = [r for r in requests(db, state=state) if r.attempts or state == "bounced"]
    assert len(touched) == 1
    assert db.get(Mailbox, running.id, populate_existing=True).error == error


@pytest.mark.parametrize("fail_on", [1, 2, 3])
def test_failed_permission_check_is_not_an_uncertain_send(
    db, running, server, monkeypatch, fail_on
):
    """Losing the database before message data means nothing was disclosed."""
    checks = []
    real = courier._authorize_delivery

    def flaky(*args):
        checks.append(1)
        if len(checks) == fail_on:
            raise RuntimeError("database unavailable")
        return real(*args)

    monkeypatch.setattr(courier, "_authorize_delivery", flaky)
    courier.send_one(running.id)
    assert not server.sent
    assert not requests(db, state="uncertain") and len(requests(db, state="queued")) == 493


def test_delivery_reports_never_release_wrong_or_ambiguous_hold(db, running, monkeypatch):
    monkeypatch.setitem(courier.VERDICTS, "imap.mail.test", "mail.test")
    pid = running.id
    courier.send_one(pid, transport=lambda *_: None)
    row = requests(db, state="sent")[0]
    route = routes.book()[row.route_id]

    def notice(
        recipient=route.mailbox,
        action="failed",
        status="5.1.1",
        second="",
        kind="delivery-status",
        auth="pass",
    ):
        return (
            f"From: postmaster@mail.test\nTo: {SENDER}\nSubject: {autopilot.subject_line(row.id)}\n"
            f"Authentication-Results: mx.mail.test; dkim={auth} header.d=mail.test\n"
            f'Content-Type: multipart/report; report-type={kind}; boundary="b"\n\n--b\n'
            "Content-Type: text/plain\n\nStatus\n--b\nContent-Type: message/delivery-status\n\n"
            "Reporting-MTA: dns; mx.mail.test\n\n"
            f"Final-Recipient: rfc822; {recipient}\nAction: {action}\nStatus: {status}\n{second}\n--b--\n"
        ).encode()

    batch = [
        notice("other@else.test"),
        notice(kind="disposition-notification"),
        notice(auth="fail"),
        notice(action="delivered", status="2.0.0"),
        notice(action="delayed", status="4.0.1"),
        notice(second="\nFinal-Recipient: rfc822; next@else.test\nAction: failed\nStatus: 5.1.1\n"),
    ]
    assert courier.poll(pid, reader=lambda *_: (1, 6, batch)) == 0
    db.refresh(row)
    assert row.state == "sent" and set(route.brokers) <= ops.delivery_holds(
        db, pid, for_browser=True
    )
    # Trusted failure after either a reminder or a retry cannot identify the failed send.
    monkeypatch.setattr(
        courier, "DELIVERY_SERVICES", {("mail.test", "postmaster@mail.test", "dns; mx.mail.test")}
    )
    from app.crypto import seal, unseal

    for reminder in (True, False):
        row.reminded_at = now() if reminder else None
        row.encrypted = seal(
            unseal(row.encrypted, row.context) | {"reference_reused": not reminder}, row.context
        )
        db.get(Mailbox, pid).checked_at = 0
        db.commit()
        assert courier.poll(pid, reader=lambda *_: (1, 7, [notice()])) == 0
        db.refresh(row)
        assert row.state == "sent"
    row.encrypted = seal(
        unseal(row.encrypted, row.context) | {"reference_reused": False}, row.context
    )
    db.get(Mailbox, pid).checked_at = 0
    db.commit()
    forged = notice().replace(b"postmaster@mail.test", b"customer@mail.test")
    assert courier.poll(pid, reader=lambda *_: (1, 8, [forged])) == 1
    db.refresh(row)
    assert row.state == "needs_you" and set(route.brokers) <= ops.delivery_holds(
        db, pid, for_browser=True
    )


def test_reminder_rejection_keeps_original_delivery_hold(db, running):
    at = now()
    pid = running.id
    assert courier.send_one(pid, at=at, transport=lambda *_: None)
    row = requests(db, state="sent")[0]
    route = routes.book()[row.route_id]
    for other in requests(db, state="queued"):
        other.state = "skipped"
    db.commit()

    def reject(*_):
        raise courier.Rejected

    assert courier.send_one(pid, at=at + 50 * DAY, transport=reject)
    db.refresh(row)
    assert (
        row.state == "sent"
        and row.reminded_at
        and set(route.brokers) <= ops.delivery_holds(db, pid, for_browser=True)
    )
