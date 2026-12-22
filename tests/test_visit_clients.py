"""Each interface consumes one adult's one attempt. No live submissions."""

import json
import secrets

import pytest
from fastapi import HTTPException

from app import auth, visit_agent, visits
from app.db import now
from app.visit_clients import ClientStep, client, issue
from tests import test_web_visits as web

home = web.home


def handoff(db, row, channel, share=False):
    row.state = "armed"
    body = visits.Approval(
        profile_id=row.profile_id,
        site=row.site,
        digest=web.RULE.digest,
        details=web.DETAILS,
        agree=True,
        verification={"password": "fixture"},
        channel=channel,
        provider="Example" if channel.startswith("cloud") else "",
        share_values=share,
    )
    reply = issue(db, row, body)
    db.commit()
    return reply


def operate(db, user, row, ticket, action, **kwargs):
    return client(
        ClientStep(
            profile_id=row.profile_id, site=row.site, ticket=ticket, action=action, **kwargs
        ),
        user,
        db,
    )


def test_cloud_consent_report_and_duplicate(db, home, adult, profile):
    row, key = home
    with pytest.raises(HTTPException):
        handoff(db, row, "cloud")
    response = handoff(db, row, "cloud", True)
    packet = response["packet"]
    assert set(packet) == {
        "fields",
        "steps",
        "start",
        "site",
        "hosts",
        "expires",
        "instructions",
        "success",
        "failure",
        "absent",
    }
    assert packet["fields"] == web.DETAILS and now() < packet["expires"] <= now() + 900
    assert response["ticket"] not in json.dumps(packet) and profile.id not in json.dumps(packet)
    assert web.DETAILS["email"] not in row.encrypted
    with pytest.raises(HTTPException):
        visits.claim(db, key)
    with pytest.raises(HTTPException):
        visits.approve(db, profile, web.RULE, web.DETAILS)
    for user in (auth.create_user(db, "other", secrets.token_urlsafe(24)), adult):
        if user.id != adult.id:
            with pytest.raises(HTTPException):
                operate(db, user, row, response["ticket"], "report", result="accepted")
        else:
            assert (
                operate(db, user, row, response["ticket"], "report", result="accepted")["state"]
                == "reported"
            )
    with pytest.raises(HTTPException):
        operate(db, adult, row, response["ticket"], "report")
    visits.stop(db, pid=profile.id)
    assert row.state == "uncertain" and not web.RULE.qualified()


@pytest.mark.parametrize(
    ("channel", "state"), [("cloud", "uncertain"), ("chrome", "expired"), ("mcp", "expired")]
)
def test_expired_approval(db, home, channel, state):
    row, _ = home
    handoff(db, row, channel, channel == "cloud")
    d = visits.read(row)
    row.until = d["expires"] = now()
    visits.save(row, d)
    visits.recover(db)
    assert row.state == state and visits.read(row)["revoked"]


def test_chrome_site_scope_fence_and_order(db, home, adult):
    row, _ = home
    initial = handoff(db, row, "chrome")["packet"]
    reply = operate(db, adult, row, initial["ticket"], "start")
    assert reply["program"] == web.RULE.model_dump(mode="json")
    assert web.DETAILS["email"] not in json.dumps(reply)
    with pytest.raises(HTTPException):
        operate(db, adult, row, initial["ticket"], "next", index=0)
    with pytest.raises(HTTPException):
        operate(db, adult, row, reply["ticket"], "next", index=2)
    for i, step in enumerate(web.RULE.steps):
        if i:
            with pytest.raises(HTTPException):
                operate(
                    db, adult, row, reply["ticket"], "next", index=i, origin="https://other.test"
                )
        reply = operate(
            db, adult, row, reply["ticket"], "next", index=i, origin="https://" + step.host
        )
        assert reply["fields"] == (web.DETAILS if i == 2 else {})
    assert visits.read(row)["sent"]
    assert (
        operate(db, adult, row, reply["ticket"], "report", result="accepted")["state"] == "reported"
    )


@pytest.mark.parametrize("share", [True, False])
def test_mcp_exchange(db, home, share):
    row, key = home
    packet = handoff(db, row, "mcp", share)["packet"]
    pipe = visit_agent.Pipe(*packet.split(":"))
    pipe.request("initialize", {})
    pipe.active = True
    with pytest.raises(HTTPException):
        visit_agent.Pipe(*packet.split(":")).request("initialize", {})

    def call(tool, **kw):
        return pipe.request("tools/call", dict(name=tool, arguments=kw))["content"]

    with pytest.raises(HTTPException):
        call("advance", url="https://other.test/")
    data = call("advance")
    assert (web.DETAILS["email"] in json.dumps(data)) == share
    assert json.loads(data[0]["text"])["status"] == "queued"
    db.refresh(row)
    visits.claim(db, key)
    visits.live(row, dict(agent_image="fixture", id="first"))
    db.commit()
    assert call("advance")[1]["data"] == "fixture"
    with pytest.raises(HTTPException):
        call("respond", id="stale", point=[0.5, 0.5])
    call("respond", id="first", decline=True)
    db.refresh(row)
    assert visits.transient(row) == {"reply": {}}
    db.commit()
    with pytest.raises(HTTPException):
        call("respond", id="first", point=[0.5, 0.5])
    call("stop")
    with pytest.raises(HTTPException):
        call("advance")


def test_mcp_cannot_supply_a_new_selector(db, home):
    row, key = home
    packet = handoff(db, row, "mcp")["packet"]
    pipe = visit_agent.Pipe(*packet.split(":"))
    pipe.request("initialize", {})
    pipe.active = True
    pipe.request("tools/call", {"name": "advance"})
    proof, _ = visits.claim(db, key)
    for index in range(3):
        visits.handle(db, key, proof, dict(op="step", index=index, url=web.RULE.start))
    with pytest.raises(HTTPException):
        visits.handle(db, key, proof, dict(op="adapt", field="phone"))
    assert visits.handle(db, key, proof, dict(op="adapt", field="email")) == {"wait": True}
    db.commit()
    data = json.loads(pipe.request("tools/call", {"name": "advance"})["content"][0]["text"])
    assert data["label"] == "Email Address" and data["field"] == "email"
    args = dict(id=data["id"], accept=True)
    with pytest.raises(HTTPException):
        pipe.request("tools/call", dict(name="adapt", arguments=args | {"selector": "#other"}))
    pipe.request("tools/call", dict(name="adapt", arguments=args))
    db.refresh(row)
    assert visits.transient(row) == {"reply": {"use_label": True}}


def test_cloud_stdio_is_separate_one_use_and_has_no_credentials(db, home):
    row, key = home
    code = handoff(db, row, "cloud_mcp", True)["packet"]
    with pytest.raises(HTTPException):
        visit_agent.Pipe(*code.split(":")).request("initialize", {})
    pipe = visit_agent.Pipe(*code.split(":"), cloud=True)
    pipe.request("initialize", {})
    pipe.active = True
    assert {x["name"] for x in pipe.request("tools/list", {})["tools"]} == {
        "take_packet",
        "stop",
        "report",
    }

    def call(name, **args):
        return json.loads(
            pipe.request("tools/call", dict(name=name, arguments=args))["content"][0]["text"]
        )

    with pytest.raises(HTTPException):
        call("report", result="accepted")
    packet = call("take_packet")
    assert packet["fields"] == web.DETAILS
    assert not any(k in packet for k in ("id", "password", "ticket", "mailbox", "key", "token"))
    assert key[0] not in json.dumps(packet) and code.split(":")[1] not in json.dumps(packet)
    with pytest.raises(HTTPException):
        call("take_packet")
    with pytest.raises(HTTPException):
        call("report", result="made up")
    assert call("report", result="accepted") == {"state": "reported"}
    with pytest.raises(HTTPException):
        call("report", result="accepted")
