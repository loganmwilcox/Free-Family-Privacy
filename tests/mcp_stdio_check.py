"""Optional SDK check. Run from the root with the SDK in a separate venv."""

import asyncio
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]


def server():
    # This process uses the project's test dependencies. No credentials,
    # process arguments or inherited database may supply the pairing code.
    import pytest

    sys.path.insert(0, str(ROOT))
    from tests import conftest

    with TemporaryDirectory() as folder, pytest.MonkeyPatch.context() as patch:
        conftest.isolate.__wrapped__(patch)
        from app import agent, visit_agent
        from tests import test_visit_clients

        sessions = conftest.db.__wrapped__(Path(folder), patch)
        try:
            db = next(sessions)
            adult = conftest.adult.__wrapped__(db)
            profile = conftest.profile.__wrapped__(db, adult)
            row, _ = test_visit_clients.home.__wrapped__(db, adult, profile, patch)
            packet = test_visit_clients.handoff(db, row, "mcp")["packet"]
            pipe = visit_agent.Pipe(*packet.split(":"))
            agent._serve(pipe, sys.stdin.buffer, sys.stdout)
        finally:
            sessions.close()


async def client():
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    program = StdioServerParameters(
        command=str(ROOT / ".venv/bin/python"), args=[str(Path(__file__).resolve()), "--fixture"]
    )
    async with stdio_client(program) as (read, write), ClientSession(read, write) as session:
        version = (await session.initialize()).protocolVersion
        assert {t.name for t in (await session.list_tools()).tools} == {
            "pending",
            "advance",
            "respond",
            "adapt",
            "stop",
        }
        for tool, state in [("pending", "paired"), ("advance", "queued"), ("pending", "queued")]:
            result = await session.call_tool(tool, {})
            assert not result.isError
            data = json.loads(result.content[0].text)
            assert data["status"] == state
            if tool == "pending":
                assert "fields" not in data
        result = await session.call_tool("stop", {})
        assert not result.isError and result.content[0].text == "stopped"
        print("Passed", version, "paired, queued, revoked")


if __name__ == "__main__":
    if sys.argv[1:] == ["--fixture"]:
        server()
    elif not sys.argv[1:] and Path.cwd() == ROOT and __debug__:
        asyncio.run(client())
    else:
        raise SystemExit("Use the SDK interpreter from the repository root with no arguments.")
