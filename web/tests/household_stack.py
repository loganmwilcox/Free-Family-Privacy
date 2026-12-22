"""Exercise both adults through private HTTPS, Nginx, the API and PostgreSQL.

Requires local Docker Compose, a prebuilt image and cached base images. A new
project, RAM-only database, keys, certificate and accounts exist just for this run.
"""

import asyncio
import io
import json
import os
import re
import secrets
import shutil
import socket
import ssl
import subprocess
import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory

import httpx
import pyotp
from enrollment import HOST, ROOT, local_tls

sys.path.insert(0, str(ROOT))
from app.bootstrap import initialize  # noqa: E402

PROVISION = """
import json,sys
from sqlalchemy import select
from app import auth, db, operations
from app.config import settings
settings.validate()
with db.Sessions.begin() as session:
    assert not settings.demo and not any(settings.controls.values())
    assert not operations.installation(session).stopped
    assert session.scalar(select(auth.User)) is None
    for name, password in json.load(sys.stdin).items():
        auth.create_user(session, name, password, admin=name=="test_admin")
"""


async def relay(reader, writer):
    try:
        while block := await reader.read(65536):
            writer.write(block)
            await writer.drain()
    except (ConnectionError, ssl.SSLError):
        pass
    finally:
        writer.close()


def enroll(client, username, password):
    def post(path, body):
        return client.post("/api/" + path, json=body).raise_for_status().json()

    login = post("login", dict(username=username, password=password))
    assert login["mfa_required"] and client.get("/api/state").status_code == 403
    client.headers["X-CSRF-Token"] = login["csrf"]
    secret = post("mfa/start", dict(password=password))["secret"]
    session = post("mfa/enable", dict(otp=pyotp.TOTP(secret).now()))
    assert session["mfa_enabled"] and session["csrf"] != login["csrf"]
    client.headers["X-CSRF-Token"] = session["csrf"]
    initial = client.get("/api/state").raise_for_status().json()
    assert not initial["demo"] and not initial["cases"] and len(initial["profiles"]) == 1
    profile = initial["profile"]
    assert not profile["authorized"] and not profile["vault_loaded"]
    pid = profile["id"]
    values = [dict(kind="email", value=f"{username}@example.test", discover=True)]
    post(
        "profile",
        dict(
            profile_id=pid,
            authorized=True,
            identifiers=values,
            policy_version=profile["policy_version"],
        ),
    )
    return pid, secret


def agent_work(peer, pid, password, secret, command, directory):
    """A connected agent finds a listing and sends one removal through the real container pipe."""
    from tests.formsite import fictional_site
    from tools import privacy_browser as confined

    def post(path, body):
        reply = peer.post("/api/" + path, json=body)
        assert reply.is_success, (path, reply.status_code, reply.json().get("detail"))
        return reply.json()

    def profile():
        return peer.get(f"/api/state?profile_id={pid}&vault=true").json()["profile"]

    facts = dict(
        first_name="Avery",
        last_name="Bennett",
        email="test_peer@example.test",
        city="Testville",
        state="TN",
        birth_year="1985",
    )
    rows = [dict(kind=k, value=v, discover=True) for k, v in facts.items()]
    version = profile()["policy_version"]
    post(
        "profile",
        dict(profile_id=pid, authorized=True, identifiers=rows, policy_version=version),
    )
    code_file, seen = directory / "agent", []

    def session(purpose):
        plan = dict(
            profile_id=pid,
            method="local",
            mode="supervised",
            audience="stack-agent",
            capabilities=[c for c in confined.CAPABILITIES if c != "resume"],
            minutes=10,
            attempts=1,
            targets=[dict(broker_id="fastpeoplesearch", purpose=purpose)],
        )
        plan["token"] = post("browser/preview", plan)["token"]
        time.sleep(31 - time.time() % 30)  # Each code works once.
        proof = dict(password=password, otp=pyotp.TOTP(secret).now())
        code = post("browser/start", plan | dict(acknowledged=True, verification=proof))["token"]
        code_file.write_text(f"stack-agent:{code}\n")
        # The browser keeps its own sandbox here, exactly as an owner would run it.
        return confined.Worker(
            confined.Gateway(code_file, command),
            confined.Gate(site.resolve),
            launch=dict(executable_path=shutil.which("chromium")),
            context=dict(ignore_https_errors=True),
        )

    def call(worker, tool, **args):
        out = io.BytesIO()
        body = dict(jsonrpc="2.0", id=1, method="tools/call")
        body["params"] = dict(name=tool, arguments=args)
        confined.serve(worker, io.BytesIO(json.dumps(body).encode() + b"\n"), out)
        seen.append(out.getvalue().decode())
        return json.loads(json.loads(seen[-1])["result"]["content"][0]["text"])

    def complete(worker, purpose):
        task = call(worker, "next")
        assert task["status"] == "task" and task["purpose"] == purpose, task
        by_label = {c["label"].lower(): c["control"] for c in task["controls"]}
        for field in task["fields"]:
            reply = call(worker, "fill", control=by_label[field], field=field)
            assert reply["status"] == "filled", reply
        return max(by_label.values())  # The button is last.

    with fictional_site(directory) as site:
        site.pages["/"] = (
            "<form action=/find><input name=n aria-label=Name><input name=c aria-label=City>"
            "<input name=s aria-label=State><button>Search</button></form>"
        )
        site.pages["/find"] = '<a href="/avery-bennett">Avery Bennett</a><a href="/lee">Lee</a>'
        worker = session("discovery")
        try:
            button = complete(worker, "discovery")
            found = call(worker, "submit", control=button)
        finally:
            worker.close()
        assert found["outcome"] == "listing_found" and found["possible_listings"] == 1, found
        state = profile()
        shown = [i["id"] for i in state["identifiers"] if i["kind"] not in ("city", "state")]
        post(
            "discovery/confirm",
            dict(
                profile_id=pid,
                broker_id="fastpeoplesearch",
                policy_version=state["policy_version"],
                url="https://fastpeoplesearch.com/avery-bennett",
                shown=shown,
                checked=True,
            ),
        )
        site.pages["/removal"] = (
            "<form method=post><input name=n required aria-label=Name>"
            "<input name=e type=email required aria-label=Email><button>Remove</button></form>"
        )
        site.pages["POST", "/removal"] = "<p>Thank you</p>"
        confined.WAIT = 0  # The approval below answers the first wait.
        worker = session("removal")
        try:
            button = complete(worker, "removal")
            assert call(worker, "submit", control=button)["status"] == "waiting_for_owner"
            assert not site.posts()
            (row,) = peer.get(f"/api/browser?profile_id={pid}").json()["tasks"]
            post("browser/decision", dict(profile_id=pid, task_id=row["id"], decision="allow"))
            sent = call(worker, "submit", control=button)
        finally:
            worker.close()
        assert sent["outcome"] == "submitted" and len(site.posts()) == 1, sent
    transcript = " ".join(seen).casefold()
    assert not [v for k, v in facts.items() if k != "state" and v.casefold() in transcript]
    post("browser/revoke", dict(profile_id=pid))


def exercise(origin, cert, compose, command, directory):
    credentials = {user: secrets.token_urlsafe(32) for user in ("test_admin", "test_peer")}
    compose("exec", "-T", "api", "python", "-c", PROVISION, contents=json.dumps(credentials))
    context = ssl.create_default_context(cafile=cert)

    def client():
        return httpx.Client(
            base_url=origin, headers={"Origin": origin}, verify=context, trust_env=False, timeout=15
        )

    with client() as admin, client() as peer:
        assert admin.get("/healthz").raise_for_status().json()["worker"]
        assert admin.get("/api/session").json() == {"demo": False, "user": None}
        a, _ = enroll(admin, "test_admin", credentials["test_admin"])
        b, secret = enroll(peer, "test_peer", credentials["test_peer"])
        assert a != b
        endpoint = f"/api/state?profile_id={b}&vault=true"
        assert admin.get(endpoint).status_code == 404
        assert peer.get(f"/api/state?profile_id={a}").status_code == 404
        assert "test_peer@example.test" in peer.get(endpoint).text
        grant = dict(profile_id=b, username="test_admin", grant=True)
        peer.post("/api/delegate", json=grant).raise_for_status()
        view = admin.get(endpoint).raise_for_status()
        assert (
            not view.json()["profile"]["vault_loaded"] and "test_peer@example.test" not in view.text
        )
        assert (
            admin.post("/api/profile", json=dict(profile_id=b, suspended=True)).status_code == 404
        )
        assert len(admin.get("/api/household").json()["household"]) == 2
        assert admin.post("/api/report/summary", json={"profile_id": b}).status_code == 404
        assert peer.post("/api/report/summary", json={"profile_id": b, "days": 90}).json()["pdf"]
        peer.post("/api/delegate", json=grant | {"grant": False}).raise_for_status()
        assert b not in admin.get("/api/household").text
        # Wait for a fresh authenticator window. No credentials in command arguments.
        time.sleep(31 - time.time() % 30)
        grant_data = dict(
            profile_id=b, password=credentials["test_peer"], otp=pyotp.TOTP(secret).now()
        )
        token = (
            peer.post("/api/assistant/issue", json=grant_data).raise_for_status().json()["token"]
        )
        requests = [
            {
                "jsonrpc": "2.0",
                "method": "initialize",
                "id": 1,
                "params": {"protocolVersion": "2025-06-18"},
            },
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "method": "tools/list", "id": 2},
            {
                "jsonrpc": "2.0",
                "method": "tools/call",
                "id": 3,
                "params": {"name": "privacy_status", "arguments": {}},
            },
        ]

        def call():
            reply = compose(
                "exec",
                "-T",
                "-e",
                "FP_MCP_TOKEN",
                "api",
                "python",
                "-m",
                "app.assistant",
                contents="".join(json.dumps(r) + "\n" for r in requests),
                token=token,
            )
            assert all(v not in reply for v in (token, a, b, "test_peer", "example.test"))
            return [json.loads(line) for line in reply.splitlines()]

        replies = call()
        assert len(replies[1]["result"]["tools"]) == 7
        assert json.loads(replies[2]["result"]["content"][0]["text"])["total"] == 0
        peer.post("/api/assistant/revoke", json={"profile_id": b}).raise_for_status()
        assert call()[0]["error"]["code"] == -32001
        assert admin.get(endpoint).status_code == 404
        agent_work(peer, b, credentials["test_peer"], secret, command, directory)
        assert admin.get(endpoint).status_code == 404
        peer.post("/api/stop", json={"stopped": True}).raise_for_status()
        assert peer.post("/api/stop", json={"stopped": False}).status_code == 403
        assert admin.get("/api/state").json()["stopped"]
        admin.post("/api/stop", json={"stopped": False}).raise_for_status()
        check = json.loads(compose("exec", "-T", "api", "python", "-m", "app.cli", "check"))
        assert check["household_local_checks_pass"] and check["authorized_and_active"] == 2
        assert check["external_dispatch"] == "off"


async def run(directory: Path):
    if not os.getuid() or os.environ.get("DOCKER_HOST"):
        raise RuntimeError("Use a local Docker engine as a non-root operator")
    tag = os.getenv("FP_TAG", "local")
    if not re.fullmatch(r"[a-zA-Z0-9_.-]{1,100}", tag):
        raise ValueError("Invalid image tag")
    project = "fp-test-household-" + secrets.token_hex(8)
    initialize(directory)
    key, cert, _ = local_tls(directory)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(cert, key)

    async def forward(reader, writer):
        incoming, outgoing = await asyncio.open_connection(HOST, port)
        await asyncio.gather(relay(reader, outgoing), relay(incoming, writer))

    with socket.socket() as sock:
        sock.bind((HOST, 0))
        port = sock.getsockname()[1]
    async with await asyncio.start_server(forward, HOST, 0, ssl=context) as server:
        origin = f"https://{HOST}:{server.sockets[0].getsockname()[1]}"
        override = directory / "test.json"
        mount = dict(type="tmpfs", target="/var/lib/postgresql/data")
        override.write_text(json.dumps({"services": {"db": {"volumes": [mount]}}}))
        env = {k: v for k, v in os.environ.items() if not k.startswith(("FP_", "COMPOSE_"))}
        env.update(
            FP_TAG=tag,
            FP_MCP="true",
            FP_AGENTS="true",
            FP_AGENT_FORMS="true",
            FP_PORT=str(port),
            FP_ORIGIN=origin,
            FP_KEYS=str(directory),
            FP_UID=str(os.getuid()),
            FP_GID=str(os.getgid()),
        )

        docker = ["docker", "--context", "default", "compose", "--env-file", os.devnull]
        docker += ["-p", project, "-f", str(ROOT / "compose.yaml"), "-f", str(override)]
        pipe = [
            "exec",
            "-T",
            "-e",
            "FP_AGENT_TOKEN",
            "-e",
            "FP_AGENT_AUDIENCE",
            "-e",
            "FP_WORKER_CHANNEL",
            "api",
        ]
        pipe += ["python", "-m", "app.agent"]
        # The confined browser starts Docker itself. Values must match the running project.
        os.environ.update({k: v for k, v in env.items() if k.startswith("FP_")})

        def compose(*args, contents="", token=None):
            return subprocess.run(
                [*docker, *args],
                input=contents,
                stdout=subprocess.PIPE,
                text=True,
                env=env if not token else {**env, "FP_MCP_TOKEN": token},
                cwd=ROOT,
                check=True,
                timeout=150,
            ).stdout

        try:
            compose("up", "--no-build", "--pull", "never", "--wait", "-d")
            await asyncio.to_thread(exercise, origin, cert, compose, [*docker, *pipe], directory)
        finally:
            compose("down")
    print(
        "PASS · private HTTPS, two MFA accounts, PostgreSQL owner boundaries, MCP, confined agent browser over Docker, revocation, reports, stop and readiness"
    )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Tests require Python assertions. Disable optimization.")
    with TemporaryDirectory(prefix="fp-stack-test-") as temp:
        asyncio.run(run(Path(temp)))
