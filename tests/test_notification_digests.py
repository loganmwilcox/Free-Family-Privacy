"""Synthetic owner-only, counts-only notifications with durable timing and quiet periods."""

import json
from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from app import courier, notify
from app import operations as ops
from app.auth import create_user
from app.identity import Profile
from app.models import BrowserWork, Task
from app.notify import NotificationConfig
from app.operations import DAY

pytest_plugins = ["tests.test_autopilot"]
BASE = int(datetime(2026, 6, 1, 22, 0, tzinfo=UTC).timestamp())


@pytest.fixture()
def clock(monkeypatch):
    times = [BASE]
    monkeypatch.setattr(courier, "now", lambda: times[0])
    monkeypatch.setattr(notify, "now", lambda: times[0])
    return times


def configure(db, adult, profile, **choices):
    config = notify.SaveNotification(
        profile_id=profile.id, provider="ntfy", topic="synthetic-digest", **choices
    )
    state = notify.save_config(config, adult, db)
    db.commit()
    assert courier.check_notifications(profile.id, poster=lambda *args: None)
    return state


def browser_task(db, pid, state, *, due=BASE, complete=False):
    task = Task(
        profile_id=pid,
        broker_id="private-broker",
        kind="private-task-label",
        reason="untrusted-content",
        due_at=due,
        completed_at=BASE if complete else None,
    )
    db.add(task)
    db.flush()
    db.add(BrowserWork(task_id=task.id, state=state, grant_id="opaque", encrypted="unreadable"))


@pytest.mark.parametrize(("cadence", "days"), [("daily", 1), ("weekly", 7)])
def test_digest_counts_only_due_owner_exceptions(db, adult, house, clock, cadence, days):
    state = configure(db, adult, house, digest=cadence, on_attention=False)
    assert state["digest"] == cadence and state["next_digest_at"] == BASE + days * DAY
    other = create_user(db, "unrelated", "unrelated synthetic passphrase")
    sibling = db.query(Profile).filter_by(owner_id=other.id).one()
    for state in ("attention", "uncertain", "waiting", "queued", "leased", "admitted"):
        browser_task(db, house.id, state)
    browser_task(db, house.id, "attention", complete=True)
    browser_task(db, house.id, "attention", due=BASE + (days + 1) * DAY)
    browser_task(db, sibling.id, "attention")
    ops.task(db, house.id, "deletion", "secret-label")
    db.commit()
    sent = []

    def send():
        return courier.alert(house.id, poster=lambda *args: sent.append(args))

    clock[0] += days * DAY - 1
    assert not send()
    clock[0] += 1
    assert send()
    assert len(sent) == 1
    payload = sent[0][1].decode()
    assert "4 items" in payload
    assert all(
        secret not in payload for secret in ("Avery", "private", "untrusted", "secret", house.id)
    )
    clock[0] += courier.POLL_EVERY + 1
    assert not send()
    db.expire_all()
    cfg = notify.notification_state(db, house)
    assert cfg["next_digest_at"] == BASE + 2 * days * DAY
    assert "daily" not in db.get(NotificationConfig, house.id).encrypted
    assert "private" not in json.dumps(cfg)


def test_quiet_digest_survives_outage_and_rechecks_stops(db, adult, house, clock):
    configure(db, adult, house, digest="daily", quiet_start="22:00", quiet_end="07:30")
    browser_task(db, house.id, "waiting")
    db.commit()
    sent = []

    def send():
        return courier.alert(house.id, poster=lambda *args: sent.append(args))

    clock[0] += DAY
    assert not send()
    clock[0] += 9 * 3600 + 29 * 60
    assert not send()
    clock[0] += 60
    ops.installation(db).stopped = True
    db.commit()
    assert not send()
    ops.installation(db).stopped = False
    db.commit()

    def down(*args):
        raise OSError("synthetic transport unavailable")

    assert not courier.alert(house.id, poster=down)
    assert not send()
    clock[0] += courier.POLL_EVERY
    assert send() and len(sent) == 1


@pytest.mark.parametrize("allow", [True, False])
def test_urgent_bypass_requires_opt_in(db, adult, house, clock, allow):
    configure(db, adult, house, quiet_start="21:00", quiet_end="06:00", urgent_alerts=allow)
    row = db.get(NotificationConfig, house.id, populate_existing=True)
    row.owed, row.urgent = 1, True
    db.commit()
    sent = []
    assert courier.alert(house.id, poster=lambda *args: sent.append(args)) is allow
    if not allow:
        assert not sent
        clock[0] += 8 * 3600
        assert courier.alert(house.id, poster=lambda *args: sent.append(args))
    assert sent[0][2]["Priority"] == ("high" if allow else "default")


def test_empty_digest_advanced_and_unconfigured_digests_never_sent(db, adult, house, clock):
    configure(db, adult, house, digest="daily")
    clock[0] += DAY * 30
    assert not courier.alert(house.id, poster=lambda *args: pytest.fail("empty digest"))
    db.expire_all()
    assert notify.notification_state(db, house)["next_digest_at"] == clock[0] + DAY
    configure(db, adult, house)
    browser_task(db, house.id, "uncertain")
    db.commit()
    clock[0] += DAY * 30
    assert not courier.alert(house.id, poster=lambda *args: pytest.fail("digest not selected"))


def test_timezone_tracks_daylight_saving_and_same_day_quiet_period():
    config = {"quiet_start": "17:00", "quiet_end": "18:00", "quiet_zone": "America/Chicago"}
    assert notify.quiet(config, BASE)
    winter = int(datetime(2026, 1, 1, 22, tzinfo=UTC).timestamp())
    assert not notify.quiet(config, winter)
    assert notify.quiet(config, winter + 3600)
    assert not notify.quiet(config, winter + 7200)


@pytest.mark.parametrize(
    "invalid",
    [
        {"quiet_start": "20:00"},
        {"quiet_start": "24:00", "quiet_end": "07:00"},
        {"quiet_start": "10:00", "quiet_end": "10:00"},
        {"quiet_zone": "../bad/path"},
        {"quiet_zone": "Mars/Phobos"},
        {"digest": "hourly"},
        {"urgent_alerts": "yes"},
    ],
)
def test_invalid_preferences_refused(invalid):
    with pytest.raises(ValidationError):
        notify.SaveNotification(profile_id="one", provider="ntfy", **invalid)


@pytest.mark.parametrize("recovered", [True, False])
def test_quiet_period_rechecks_mailbox_outage_before_notifying(db, adult, house, clock, recovered):
    from app.autopilot import Mailbox
    from tests.test_autopilot import connect

    connect(db, house.id, status="failed")
    configure(db, adult, house, quiet_start="21:00", quiet_end="05:00")
    box = db.get(Mailbox, house.id)
    box.error = "sign_in"
    db.commit()
    received = []
    assert not courier._alert_sign_in(house.id, poster=lambda *args: received.append(args))
    if recovered:
        box.status, box.error = "ok", None
        db.commit()
    clock[0] += 7 * 3600
    assert courier.alert(house.id, poster=lambda *args: received.append(args)) is not recovered
    assert len(received) == (0 if recovered else 1)
    clock[0] += DAY
    assert not courier.alert(house.id, poster=lambda *args: received.append(args))


def test_email_digest_rechecks_authorization_before_message_data(
    db, adult, house, clock, monkeypatch
):
    from app.identity import identifiers
    from tests.test_autopilot import connect

    connect(db, house.id)
    destination = next(f["id"] for f in identifiers(house) if f["kind"] == "email")
    notify.save_config(
        notify.SaveNotification(
            profile_id=house.id, provider="email", email_id=destination, digest="daily"
        ),
        adult,
        db,
    )
    browser_task(db, house.id, "waiting")
    db.commit()
    assert courier.check_notifications(house.id, transport=lambda *args: None)
    clock[0] += DAY
    attempts = []

    class Interrupted:
        def mail(self, *_):
            return 250, b"OK"

        def rcpt(self, *_):
            attempts.append("recipient")
            notify.remove_config(notify.Subject(profile_id=house.id), adult, db)
            db.commit()
            return 250, b"OK"

        def data(self, *_):
            pytest.fail("Sent a digest after revocation")

        def quit(self):
            pass

    monkeypatch.setattr(courier, "_session", lambda _: Interrupted())
    assert not courier.alert(house.id)
    assert attempts == ["recipient"]


def test_stale_digest_is_disabled_after_restore(db, adult, house, clock):
    configure(db, adult, house, digest="weekly")
    browser_task(db, house.id, "uncertain")
    notify.after_restore(db)
    db.commit()
    clock[0] += 8 * DAY
    assert not courier.alert(house.id, poster=lambda *args: pytest.fail("restored notification"))
    assert not notify.notification_state(db, house)["next_digest_at"]


def test_same_identifier_new_email_cannot_receive_pending_digest(db, adult, house, clock):
    from app.identity import identifiers, save_profile
    from tests.test_autopilot import connect

    connect(db, house.id)
    fields = identifiers(house)
    address = next(f for f in fields if f["kind"] == "email")
    notify.save_config(
        notify.SaveNotification(
            profile_id=house.id, provider="email", email_id=address["id"], digest="daily"
        ),
        adult,
        db,
    )
    browser_task(db, house.id, "waiting")
    db.commit()
    assert courier.check_notifications(house.id, transport=lambda *args: None)
    address["value"] = "changed@example.test"
    save_profile(db, adult, house, {"identifiers": fields})
    db.commit()
    clock[0] += DAY
    assert not courier.alert(house.id, transport=lambda *args: pytest.fail("changed destination"))
    db.expire_all()
    assert notify.notification_state(db, house)["error"] == "address_changed"
