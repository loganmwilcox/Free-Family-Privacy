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


def test_local_readiness_never_arms_or_reuses_ticket(db, home):
    row, key = home
    code = handoff(db, row, "mcp")["packet"]
    site, secret = code.split(":")
    for _ in range(2):
        assert visit_agent.manage(site, secret, "ready") == "Ready. Field names only."
    db.refresh(row)
    assert row.state == "pairing" and not visits.read(row)["sent"]
    with pytest.raises(HTTPException):
        visit_agent.manage(site, "x" * 43, "revoke")
    pipe = visit_agent.Pipe(site, secret)
    pipe.pair(db)
    db.commit()
    assert row.state == "paired"
    for action in ("revoke", "ready"):
        with pytest.raises(HTTPException):
            visit_agent.manage(site, secret, action)
    db.refresh(row)
    assert row.state == "paired" and not visits.read(row)["sent"]


def test_local_revoke_before_pairing_and_cloud_separation(db, home):
    row, _ = home
    site, secret = handoff(db, row, "cloud_mcp", True)["packet"].split(":")
    for action in ("revoke", "ready"):
        with pytest.raises(HTTPException):
            visit_agent.manage(site, secret, action)
    db.refresh(row)
    assert row.state == "pairing"
    site, secret = handoff(db, row, "mcp", True)["packet"].split(":")
    assert visit_agent.manage(site, secret, "ready") == "Ready. Approved field values shared."
    assert visit_agent.manage(site, secret, "revoke") == "Revoked unused code."
    db.refresh(row)
    assert visits.read(row)["revoked"] and row.state == "stopped"
    with pytest.raises(HTTPException):
        visit_agent.Pipe(site, secret).pair(db)


def test_readiness_protocol_never_prints_ticket(db, home, monkeypatch, capsys):
    import io
    import sys

    code = handoff(db, home[0], "mcp")["packet"]
    monkeypatch.setattr(visit_agent.settings.__class__, "validate", lambda self: None)
    monkeypatch.setattr(sys, "argv", ["app.visit_agent", "ready"])
    for raw in [b"bad\n", b"a" * 128, (code + "\n").encode()]:
        monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO(raw)))
        if raw.startswith(b"intelius:"):
            visit_agent.main()
            assert capsys.readouterr().out.strip() == "Ready. Field names only."
        else:
            with pytest.raises(SystemExit, match="No matching unused local visit"):
                visit_agent.main()


def test_pairing_wizard_forgets_only_local_copy(tmp_path):
    import os
    import shutil
    import subprocess
    from pathlib import Path

    tools = tmp_path / "tools"
    tools.mkdir()
    shell = tools / "agent.sh"
    shutil.copyfile(Path("tools/agent.sh"), shell)
    docker = tmp_path / "docker"
    docker.write_text("""#!/bin/bash
set -eu
[[ "$*" == 'compose exec -T executor python -m app.visit_agent ready' ||
   "$*" == 'compose exec -T executor python -m app.visit_agent revoke' ]]
read -r code
[[ "$code" == intelius:* ]]
echo "local check"
""")
    docker.chmod(0o700)
    code = "intelius:" + secrets.token_urlsafe(32)
    env = dict(os.environ, PATH=str(tmp_path) + os.pathsep + os.environ["PATH"])

    def run(operation, value=""):
        result = subprocess.run(
            ["bash", str(shell), operation],
            capture_output=True,
            text=True,
            input=value + "\n",
            env=env,
        )
        assert code not in result.stdout + result.stderr
        return result.returncode

    local = tmp_path / ".private/agent"
    assert run("pair", code.replace("intelius", "other")) and not local.exists()
    assert run("pair", code) == 0
    assert local.stat().st_mode & 0o077 == 0
    assert run("pair", code) != 0
    assert run("ready") == run("revoke") == 0
    assert run("forget") == 0 and not local.exists()
    assert run("ready") != 0
