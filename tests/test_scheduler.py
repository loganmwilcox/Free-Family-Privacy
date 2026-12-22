"""Crash recovery, fencing, idempotency, consent and per-controller circuit tests."""

import json

import pytest
from sqlalchemy import func, select, update

from app import cases
from app import operations as ops
from app import scheduler as work
from app.db import now
from app.models import Domain, Job, Report, Task
from app.workflows import directory


def plan(db, profile, kind="report", broker_id=None):
    at = now()
    work.heartbeat(db, at)
    db.execute(update(Job).values(due_at=at + 999999))
    row = db.scalar(select(Job).filter_by(profile_id=profile.id, kind=kind, broker_id=broker_id))
    row.due_at = at
    db.commit()
    return row, at


def test_worker_interruption_and_stale_claim(db, profile):
    row, t = plan(db, profile)
    a = work.claim(db, t)
    db.commit()
    assert a and work.claim(db, t + work.LEASE - 1) is None
    t += work.LEASE
    b = work.claim(db, t)
    db.commit()
    assert a != b and a[0] == b[0]
    assert not work.finish(db, a, t)
    assert work.finish(db, b, t)
    db.commit()
    assert not work.finish(db, b, t + 1)
    assert db.scalar(select(func.count()).select_from(Report)) == 1
    assert row.last_run == t and row.due_at == t + 30 * ops.DAY


def test_idempotent_heartbeat_and_independent_job_failure(db, profile):
    row, t = plan(db, profile)
    n = db.scalar(select(func.count()).select_from(Job))
    for _ in range(3):
        work.heartbeat(db, t)
    assert n == db.scalar(select(func.count()).select_from(Job))
    for delay in (60, 120, 240):
        ticket = work.claim(db, t)
        assert ticket
        work.finish(db, ticket, t, failed=True)
        db.commit()
        t += delay
        assert row.due_at == t
        assert work.claim(db, t - 1) is None
    assert row.status == "dead" and work.claim(db, t) is None
    assert db.scalar(select(Task.kind)) == "health"
    assert db.get(Domain, work._domain(row)).quarantined
    sibling = db.scalar(select(Job).filter_by(kind="deadlines"))
    sibling.due_at = t
    assert work.claim(db, t)[0] == sibling.id
    work.retry(db, profile, row.id)
    assert work.claim(db, t)[0] == row.id


@pytest.mark.parametrize("reason", ["global", "consent", "adult", "brand", "controller"])
def test_changes_between_claim_and_processing(db, profile, reason):
    row, t = plan(db, profile, "discovery", "demo-cove")
    ticket = work.claim(db, t)
    db.commit()
    system = ops.installation(db)
    if reason == "global":
        system.stopped = True
    elif reason == "consent":
        profile.authorized = False
    elif reason == "adult":
        profile.suspended = True
    else:
        system.paused = json.dumps(["demo-cove" if reason == "brand" else "demo-drift"])
    db.commit()
    assert not work.finish(db, ticket, t + 1)
    db.commit()
    assert not db.scalar(select(cases.Case))
    assert work.claim(db, t + 200) is None
    assert row.status == "pending"


def test_same_controller_cannot_run_in_parallel(db, profile):
    _, t = plan(db, profile, "discovery", "demo-cove")
    other = db.scalar(select(Job).filter_by(broker_id="demo-drift"))
    other.due_at = t + 1
    a = work.claim(db, t)
    db.commit()
    assert work.claim(db, t + 1) is None
    assert work.finish(db, a, t + 2)
    db.commit()
    assert work.claim(db, t + 4) is None
    assert work.claim(db, t + 7)[0] == other.id


def test_changed_page_persists_broken_health_and_failure(db, adult, profile, monkeypatch):
    from app.identity import save_profile

    save_profile(
        db,
        adult,
        profile,
        {"identifiers": [{"kind": "email", "value": "avery@example.test", "discover": True}]},
    )
    job, t = plan(db, profile, "discovery", "demo-atlas")

    def fail(*args):
        raise directory.ChangedSite

    monkeypatch.setattr(directory, "observe", fail)
    ticket = work.claim(db, t)
    work.finish(db, ticket, t)
    db.commit()
    c = db.scalar(select(cases.Case))
    assert c.health == "broken" and c.verification != "verified"
    assert job.attempts == 1 and job.due_at == t + 60


def test_purge_even_if_suspended(db, profile):
    ops.report(db, profile)
    db.flush()
    db.execute(update(Report).values(at=1))
    profile.authorized = False
    profile.suspended = True
    _, t = plan(db, profile, "retention")
    assert work.finish(db, work.claim(db, t), t)
    assert not db.scalar(select(Report))


def test_global_stop_pauses_housekeeping(db, profile):
    _, t = plan(db, profile, "retention")
    ops.installation(db).stopped = True
    db.commit()
    assert work.claim(db, t) is None


def test_deadline_job_tracks_due_rights_without_sending(db, profile):
    from app.db import uid
    from app.rights import RightsRecord

    entry = RightsRecord(id=uid(), profile_id=profile.id)
    entry.save(
        dict(
            id=entry.id,
            status="open",
            broker_id="acxiom",
            remind_on="2000-02-01",
            due_on="2000-02-08",
        )
    )
    db.add(entry)
    job, t = plan(db, profile, "deadlines")
    work.finish(db, work.claim(db, t), t)
    db.commit()
    work.finish(db, work.claim(db, job.due_at), job.due_at)
    db.commit()
    assert len(ops.tasks(db, profile.id)) == 1
    assert ops.tasks(db, profile.id)[0]["kind"] == "deadline"
    assert not db.scalar(select(cases.Case))


def test_manual_followup_for_confirmed_real_catalog_entry_cannot_dispatch(db, adult, profile):
    from app.identity import save_profile

    values = {"name": "Taylor Example", "email": "taylor@example.test", "birth_year": "1987"}
    fields = [{"kind": k, "value": v, "discover": True} for k, v in values.items()]
    save_profile(db, adult, profile, {"identifiers": fields})
    row = cases.record(db, profile, "acxiom", values, now())
    assert row.exposure == "confirmed" and row.verification == "limited"
    job, t = plan(db, profile, "manual_review", "acxiom")
    assert job.interval == 7 * ops.DAY
    assert work.finish(db, work.claim(db, t), t)
    assert ops.tasks(db, profile.id)[0]["kind"] == "manual_discovery"
    assert row.progress == "manual"
    assert row.response == "none"
    profile.frequency = "quarterly"
    work.heartbeat(db, t)
    assert job.interval == 90 * ops.DAY


def test_event_order_survives_same_second_transition():
    t = now()
    states = [
        dict(id="case", history=[dict(at=t, exposure="confirmed"), dict(at=t, exposure="absent")])
    ]
    assert ops.trend(states)[0]["active"] == 0


def test_damaged_case_does_not_block_other_profiles(db, profile):
    import secrets

    from app import auth, identity

    row = cases.record(db, profile, "spokeo", {"url": "https://spokeo.com/synthetic"}, now())
    row.payload = "bad"
    other = auth.create_user(db, "another", secrets.token_urlsafe(24))
    pid = db.scalar(select(identity.Profile.id).filter_by(owner_id=other.id))
    db.commit()
    work.heartbeat(db, now())
    assert db.scalar(select(Task).filter_by(profile_id=profile.id, kind="health"))
    assert db.scalar(select(Job).filter_by(profile_id=pid, kind="report"))
    assert db.scalar(select(Job).filter_by(profile_id=profile.id, kind="retention"))
