"""Offline provider state, credential lifetime, authentication and correlation."""

import json
from email import policy
from email.parser import BytesParser

import pytest

from app import autopilot, backup, courier, outlook
from app import db as database
from app.config import settings
from app.crypto import unseal
from app.db import now, uid
from tests import test_autopilot as mail
from tests import test_backup

house = mail.house
keys = test_backup.keys
ADDRESS = "person@outlook.com"
TOKEN = {
    "token_type": "Bearer",
    "access_token": "a" * 28,
    "refresh_token": "b" * 28,
    "expires_in": 3600,
}


def test_private_sign_in_check_refresh_and_removal(db, house, adult, keys, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "microsoft_client_id", uid())
    pid = house.id
    clock = now()
    monkeypatch.setattr(outlook, "now", lambda: clock)
    connect = autopilot.Connect(profile_id=pid, provider="outlook", address=ADDRESS)
    autopilot.connect(connect, adult, db)
    db.commit()

    def get():
        db.expire_all()
        return db.get(autopilot.Mailbox, pid)

    results = iter(
        [
            dict(device_code="c" * 28, user_code="FICTITIOUS", expires_in=900, interval=5),
            {"error": "authorization_pending"},
            {"error": "slow_down"},
            TOKEN,
            TOKEN | {"access_token": "d" * 28},
        ]
    )
    calls = []

    def request(endpoint, data):
        calls.append((endpoint, set(data)))
        return next(results)

    monkeypatch.setattr(outlook, "post", request)
    outlook.advance(pid)
    assert calls == [("devicecode", {"client_id", "scope"})]
    state = autopilot.state(pid, adult, db)
    assert state["outlook_pair"]["code"] == "FICTITIOUS" and "c" * 28 not in json.dumps(state)
    assert not courier.check_mailbox(pid, verifier=lambda _: pytest.fail("too early"))
    for delta in (5, 5, 10):
        clock += delta
        outlook.advance(pid)
    config = autopilot.mailbox_settings(get())
    assert "device" not in config and "pair" not in config
    assert outlook.sasl(config).startswith("user=" + ADDRESS + "\x01auth=Bearer ")
    assert courier.check_mailbox(pid, verifier=lambda _: (123, 5))
    assert get().status == "ok"
    old = get().revision
    clock += 3490
    outlook.advance(pid)
    assert get().revision == old
    assert "d" * 28 in outlook.sasl(autopilot.mailbox_settings(get()))
    assert "d" * 28 not in json.dumps(autopilot.state(pid, adult, db))
    path = tmp_path / "test.fpb"
    with database.Sessions() as session:
        backup.snapshot(session, path)
    saved = json.loads(backup._box().decrypt(path.read_bytes()))["tables"]["mailboxes"][0]
    assert unseal(saved["encrypted"], f"mailbox:{pid}:{old}") == {"address": ADDRESS}
    autopilot.disconnect(autopilot.Subject(profile_id=pid), adult, db)
    db.commit()
    outlook.advance(pid)
    assert get() is None


def test_expired_device_and_unexpected_token_fail_closed(monkeypatch):
    client = uid()
    monkeypatch.setattr(settings, "microsoft_client_id", client)
    monkeypatch.setattr(outlook, "post", lambda *_: pytest.fail("unexpected grant"))
    with pytest.raises(ValueError):
        outlook.next_state({"client": client, "device": "c" * 20, "expires": 10}, 10)
    with pytest.raises(ValueError):
        outlook.next_state({"client": uid()}, 10)
    with pytest.raises(ValueError):
        outlook.token("secret\r\n" + "z" * 28)


def test_custom_imap_has_no_implicit_authority():
    host = "broker.example"
    raw = (
        f"From: desk@{host}\nTo: me@example.test\nSubject: Your privacy request\n"
        f"Authentication-Results: mx.mail.test; dkim=pass header.d={host}\n\nRemoved."
    ).encode()
    msg = BytesParser(policy=policy.default).parsebytes(raw)
    assert courier.authenticated(msg, host, "mail.test")
    ref = uid()
    result = courier.inspect_reply(
        raw,
        known={ref},
        active_domains={host: ref},
        verdict=courier.VERDICTS.get("imap.mail.test"),
        sender="me@example.test",
    )
    assert not result["ref"]
    msg["Authentication-Results"] = "mx.mail.test; dkim=fail"
    assert not courier.authenticated(msg, host, "mail.test")


def test_connection_retry_is_bounded_and_never_stores_server_message(db, house, monkeypatch):
    pid = house.id
    mail.connect(db, pid, status="pending")
    clock = now()
    monkeypatch.setattr(courier, "now", lambda: clock)

    def offline(_):
        raise OSError("sensitive server error")

    monkeypatch.setattr(courier, "_session", offline)
    assert courier.check_mailbox(pid)
    row = db.get(autopilot.Mailbox, pid, populate_existing=True)
    assert (row.status, row.error) == ("pending", "smtp")
    assert not courier.check_mailbox(pid)
    clock += 121
    assert courier.check_mailbox(pid)
    db.refresh(row)
    assert (row.status, row.error) == ("failed", "smtp")
    assert not courier.check_mailbox(pid)


def test_failed_account_check_erases_bearer_credentials(db, house, adult, monkeypatch):
    monkeypatch.setattr(settings, "microsoft_client_id", uid())
    pid = house.id
    autopilot.connect(
        autopilot.Connect(profile_id=pid, provider="outlook", address=ADDRESS), adult, db
    )
    db.commit()
    monkeypatch.setattr(
        outlook, "next_state", lambda box, _: box | {"access": "a" * 30, "refresh": "b" * 30}
    )
    outlook.advance(pid)

    def decline(_):
        raise courier.SignInFailed

    assert courier.check_mailbox(pid, verifier=decline)
    row = db.get(autopilot.Mailbox, pid, populate_existing=True)
    assert row.status == "failed" and autopilot.mailbox_settings(row) == {"address": ADDRESS}
