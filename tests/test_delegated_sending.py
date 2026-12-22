"""Two MFA accounts, exact opt-in and a synthetic, loopback-only TLS mail server."""

import hashlib
from email import message_from_bytes, policy

import pytest
from sqlalchemy import select

from app import auth, autopilot, courier, identity, operations, routes, sending
from app.config import settings
from app.db import Audit, now
from app.models import MailMandate
from tests import test_autopilot as mail
from tests import test_household_manager as household

adults, household_mode, server = household.adults, household.household_mode, mail.server
ROOT = "/api/mandates/mail"


@pytest.fixture
def offer(adults, db, monkeypatch):
    monkeypatch.setattr(settings, "email", True)
    _, _, profile, _, _ = adults
    identity.save_profile(
        db,
        db.get(auth.User, profile.owner_id),
        profile,
        {
            "identifiers": [
                {"kind": "name", "value": "Synthetic Resident"},
                {"kind": "phone", "value": "615-555-0112"},
                {"kind": "state", "value": "CA"},
            ]
        },
    )
    mail.connect(db, profile.id)
    route = routes.Route(
        "one", "privacy@primary.test", "filed", ("intelius",), ("Primary",), 0, (11,)
    )
    monkeypatch.setattr(routes, "book", lambda: {"one": route})
    return mail.body(
        profile, ("name",), manager="manager", agent_name="Avery Manager", jurisdiction="CA"
    )


def post(client, suffix, body):
    answer = client.post(ROOT + suffix, json=body)
    assert answer.status_code == 200, answer.text
    return answer.json()


def delegate(adults, offer):
    owner, manager, profile, proof, fresh = adults
    preview = post(owner, "/preview", offer)
    receipt = post(
        owner, "", offer | dict(token=preview["token"], verification=proof, authorize_agent=True)
    )
    target = dict(profile_id=profile.id, mandate_id=receipt["id"])
    details = post(manager, "/review", target)
    assert preview["letter"] == details["letter"]
    return (
        receipt,
        details,
        target | dict(token=details["token"], verification=fresh, confirm_identity=True),
    )


def test_exact_pilot_authorized_by_two_people_and_one_local_delivery(offer, adults, db, server):
    owner, manager, profile, _, _ = adults
    offer["pilot"] = ["one"]
    receipt, details, body = delegate(adults, offer)
    assert not mail.requests(db)
    assert not courier.claim(profile.id, now())
    assert "Avery Manager" in receipt["permission"]
    assert "app-password" not in str(details) and "615-555-0112" not in str(details)
    row = db.get(MailMandate, receipt["id"])
    assert row.revocation_digest == hashlib.sha256(receipt["code"].encode()).hexdigest()
    assert "Avery" not in row.encrypted
    assert (
        manager.get("/api/state", params={"profile_id": profile.id, "vault": "true"}).status_code
        == 404
    )
    for client, extra, code in [
        (owner, {}, 404),
        (manager, {"token": "a" * 64}, 409),
        (manager, {"groups": ["listed"]}, 422),
        (manager, {"confirm_identity": False}, 409),
        (manager, {"verification": {"password": body["verification"]["password"]}}, 403),
    ]:
        assert client.post(ROOT + "/accept", json=body | extra).status_code == code
    post(manager, "/accept", body)
    assert manager.post(ROOT + "/accept", json=body).status_code == 409
    db.expire_all()
    assert len(mail.requests(db)) == 1
    assert courier.send_one(profile.id)
    assert not courier.send_one(profile.id, at=now() + 140 * operations.DAY)
    assert len(server.sent) == 1
    msg = message_from_bytes(server.sent[0], policy=policy.default)
    assert "Avery Manager" in msg["From"] and mail.SENDER in msg["From"]
    assert (
        "Authorized agent" in msg["Subject"]
        and courier.reference(server.sent[0]) == mail.requests(db)[0].id
    )
    assert (
        msg.get_content().strip().replace("\r\n", "\n")
        == details["destinations"][0]["letter"].strip()
    )
    assert "own behalf" not in msg.get_content() and "Synthetic Resident" in msg.get_content()
    assert (
        db.scalar(select(Audit.actor_id).filter_by(event="mail_mandate.accepted"))
        == manager.get("/api/state").json()["user"]["id"]
    )


@pytest.mark.parametrize(
    "event",
    [
        "anonymous",
        "revoked",
        "expired",
        "owner_paused",
        "manager_paused",
        "consent",
        "mailbox",
        "edited",
    ],
)
def test_fresh_guard_after_claim(offer, adults, db, event, monkeypatch):
    owner, manager, p, _, _ = adults
    receipt, _, body = delegate(adults, offer)
    post(manager, "/accept", body)
    job = courier.claim(p.id, now() + 1)
    assert job
    if event == "anonymous":
        with household.browser() as guest:
            assert (
                guest.post(
                    "/api/mandates/revoke-by-code", json={"code": receipt["code"]}
                ).status_code
                == 200
            )
    if event == "revoked":
        assert (
            owner.post(
                "/api/mandates/revoke", json={"profile_id": p.id, "mandate_id": receipt["id"]}
            ).status_code
            == 200
        )
    if event == "expired":
        monkeypatch.setattr(sending, "now", lambda: now() + sending.TERM)
    if event in ("owner_paused", "manager_paused", "consent"):
        client = manager if event == "manager_paused" else owner
        pid = client.get("/api/state").json()["profile"]["id"]
        assert client.post(
            "/api/profile",
            json={
                "profile_id": pid,
                **({"authorized": False} if event == "consent" else {"suspended": True}),
            },
        ).is_success
    if event == "mailbox":
        db.get(autopilot.Mailbox, p.id).revision = "replaced"
        db.commit()
    if event == "edited":
        p.policy_version += 1
        db.commit()
    with pytest.raises(courier.Withdrawn):
        courier._authorize_delivery(p.id, job)
    courier.settle(p.id, job, "withdrawn", now())
    assert not courier.claim(p.id, now() + 600)
    if event in ("anonymous", "revoked", "consent"):
        assert not owner.get("/api/household").json()["mandates"]["outgoing"]
        assert (
            owner.post(
                "/api/autopilot/switch", json=dict(profile_id=p.id, enabled=True)
            ).status_code
            == 409
        )


def test_pending_consent_is_narrow_and_cannot_outlive_profile_edit(offer, adults, db):
    owner, manager, p, proof, _ = adults
    preview = post(owner, "/preview", offer)
    for override in [
        {"manager": "owner"},
        {"agent_name": "Someone Else"},
        {"include_new": True},
        {"jurisdiction": "TN"},
        {"authorize_agent": False},
        {"web_sites": ["intelius"]},
    ]:
        data = (
            offer
            | dict(token=preview["token"], verification=proof, authorize_agent=True)
            | override
        )
        assert owner.post(ROOT, json=data).status_code in (409, 422)
    receipt, _, body = delegate(adults, offer)
    p.policy_version += 1
    db.commit()
    target = {"profile_id": p.id, "mandate_id": receipt["id"]}
    assert manager.post(ROOT + "/review", json=target).status_code == 409
    assert manager.post(ROOT + "/accept", json=body).status_code == 409
    assert not mail.requests(db)


def test_shared_alias_requires_personal_reference_and_exact_recipient(offer, adults, db, server):
    owner, manager, p, _, _ = adults

    def connect(client, address, shared=True):
        pid = client.get("/api/state").json()["profile"]["id"]
        return client.post(
            "/api/autopilot/mailbox",
            json=dict(
                profile_id=pid,
                provider="custom",
                address=address,
                password="app-password",
                imap_host="imap.mail.test",
                smtp_host="smtp.mail.test",
                shared_inbox=shared,
            ),
        )

    alias = "adult+owner@mail.test"
    assert connect(owner, mail.SENDER).status_code == 422
    assert connect(owner, alias).is_success
    assert connect(manager, mail.SENDER, False).status_code == 409
    assert connect(manager, alias).status_code == 409
    assert connect(manager, "adult+manager@mail.test").is_success
    box = db.get(autopilot.Mailbox, p.id, populate_existing=True)
    config = autopilot.mailbox_settings(box)
    assert config["shared_login"] == mail.SENDER
    box.status = "ok"
    db.commit()
    _, _, request = delegate(adults, offer)
    post(manager, "/accept", request)
    assert courier.send_one(p.id)
    msg = message_from_bytes(server.sent[0], policy=policy.default)
    assert alias in msg["From"] and msg["Reply-To"] == alias
    row = mail.requests(db)[0]
    reply = mail.reply(row, "Your request is complete.")
    matched = reply.replace(mail.SENDER.encode(), alias.encode())
    assert courier._alias_matches(matched, config, {row.id})
    for raw in [
        reply,
        matched.replace(b"+owner", b"+manager"),
        matched.replace(b"To: ", b"Cc: wrong@example.test\nTo: "),
        matched.replace(row.id.encode(), b"missing"),
    ]:
        assert not courier._alias_matches(raw, config, {row.id})
    assert not courier._alias_matches(matched, config, set())
    assert not courier.poll(p.id, reader=lambda *_: (42, 3, [reply]))


def test_reminder_cannot_change_agent(offer, adults, db, server):
    owner, manager, p, _, _ = adults
    _, _, request = delegate(adults, offer)
    post(manager, "/accept", request)
    assert courier.send_one(p.id)
    plain = {k: v for k, v in offer.items() if k not in {"agent_name", "manager"}}
    preview = owner.post("/api/autopilot/preview", json=plain).json()
    assert owner.post("/api/autopilot/enable", json=plain | dict(token=preview["token"])).is_success
    assert not courier.claim(p.id, now() + 60 * operations.DAY)


@pytest.mark.parametrize("revoked", [False, True])
def test_agent_name_never_reaches_a_model(offer, adults, db, server, revoked):
    from app import ai
    from app.crypto import seal

    owner, manager, p, _, _ = adults
    receipt, _, request = delegate(adults, offer)
    post(manager, "/accept", request)
    assert courier.send_one(p.id)
    if revoked:
        target = dict(profile_id=p.id, mandate_id=receipt["id"])
        assert owner.post("/api/mandates/revoke", json=target).is_success
    config = ai.AIConfig(
        profile_id=p.id,
        enabled=True,
        provider="gemini",
        model="synthetic",
        cloud_acknowledged=True,
        revision="r1",
        status="ok",
        encrypted=seal({"api_key": "synthetic"}, f"ai:{p.id}:r1"),
    )
    db.add(config)
    db.commit()
    seen = []

    def model(_config, _system, prompt):
        seen.append(prompt)
        return {"category": "acknowledged", "summary": "Received."}

    raw = mail.reply(
        mail.requests(db)[0],
        "Dear Avery Manager, we have your message about Synthetic Resident and will respond.",
        "privacy@primary.test",
    )
    courier.poll(p.id, reader=lambda *_: (42, 3, [raw]), ai_invoker=model)
    assert len(seen) == 1 and "message about" in seen[0]
    for name in ("Avery", "Manager", "Synthetic Resident"):
        assert name not in seen[0]
