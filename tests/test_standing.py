"""Standing approval, authenticated inbox and relisting without external network."""

from email.message import EmailMessage
from email.utils import formatdate

import pytest
from fastapi import HTTPException

from app import autopilot, identity, visit_mail, visits
from app.crypto import seal
from app.db import now, uid
from app.models import WebVisit
from app.workflows.web import Confirmation, Recipe, Step
from tests import test_web_visits as web

home = web.home
C = Confirmation(
    sender="mail.example.test",
    subject="Confirm your removal",
    host="confirm.example.test",
    prefix="/remove?t=",
    hours=24,
    success="Suppression confirmed",
)
LINK = "https://confirm.example.test/remove?t=" + "a" * 24
DOMAIN = "mail.example.test"
PASS = "mx.google.com; dmarc=pass header.from=" + DOMAIN


def message(at, verdict=PASS, recipient=web.DETAILS["email"], link=LINK):
    msg = EmailMessage()
    msg["Authentication-Results"] = verdict
    msg["From"] = "support@" + DOMAIN
    msg["To"] = recipient
    msg["Subject"] = C.subject
    msg["Date"] = formatdate(at, usegmt=True)
    msg.set_content('<a href="' + link + '">Confirm</a>', subtype="html")
    return msg.as_bytes()


def test_verdict_window_recipient_and_link():
    def assess(email):
        return visit_mail.assess(email, C, web.DETAILS["email"], "google.com", 1000, 1300, 1100)

    assert assess(message(1050)) == (True, [LINK])
    assert assess(message(1050, "mx.google.com; dkim=pass header.d=" + DOMAIN))[0]
    for raw in [
        message(999),
        message(1050, "mx.google.com; dmarc=fail header.from=" + DOMAIN),
        message(1050, "bad.test; dkim=pass header.d=" + DOMAIN),
        message(1050, recipient="other@example.test"),
        message(1050, link=LINK.replace("test/", "test.evil/")),
        message(1050, link=LINK + "&next=evil"),
    ]:
        assert not assess(raw)[0]


@pytest.fixture
def standing(db, home, profile, adult, monkeypatch):
    row, key = home
    visits.stop(db, pid=profile.id)
    host = "example.test"
    program = Recipe(
        version=2,
        revision=1,
        site=row.site,
        start="https://example.test/search",
        hosts=(host, C.host),
        terms="",
        steps=(
            Step(action="goto", host=host),
            Step(
                action="select_record",
                host=host,
                selector="article",
                value="a",
                match={"name": "h2", "city": "b", "state": "i"},
                corroborate=("name", "city", "state"),
            ),
            Step(action="fill", host=host, fields={"email": "input"}),
            Step(action="click", host=host, submit=True, selector="button"),
            Step(action="expect", host=host),
        ),
        success="Request received",
        failure=("Error",),
        goal="removal",
        confirmation=C,
        absent="No listings",
    )
    monkeypatch.setitem(visits.PROGRAMS, row.site, program)
    monkeypatch.setattr(Recipe, "qualified", lambda r: r == program)
    details = web.DETAILS | {"name": "River Example", "city": "Example", "state": "TN"}
    identity.save_profile(
        db, adult, profile, {"identifiers": [dict(kind=k, value=v) for k, v in details.items()]}
    )
    box = autopilot.Mailbox(
        profile_id=profile.id,
        revision="r1",
        status="ok",
        validity=42,
        cursor=12,
        encrypted=seal(
            dict(address=details["email"], imap="imap.gmail.com"), f"mailbox:{profile.id}:r1"
        ),
    )
    db.add(box)
    db.commit()
    row = visits.approve(db, profile, program, details, mode="standing", days=365, interval=7)
    db.commit()
    return row, key, program


def run(db, key, goal="submitted"):
    proof, cmd = visits.claim(db, key)
    db.commit()
    for i, _step in enumerate(cmd["program"]["steps"]):
        visits.handle(db, key, proof, dict(op="step", index=i, url=cmd["program"]["start"]))
        if cmd["confirming"] and i == 0:
            visits.handle(
                db,
                key,
                proof,
                dict(
                    op="network",
                    request=dict(url=cmd["program"]["start"], method="GET", headers={}, body=""),
                ),
            )
        db.commit()
        if goal == "absent":
            break
    visits.handle(db, key, proof, dict(op="result", signal=goal))
    db.commit()
    return cmd


def test_removal_verify_absence_then_relist(db, standing, monkeypatch):
    row, key, rule = standing
    run(db, key)
    assert row.state == "pending_mail"
    visit_mail.receive(db, row, [message(now())], "google.com", now())
    db.commit()
    assert row.state == "queued" and LINK not in row.transient
    assert run(db, key)["program"]["start"] == LINK
    assert row.state == "confirmed" and not row.transient
    # A week later the one-use link has expired. The standing grant is still valid.
    later = row.until + 1
    monkeypatch.setattr(visits, "now", lambda: later)
    visits.recover(db)
    assert run(db, key, "absent")["observe"]
    assert row.state == "absent"
    row.until = now()
    visits.recover(db)
    assert not run(db, key)["observe"]
    assert row.state == "pending_mail"
    with pytest.raises(HTTPException):
        visits.claim(db, key)


def test_conflicting_links_never_auto_open(db, standing):
    row, key, _ = standing
    run(db, key)
    visit_mail.receive(
        db, row, [message(now()), message(now(), link=LINK + "x")], "google.com", now()
    )
    assert row.state == "mail_review"
    assert not visits.transient(row)
    with pytest.raises(HTTPException):
        visits.claim(db, key)


def test_expiry_and_unrelated_change(db, standing, profile, adult):
    row, key, _ = standing
    fields = identity.identifiers(profile) + [dict(kind="phone", value="5555550101")]
    identity.save_profile(db, adult, profile, {"identifiers": fields})
    db.commit()
    proof, _ = visits.claim(db, key)
    d = visits.read(row)
    d["expires"] = now()
    visits.save(row, d)
    with pytest.raises(HTTPException):
        visits.current(db, key, proof)


def test_joint_preview_ties_hosts_and_details_to_mail_token(
    db, standing, adult, profile, monkeypatch
):
    from app.config import settings

    monkeypatch.setattr(settings, "email", True)
    row, _, rule = standing
    fields = [x["id"] for x in identity.identifiers(profile) if x["kind"] == "name"]
    plan = autopilot.Plan(
        profile_id=profile.id, fields=fields, groups=["filed"], web_sites=[row.site]
    )
    first = autopilot.preview(plan, adult, db)
    assert first["web"][row.site]["hosts"] == list(rule.hosts)
    monkeypatch.setitem(
        visits.PROGRAMS, row.site, rule.model_copy(update={"hosts": (*rule.hosts, "second.test")})
    )
    with pytest.raises(HTTPException):
        autopilot.preview(plan, adult, db)


def test_refuse_early_repeat_on_persistent_listing(db, standing):
    row, key, _ = standing
    run(db, key)
    visit_mail.receive(db, row, [message(now())], "google.com", now())
    db.commit()
    run(db, key)
    row.until = now()
    visits.recover(db)
    proof, cmd = visits.claim(db, key)
    assert cmd["observe"]
    with pytest.raises(HTTPException):
        for i in range(4):
            visits.handle(db, key, proof, dict(op="step", index=i, url=cmd["program"]["start"]))


def test_mail_stop_does_not_release_duplicate_guard(db, standing, profile):
    row, key, rule = standing
    run(db, key)
    visits.stop(db, pid=profile.id)
    assert row.state == "uncertain"
    with pytest.raises(HTTPException):
        visits.approve(db, profile, rule, visits.read(row)["values"])


@pytest.mark.parametrize("reverse", [False, True])
def test_shared_confirmation_stays_ambiguous_across_polls(db, standing, monkeypatch, reverse):
    row, key, rule = standing
    run(db, key)
    second = rule.model_copy(update={"site": "usphonebook"})
    monkeypatch.setitem(visits.PROGRAMS, second.site, second)
    monkeypatch.setattr(Recipe, "qualified", lambda r: r in (rule, second))
    other = visits.WebVisit(
        profile_id=row.profile_id, site=second.site, state="pending_mail", until=0
    )
    visits.save(other, visits.read(row) | {"id": "second", "digest": second.digest})
    db.add(other)
    db.commit()
    at = now()
    batch = [message(at)]
    for item in [other, row] if reverse else [row, other]:
        visit_mail.receive(db, item, batch, "google.com", at)
        db.commit()
        db.expire_all()
    assert row.state == other.state == "mail_review"
    assert not any("link" in visits.transient(v) for v in (row, other))


def test_consumed_link_redelivery_cannot_start_another_visit(db, standing):
    row, key, _ = standing
    run(db, key)
    at = now()
    visit_mail.receive(db, row, [message(at)], "google.com", at)
    db.commit()
    run(db, key)
    d = visits.read(row)
    d.update(phase="remove", admitted=at, deadline=at + 300)
    visits.save(row, d)
    row.state = "pending_mail"
    db.commit()
    visit_mail.receive(db, row, [message(at)], "google.com", at)
    assert row.state == "mail_review" and not visits.transient(row)


@pytest.mark.parametrize("state", ["queued", "pending_mail", "submitted", "confirmed"])
def test_edit_mail_budget_preserves_visit(db, standing, adult, profile, monkeypatch, state):
    row, key, _ = standing
    monkeypatch.setattr(autopilot.settings, "email", True)
    monkeypatch.setattr(autopilot, "reauthenticate", lambda *_: None)
    monkeypatch.setattr(autopilot, "enqueue", lambda *_: None)
    monkeypatch.setattr(type(adult), "mfa_enabled", property(lambda self: True))
    fields = [x["id"] for x in identity.identifiers(profile) if x["kind"] == "name"]
    body = autopilot.Plan(
        profile_id=profile.id, fields=fields, groups=["filed"], web_sites=[row.site]
    )
    visits.stop(db, pid=profile.id)
    db.commit()

    def approve():
        token = autopilot.preview(body, adult, db)["token"]
        request = autopilot.Approve.model_construct(
            **body.model_dump(), token=token, verification=autopilot.Credentials.model_construct()
        )
        autopilot.enable(request, adult, db)
        db.commit()

    approve()
    if state != "queued":
        run(db, key)
        if state == "confirmed":
            visit_mail.receive(db, row, [message(now())], "google.com", now())
            db.commit()
            run(db, key)
        elif state == "submitted":
            row.state = state
            db.commit()
    before = (row.state, row.until, visits.read(row))
    body.daily = 15
    approve()
    assert row.state == state
    assert (row.state, row.until, visits.read(row)) == before
    assert autopilot.terms(db.get(autopilot.Grant, profile.id))["daily"] == 15
    body.repeat_days = 365
    with pytest.raises(HTTPException):
        approve()
    db.rollback()
    assert (row.state, row.until, visits.read(row)) == before


def test_suffixed_case_triggers_ambiguous_confirmation_review(db, standing):
    row, key, _ = standing
    run(db, key)
    at = now()
    other = WebVisit(
        profile_id=row.profile_id, site=row.site + ".extra", state="pending_mail", until=at
    )
    visits.save(other, visits.read(row) | {"id": uid()})
    db.add(other)
    db.commit()
    visit_mail.receive(db, row, [message(at)], "google.com", at)
    assert row.state == "mail_review" and not visits.transient(row)
