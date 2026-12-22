"""Trusted side of reviewed browser work. No database transaction spans browser I/O."""

from fastapi import HTTPException
from sqlalchemy import select

from app import browser_tasks as work
from app import db as database
from app import followups
from app.config import settings
from app.crypto import unseal
from app.models import BrowserGrant
from tools.browser_client import Refused


class Dispatcher:
    def __init__(self, *, builtin=None, key=None):
        work.require(bool(builtin) != bool(key))
        self.builtin, self.key = builtin, key

    def call(self, action, packet=None, *, receipt=None, **kwargs):
        work.require(action in ("claim", "field", "admit", "result"))
        binding = (
            {k: packet[k] for k in ("grant_id", "task_id", "proof", "destination")}
            if packet
            else {}
        )
        step = work.Step(action=action, **binding, **kwargs)
        try:
            with database.Sessions.begin() as db:
                return work.run(
                    db, self.key, step, builtin=self.builtin, executor=True, receipt=receipt
                )
        except HTTPException:
            raise Refused("Authority ended.") from None

    def close(self):
        pass


def continuation(browser, *, parent=None):
    with database.Sessions.begin() as db:
        job = followups.admit(db, parent=parent)
    if not job:
        return "idle"
    result = browser.visit(job)
    with database.Sessions.begin() as db:
        followups.record(db, job["task_id"], job["proof"], result)
    return result


def cycle(browser_factory):
    """Operator-supplied private worker transport. Never exposed as a dashboard endpoint."""
    if not settings.builtin or settings.demo:
        return
    with database.Sessions() as db:
        ids = [
            g.id
            for g in db.scalars(select(BrowserGrant).where(BrowserGrant.expires > database.now()))
            if unseal(g.encrypted, work._context(g))["method"] == "builtin"
        ]
    for gid in ids:
        browser = browser_factory(Dispatcher(builtin=gid))
        try:
            import time

            for _ in range(16):
                state = browser.advance()
                while state == "waiting_for_owner":
                    time.sleep(3)
                    state = browser.advance()
                if state in ("waiting", "finished"):
                    break
        except Refused:
            continue
        finally:
            browser.close()
    browser = browser_factory(None)
    try:
        for _ in range(16):
            if continuation(browser) == "idle":
                break
    finally:
        browser.close()


class PrivateBrowser:
    """Launch our own interpreter over anonymous pipes. Never accept a client-specified command."""

    def __init__(self, dispatcher):
        import os
        import subprocess
        import sys

        self.gateway = dispatcher
        self.process = subprocess.Popen(
            [sys.executable, "-m", *self._entrypoint()],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            env={
                k: v
                for k, v in os.environ.items()
                if k in ("PATH", "LANG", "PLAYWRIGHT_BROWSERS_PATH")
            },
            close_fds=True,
        )

    @staticmethod
    def _entrypoint():
        return ["tools.reviewed_browser"]

    def _exchange(self, request):
        import json
        import select as io
        from time import monotonic

        deadline = monotonic() + 90
        for _ in range(8):
            self.process.stdin.write(json.dumps(request).encode() + b"\n")
            self.process.stdin.flush()
            if not io.select([self.process.stdout], [], [], max(0, deadline - monotonic()))[0]:
                raise Refused("Worker timeout.")
            line = self.process.stdout.readline(65537)
            if not line or len(line) > 65536:
                raise Refused("Worker unavailable.")
            message = json.loads(line)
            if "result" in message:
                result = message["result"]
                work.require(
                    result
                    in {
                        "confirmed",
                        "visible",
                        "absent",
                        "unknown",
                        "submitted",
                        "waiting",
                        "finished",
                        "waiting_for_owner",
                        "delivery_uncertain",
                        *work.EXCEPTIONS,
                    }
                )
                return result
            work.require(self.gateway is not None)
            request = self.gateway.call(message["action"], message["packet"], **message["options"])
        raise Refused("Transition limit.")

    def advance(self):
        return self._exchange("advance")

    def visit(self, job):
        return self._exchange({k: job[k] for k in ("action", "url", "reference", "workflow")})

    def close(self):
        import subprocess

        self.process.stdin.close()
        try:
            self.process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait()
        self.process.stdout.close()


def main():
    import time

    from app import auth, cases, identity  # noqa: F401

    settings.validate()
    if not settings.builtin or settings.demo or not work.reviewed.REVIEWED:
        raise SystemExit("No reviewed built-in workflows enabled.")
    while True:
        cycle(PrivateBrowser)
        time.sleep(10)


if __name__ == "__main__":
    main()
