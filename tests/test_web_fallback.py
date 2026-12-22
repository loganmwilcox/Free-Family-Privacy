"""Synthetic combined approval through the real queue and a loopback TLS courier."""

from dataclasses import replace
from email import message_from_bytes, policy

import pytest
from sqlalchemy import select

from app import autopilot, courier, drop, identity, routes, visits
from app.crypto import seal, unseal
from app.db import now
from app.workflows.web import Recipe
from tests import test_autopilot as mail
from tests import test_standing as web

home, standing, server = web.home, web.standing, mail.server
PRIMARY = routes.Route("z", "privacy@primary.test", "filed", ("intelius",), ("Primary",), 0, (11,))
SIBLING = routes.Route("a", "privacy@sibling.test", "listed", ("ussearch",), ("Sibling",), 0)
BROAD = replace(PRIMARY, id="b", brokers=("intelius", "spokeo"))


@pytest.fixture
def joint(db, standing, adult, profile, monkeypatch):
    row, key, rule = standing
    visits.stop(db, pid=profile.id)
    monkeypatch.setattr(autopilot.settings, "email", True)
    monkeypatch.setattr(autopilot, "reauthenticate", lambda *_: None)
    monkeypatch.setattr(type(adult), "mfa_enabled", property(lambda self: True))
    box = db.get(autopilot.Mailbox, profile.id)
    box.encrypted = seal(
        autopilot.mailbox_settings(box)
        | dict(smtp="smtp.mail.test", port=465, password="app-password"),
        f"mailbox:{profile.id}:r1",
    )
    db.commit()
    body = autopilot.Plan(
        **mail.body(profile, ("name",), groups=list(routes.DEFAULT_GROUPS), web_sites=[row.site])
    )

    def prepare(book, equivalent=PRIMARY, approve=False, **options):
        monkeypatch.setattr(routes, "book", lambda: {r.id: r for r in book})
        program = rule.model_copy(
            update={"mail_scope": autopilot.route_scope(equivalent) if equivalent else None}
        )
        monkeypatch.setitem(visits.PROGRAMS, row.site, program)
        monkeypatch.setattr(Recipe, "qualified", lambda r: r == program)
        proposal = body.model_copy(update=options)
        preview = autopilot.preview(proposal, adult, db)
        if approve:
            request = autopilot.Approve.model_construct(
                **proposal.model_dump(),
                token=preview["token"],
                verification=autopilot.Credentials.model_construct(),
            )
            autopilot.enable(request, adult, db)
            db.commit()
        return preview["web"][row.site]["fallback"]

    return row, key, prepare


def block(db, key):
    proof, _ = visits.claim(db, key)
    visits.handle(db, key, proof, dict(op="step", index=0, url="about:blank"))
    visits.handle(db, key, proof, dict(op="result", signal="blocked"))
    db.commit()


def test_primary_is_required_even_when_sibling_sorts_first(joint, monkeypatch):
    row, _, prepare = joint
    shipped = [r for r in routes.book().values() if visits.group(row.site).intersection(r.brokers)]
    primary = next(r for r in shipped if r.brokers == (row.site,))
    assert prepare(shipped, primary)["id"] == primary.id
    monkeypatch.setattr(autopilot, "_selected", lambda groups: list(routes.book()))
    for book in ((SIBLING, BROAD, PRIMARY), (PRIMARY, BROAD, SIBLING)):
        assert prepare(book)["id"] == PRIMARY.id
    for route in (SIBLING, BROAD):
        assert prepare([route], route) is None
    assert prepare([PRIMARY], None) is None


@pytest.mark.parametrize("invalid", [SIBLING, BROAD])
@pytest.mark.parametrize("legacy", [True, False])
def test_old_signed_fallback_cannot_reach_courier(db, joint, invalid, legacy):
    row, key, prepare = joint
    prepare([invalid], invalid, approve=True)
    grant = db.get(autopilot.Grant, key[0])
    plan, fields, sender = autopilot.standing(db, db.get(identity.Profile, key[0]))
    plan["web"][row.site]["fallback"] = dict(
        id=invalid.id, mailbox=invalid.mailbox, scope=autopilot.route_scope(invalid)
    )
    if not legacy:
        plan["web"][row.site]["fallback"]["names"] = list(invalid.names)
    plan["fallback_active"] = [row.site]
    plan["digest"] = autopilot.digest(fields, sender, plan)
    grant.encrypted = seal(plan, f"grant:{key[0]}")
    row.state = "email_fallback"
    queued = autopilot.Outreach(id="legacy", profile_id=key[0], route_id=invalid.id, due_at=0)
    queued.encrypted = seal(
        dict(brokers=list(invalid.brokers), scope=autopilot.route_scope(invalid)), queued.context
    )
    db.add(queued)
    db.commit()
    assert courier.claim(key[0], now()) is None
    assert not autopilot.allowed_routes(plan)


def test_blocked_before_admission_sends_once_only_for_primary(db, joint, server):
    row, key, prepare = joint
    prepare([SIBLING, PRIMARY], approve=True)
    assert not db.scalar(select(autopilot.Outreach))
    block(db, key)
    assert row.state == "email_fallback"
    assert courier.send_one(key[0])
    assert not courier.send_one(key[0], at=now() + 3600)
    assert len(server.sent) == 1
    message = message_from_bytes(server.sent[0], policy=policy.default)
    assert message["To"] == PRIMARY.mailbox and "Sibling" not in message.get_content()
    (request,) = mail.requests(db, state="sent")
    autopilot.note_reply(db, request, "done", "primary.test", now())
    assert unseal(request.encrypted, request.context)["brokers"] == [row.site]
    assert row.state == "email_fallback" and not db.scalar(select(autopilot.GuidedCheck))


@pytest.mark.parametrize("change", ["web_stop", "grant_stop", "recipient", "expired", "recipe"])
def test_fallback_rechecks_after_intent(db, joint, monkeypatch, change):
    row, key, prepare = joint
    prepare([PRIMARY], approve=True)
    block(db, key)
    job = courier.claim(key[0], now())
    assert job
    if change == "web_stop":
        visits.stop(db, pid=key[0])
    elif change == "grant_stop":
        db.get(autopilot.Grant, key[0]).enabled = False
    elif change == "recipient":
        monkeypatch.setattr(
            routes, "book", lambda: {PRIMARY.id: replace(PRIMARY, mailbox="changed@primary.test")}
        )
    elif change == "expired":
        visits.save(row, visits.read(row) | {"expires": now()})
    else:
        monkeypatch.delitem(visits.PROGRAMS, row.site)
    db.commit()
    with pytest.raises(courier.Withdrawn):
        courier._authorize_delivery(key[0], job)


def test_no_fallback_on_uncertain_web_send(db, joint):
    row, key, prepare = joint
    prepare([PRIMARY], approve=True)
    web.run(db, key, "blocked")
    assert row.state == "uncertain" and not db.scalar(select(autopilot.Outreach))


def test_two_couriers_cannot_claim_the_same_fallback(db, joint):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    _, key, prepare = joint
    prepare([PRIMARY], approve=True)
    block(db, key)
    start = Barrier(2)

    def claim():
        start.wait(timeout=5)
        return courier.claim(key[0], now())

    with ThreadPoolExecutor(max_workers=2) as pool:
        claims = [pool.submit(claim) for _ in range(2)]
        assert sum(bool(c.result(timeout=10)) for c in claims) == 1
    assert len(mail.requests(db, state="sending")) == 1


def test_drop_exclusion_prevents_primary_fallback_on_block(db, joint, adult, profile):
    row, key, prepare = joint
    drop.record(
        drop.Record(profile_id=profile.id, confirmed_ca_filing=True, filed_on="2026-01-01"),
        adult,
        db,
    )
    assert prepare([PRIMARY], approve=True, jurisdiction="CA", skip_drop_filed=True) is None
    block(db, key)
    assert row.state != "email_fallback"
    assert not db.scalar(select(autopilot.Outreach))
    assert courier.claim(profile.id, now()) is None


def test_agent_recipe_requires_specific_review_and_stop_fences_open_visit(
    db, joint, profile, adult, monkeypatch
):
    import secrets

    from fastapi import HTTPException

    from app import auth, mandates, sending

    row, key, _ = joint
    monkeypatch.setattr(sending, "reauthenticate", lambda *_: None)
    monkeypatch.setattr(routes, "book", lambda: {PRIMARY.id: PRIMARY})
    adult.totp = seal("synthetic", f"totp:{adult.id}")
    agent = auth.create_user(db, "helper", secrets.token_urlsafe(24))
    agent.totp = seal("synthetic", f"totp:{agent.id}")
    db.scalar(select(identity.Profile).filter_by(owner_id=agent.id)).authorized = True
    db.commit()
    body = mail.body(
        profile, ("name",), manager="helper", agent_name="Test Agent", web_sites=[row.site]
    )
    with pytest.raises(HTTPException):
        sending.preview(sending.Offer(**body), adult, db)
    monkeypatch.setitem(sending.AGENT_RECIPES, row.site, visits.PROGRAMS[row.site].digest)
    preview = sending.preview(sending.Offer(**body), adult, db)
    verification = auth.Credentials.model_construct()
    receipt = sending.authorize(
        sending.Consent(
            **body, token=preview["token"], verification=verification, authorize_agent=True
        ),
        adult,
        db,
    )
    db.commit()
    target = dict(profile_id=profile.id, mandate_id=receipt["id"])
    reviewed = sending.review(sending.Target(**target), agent, db)
    sending.accept(
        sending.Accept(
            **target, token=reviewed["token"], confirm_identity=True, verification=verification
        ),
        agent,
        db,
    )
    db.commit()
    proof, _ = visits.claim(db, key)
    db.commit()
    visits.current(db, key, proof)
    db.commit()
    mandates.revoke_by_code(mandates.Stop(code=receipt["code"]), db)
    db.commit()
    assert not db.get(autopilot.Grant, profile.id).enabled
    assert row.state == "stopped"
    with pytest.raises(HTTPException):
        visits.handle(db, key, proof, dict(op="step", index=0, url="about:blank"))
