"""Combined standing plan in a disposable household. No public destinations."""

import json
import socket
import ssl
import time
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app import (
    autopilot,
    backup,
    courier,
    identity,
    routes,
    visit_agent,
    visit_mail,
    visit_worker,
    visits,
)
from app import db as database
from app.crypto import seal, unseal
from app.db import now
from app.workflows.web import Recipe
from tests import test_autopilot as mail
from tests import test_backup as snapshots
from tests import test_recurring_listing as flow
from tests import test_removal_replay as fixture
from tests import test_visit_clients as clients

home, inbox, replay = fixture.home, fixture.inbox, fixture.replay
fresh, keys = snapshots.fresh, snapshots.keys


def test_mixed_plan(db, profile, adult, replay, inbox, tmp_path, monkeypatch):
    site, _, execute = replay

    # The real mail transport, TLS, IMAP and renderer run against fixtures only.
    def connect(self, host, port, timeout):
        assert (host, port) == ("smtp.mail.test", 465)
        sock = socket.create_connection(("127.0.0.1", inbox.ports[port]), timeout)
        return ssl.create_default_context(cafile=str(tmp_path / "mail.pem")).wrap_socket(
            sock, server_hostname=host
        )

    monkeypatch.setattr(courier._TLS, "_get_socket", connect)
    monkeypatch.setattr(autopilot.settings, "email", True)
    monkeypatch.setattr(autopilot, "reauthenticate", lambda *_: None)
    monkeypatch.setattr(type(adult), "mfa_enabled", property(lambda self: True))
    box = db.get(autopilot.Mailbox, profile.id)
    box.encrypted = seal(
        autopilot.mailbox_settings(box) | dict(smtp="smtp.mail.test", port=465),
        f"mailbox:{profile.id}:loop",
    )
    details = flow.PERSON | dict(profile_url=flow.URL)
    identity.save_profile(
        db, adult, profile, {"identifiers": [dict(kind=k, value=v) for k, v in details.items()]}
    )
    db.commit()
    book = {
        bid: routes.Route(bid, "privacy@" + bid + ".test", "filed", (bid,), (bid,), 0, (i + 1,))
        for i, bid in enumerate(("whitepages", "beenverified"))
    }
    monkeypatch.setattr(routes, "book", lambda: book)
    monitored = flow.recipe()
    assisted = fixture.recipe(c=None).model_copy(update={"start": fixture.ORIGIN + "/check"})
    changed = fixture.recipe("usphonebook", None).model_copy(
        update={"start": fixture.ORIGIN + "/changed"}
    )
    rules = (monitored, assisted, changed)
    for rule in rules:
        monkeypatch.setitem(visits.PROGRAMS, rule.site, rule)
    monkeypatch.setattr(Recipe, "qualified", lambda r: r in rules)
    plan = autopilot.Plan(
        **mail.body(profile, ("name",), web_sites=[r.site for r in rules], warmup=False)
    )
    preview = autopilot.preview(plan, adult, db)
    assert preview["web"][monitored.site]["monitor"]["discover"]
    approval = autopilot.Approve.model_construct(
        **plan.model_dump(),
        token=preview["token"],
        verification=autopilot.Credentials.model_construct(),
    )
    autopilot.enable(approval, adult, db)
    db.commit()
    main, challenge, blocked = [db.get(visits.WebVisit, (profile.id, r.site)) for r in rules]
    site.pages.update(
        {
            "/changed": "<form>By submitting you agree to new terms.<input name=contact></form>",
            "/start": flow.START,
            "/find": flow.HEADING + flow.RECORD + flow.FORM,
            "/verify": f"""<output>{flow.URL}</output><form method=post action=/finish>
                        <input name=record><button>Finish removal</button></form>""",
            ("POST", "/finish"): f"<main>{fixture.CONFIRM.success}</main>",
            ("POST", "/send"): f"<main>{fixture.RECEIPT}</main>",
            "/check": """<div id=check style="position:fixed;left:0;top:0;height:80px;width:80px"
                        onclick="document.querySelector('#passed').hidden=false">Check</div>
                   <div style="height:100px"></div><div id=passed hidden>Verified</div>"""
            + flow.FORM,
        }
    )
    assert execute(blocked) == "changed"
    assert execute(main) == "pending_mail"
    assert visit_mail.poll(profile.id) == 1
    db.commit()
    with ThreadPoolExecutor(1) as pool:
        pending = pool.submit(visit_worker.execute, (profile.id, challenge.site))
        for _ in range(150):
            db.refresh(challenge)
            if challenge.state == "waiting":
                break
            db.commit()
            time.sleep(0.2)
        assert challenge.state == "waiting"
        d = visits.read(challenge)
        assert d["task"] and not d.get("interventions")
        db.commit()
        for _ in book:
            mail.ready(db, profile.id)
            assert courier.send_one(profile.id)
        assert len(inbox.sent) == 2
        first, last = mail.requests(db, state="sent")
        for row, body in [
            (last, "We received your request. Ticket #FY-411."),
            (first, "Your listing has been suppressed."),
        ]:
            sender = book[row.route_id].mailbox
            raw = mail.reply(
                row,
                body,
                sender=sender,
                extra="Authentication-Results: mx.mail.test; dmarc=pass header.from="
                + sender.split("@")[1]
                + "\n",
            )
            inbox.receive(raw.replace(mail.SENDER.encode(), fixture.EMAIL.encode()))
        assert courier.poll(profile.id) == 2
        db.refresh(first)
        db.refresh(last)
        assert first.state == "done" and last.state == "acknowledged"
        assert unseal(last.encrypted, last.context)["reply"]["ticket"] == "FY-411"
        assert not pending.done()
        start = time.monotonic()
        visits.interact(
            visits.Interaction(
                profile_id=profile.id, site=challenge.site, attempt=d["id"], x=25, y=25
            ),
            adult,
            db,
        )
        db.commit()
        elapsed = time.monotonic() - start
        pending.result(timeout=50)
    db.refresh(challenge)
    assert challenge.state == "submitted"
    assert visits.read(challenge)["interventions"] == 1 and not visits.read(challenge).get("task")
    db.refresh(main)
    main.until = 0
    db.commit()
    inbox.receive(fixture.message())
    assert visit_mail.poll(profile.id) == 1
    db.refresh(main)
    assert execute(main) == "verification_pending"
    site.pages["/person/river-fixture"] = flow.GONE
    site.pages["/find"] = flow.HEADING + flow.EMPTY
    for _ in range(6):
        monkeypatch.setattr(visits, "now", lambda t=main.until: t)
        visits.recover(db)
        db.commit()
        execute(main)
    db.refresh(blocked)
    assert blocked.state == "changed" and visits.read(blocked)["task"]
    assert main.state == "verified_absent"
    assert len(site.posts()) == 3
    print(
        json.dumps(
            dict(
                selected=5,
                requests=len(inbox.sent) + sum(p[2] == "/send" for p in site.posts()),
                confirmations=sum(p[2] == "/finish" for p in site.posts()),
                claims=int(first.state == "done"),
                verified=visits.read(main)["verified"],
                interventions=visits.read(challenge)["interventions"],
                scripted_input_seconds=round(elapsed, 4),
                exceptions=int(bool(visits.read(blocked)["task"])),
            )
        )
    )


def test_mail_interruption_does_not_strand_other_visit(db, replay, inbox, monkeypatch):
    _, approve, _ = replay
    first = fixture.pending(db, fixture.recipe(), approve)
    other = fixture.recipe(
        "usphonebook",
        fixture.CONFIRM.model_copy(
            update={
                "sender": "another.test",
                "sender_address": "support@another.test",
                "subject": "Other opt-out",
            }
        ),
    )
    second = fixture.pending(db, other, approve)
    first.until = second.until = 0
    d = visits.read(first)
    d["deadline"] -= 20
    visits.save(first, d)
    db.commit()
    original = courier._imap
    calls = []

    def flaky(config):
        calls.append(1)
        if len(calls) == 1:
            raise OSError
        return original(config)

    monkeypatch.setattr(courier, "_imap", flaky)
    inbox.receive(
        fixture.message(subject="Other opt-out", sender="support@another.test").replace(
            b"header.from=notices.example.test", b"header.from=another.test"
        )
    )
    assert visit_mail.poll(first.profile_id) == 2
    db.refresh(first)
    db.refresh(second)
    assert first.state == "pending_mail" and second.state == "queued"
    first.until = 0
    db.commit()
    inbox.receive(fixture.message(link=fixture.LINK + "other"))
    visit_mail.poll(first.profile_id)
    db.refresh(first)
    assert first.state == "queued"


def test_pending_is_pair_scoped_read_only(db, home):
    row, _ = home
    packet = clients.handoff(db, row, "mcp")["packet"]
    pipe = visit_agent.Pipe(*packet.split(":"))
    pipe.request("initialize", {})
    pipe.active = True

    def pending():
        return json.loads(pipe.request("tools/call", {"name": "pending"})["content"][0]["text"])

    assert pending()["next_action"] == "advance"
    assert "fields" not in pending()
    db.refresh(row)
    assert row.state == "paired"
    db.commit()
    pipe.request("tools/call", {"name": "advance"})
    assert pending()["status"] == "queued"
    pipe.request("tools/call", {"name": "stop"})
    with pytest.raises(HTTPException):
        pending()


def test_reconcile_closes_only_this_task_without_releasing_hold(db, home, adult):
    row, key = home
    data = visits.read(row)
    data["sent"] = True
    visits.save(row, data)
    visits.halt(db, row)
    task = visits.read(row)["task"]
    db.flush()
    args = dict(profile_id=row.profile_id, site=row.site, received=True)
    with pytest.raises(HTTPException):
        visits.receipt(visits.Receipt(**args, attempt="stale"), adult, db)
    receipt = visits.Receipt(**args, attempt=data["id"])
    visits.receipt(receipt, adult, db)
    db.flush()
    visits.stop(db)
    assert row.state == "owner_reported" and db.get(visits.Task, task).completed_at
    assert row.site in visits.ops.delivery_holds(db, row.profile_id)
    assert not visits.read(row).get("verified") and visits.read(row)["revoked"]
    with pytest.raises(HTTPException):
        visits.receipt(receipt, adult, db)
    with pytest.raises(HTTPException):
        visits.claim(db, key)


def test_competing_worker_and_site_spacing(db, home, adult):
    from sqlalchemy import select

    from app import auth

    row, key = home
    second = auth.create_user(db, "separate-owner", "test-only-very-long-password")
    db.flush()
    other = db.scalar(select(identity.Profile).where(identity.Profile.owner_id == second.id))
    other_row = visits.WebVisit(profile_id=other.id, site=row.site, until=0, state="queued")
    visits.save(other_row, {"started": now()})
    db.add(other_row)
    db.flush()
    assert visit_worker.reserve(db, key) is None
    assert row.until > now() and row.state == "queued"
    visits.save(other_row, {"started": now() - 11})
    row.until = now()
    db.flush()
    assert visit_worker.reserve(db, key)
    assert visit_worker.reserve(db, key) is None
    assert row.state == "running"


@pytest.mark.parametrize("phase", ["confirm", "direct", "repeat", "reconciled"])
def test_restored_episode_never_dispatches(db, home, fresh, keys, tmp_path, phase):
    row, key = home
    d = visits.read(row)
    row.state = "queued"
    d.update(phase=phase, sent=phase == "confirm", episodes=1)
    if phase == "reconciled":
        row.state = "owner_reported"
        d["revoked"] = True
    visits.save(row, d)
    visits.live(row, {"link": "123456"})
    row.storage = seal({"cookies": []}, row.context + ":storage:" + d["id"])
    db.commit()
    archive = tmp_path / "episode.fpb"
    with database.Sessions.begin() as source:
        backup.snapshot(source, archive)
    with fresh.begin() as restored:
        backup.restore(restored, archive)
    with fresh.begin() as restored:
        visits.recover(restored)
        current = restored.get(visits.WebVisit, key)
        assert current.transient is current.storage is None
        assert visits.read(current)["revoked"]
        assert current.state == ("owner_reported" if phase == "reconciled" else "uncertain")
        assert current.site in visits.ops.delivery_holds(restored, current.profile_id)
        with pytest.raises(HTTPException):
            visits.claim(restored, key)


def test_ticket_and_conflicts(db, home, profile):
    from app.autopilot import Outreach
    from app.db import uid

    row = Outreach(
        id=uid(), profile_id=profile.id, route_id="fixture", state="sent", cycle=1, due_at=now()
    )
    row.encrypted = seal({"brokers": ["whitepages"]}, row.context)
    db.add(row)
    db.flush()
    at = now()
    autopilot.note_reply(
        db, row, "needs_you", "example.test", at, ticket="AA-122", expires_at=at + 100
    )
    autopilot.note_reply(db, row, "acknowledged", "example.test", at + 1)
    assert unseal(row.encrypted, row.context)["reply"]["expires_at"] == at + 100
    autopilot.note_reply(db, row, "done", "example.test", at + 2, ticket="BB-122")
    assert row.state == "needs_you"
    result = courier.inspect_reply(
        mail.reply(
            SimpleNamespace(id=row.id),
            "Ticket #AA-122. Case #XYZ-123. We have removed your information.",
        )
    )
    assert result["category"] == "needs_you"
