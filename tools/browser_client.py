"""Reference stdio clients. No application imports, session cookies or database connection.

The trusted operator supplies only the MCP pipes. The fixture client requires a page with
all requests intercepted. The interactive client only displays routes and asks for outcomes.
"""

import json
import re
import sys


class Refused(RuntimeError):
    """The application declined this step. Stop, and leave the reason for the owner."""


class Client:
    def __init__(self, reader, writer, capabilities=("navigate", "report"), *, channel=None):
        self.reader, self.writer = reader, writer
        self.resume = None
        self.number = 0
        self.invoke(
            "initialize",
            {
                "protocolVersion": "2025-11-25",
                "capabilities": {
                    "experimental": {
                        "familyPrivacy": {"capabilities": list(capabilities), "channel": channel}
                    }
                },
                "clientInfo": {"name": "family-privacy-reference", "version": "0.5.0"},
            },
        )
        self.invoke("notifications/initialized", {}, notice=True)
        self.tools = {t["name"] for t in self.invoke("tools/list", {})["tools"]}

    def invoke(self, method, params, notice=False):
        self.number += 1
        request = {"jsonrpc": "2.0", "method": method, "params": params}
        if not notice:
            request["id"] = self.number
        self.writer.write((json.dumps(request) + "\n").encode())
        self.writer.flush()
        if notice:
            return
        raw = self.reader.readline(16385)
        if not raw.endswith(b"\n") or len(raw) > 16384:
            raise RuntimeError("Connection closed")
        reply = json.loads(raw)
        if reply.get("id") != self.number or "error" in reply:
            raise RuntimeError("Task denied. Review in Action Center.")
        return reply["result"]

    def call(self, name, binding=None, **options):
        tool = "browser_" + name
        if tool not in self.tools:
            raise RuntimeError("This client has no such permission")
        args = (
            {}
            if binding is None
            else {k: binding[k] for k in ("task_id", "grant_id", "destination", "proof")}
        )
        reply = self.invoke("tools/call", {"name": tool, "arguments": args | options})
        # A one-time code for the next start. Hold it like the first one.
        self.resume = reply.get("_meta", {}).get("familyPrivacy/resume") or self.resume
        body = json.loads(reply["content"][0]["text"])
        if reply.get("isError"):
            raise Refused(body.get("refused", "Task refused"))
        return body


def review(client, reader, console):
    """An operator reviews public instructions. No browsing or disclosure by the client."""
    for _ in range(8):
        task = client.call("claim")
        if task.get("waiting") or task.get("finished"):
            break
        if task["purpose"] != "research" or task["fields"]:
            client.call("result", task, outcome="unsupported")
            continue
        console.write(
            "Inspect only this public route, without identity details.\n"
            + task["destination"]
            + "\nReviewed, changed, or blocked? [r/c/b] "
        )
        console.flush()
        answer = reader.readline().strip()
        result = {"r": "reviewed", "c": "form_changed", "b": "blocked"}.get(
            answer, "human_required"
        )
        client.call("result", task, outcome=result)


def fixture_batch(client, page):
    """Run only intercepted fictional forms. No content or model can select a tool."""
    counts = {"submitted": 0, "human_required": 0, "fields": 0}
    for _ in range(8):
        task = client.call("claim")
        if task.get("finished") or task.get("waiting"):
            break
        url = task["destination"]
        if not (
            task["synthetic"]
            and task["purpose"] == "removal"
            and task["mode"] == "bounded"
            and re.fullmatch(r"https://[a-z]+\.test/suppress", url)
            and task["fields"] == ["email", "listing_url"]
        ):
            raise RuntimeError("Use a bounded synthetic removal session")
        page.goto(url, wait_until="domcontentloaded")
        if (
            page.url != url
            or page.locator("form").count() != 1
            or page.locator("input").count() != 2
            or page.locator("form[action], iframe, script, textarea, select").count()
            or any(
                page.locator(f'form input[name="{field}"]:not([type])').count() != 1
                for field in task["fields"]
            )
        ):
            client.call("result", task, outcome="human_required")
            counts["human_required"] += 1
            continue
        current = task
        for field in task["fields"]:
            if page.url != url:
                raise RuntimeError("Destination changed")
            current = client.call("field", current, field=field)
            page.locator(f'input[name="{field}"]').fill(current.pop("value"))
            counts["fields"] += 1
        # The adapter checks the original and performs the simulated write exactly once.
        admitted = client.call("admit", current)
        if not admitted.get("admitted"):
            break
        client.call("result", admitted, outcome="submitted")
        counts["submitted"] += 1
    return counts


if __name__ == "__main__":
    # MCP input and output are private pipes. Never echo raw packets to the console.
    with open("/dev/tty", encoding="utf8") as reader:
        review(Client(sys.stdin.buffer, sys.stdout.buffer), reader, sys.stderr)
