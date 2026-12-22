"""Trusted side of reviewed browser work. No database transaction spans browser I/O."""

import time

from fastapi import HTTPException
from sqlalchemy import select

from app import browser_tasks as work
from app import db as database
from app import followups
from app.config import settings
from app.crypto import unseal
from app.models import BrowserGrant
from tools.browser_client import Refused

PAUSE = 10  # Seconds before looking again at a grant with nothing due.


class Dispatcher:
    def __init__(self, *, builtin=None, key=None, child=None):
        work.require(bool(builtin) != bool(key))
        work.require(child is None or builtin)
        self.builtin, self.key, self.child = builtin, key, child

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
                    db,
                    self.key,
                    step,
                    builtin=self.builtin,
                    child=self.child,
                    executor=True,
                    receipt=receipt,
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
    try:
        with database.Sessions.begin() as db:
            followups.record(db, job["task_id"], job["proof"], result)
    except HTTPException as exc:
        # Revocation or lease expiry during browser I/O wins over the late result.
        if exc.status_code != 409:
            raise
        return "discarded"
    return result


class Lane:
    """One adult's grant. Its worker sessions run in order, one step at a time."""

    def __init__(self, gid, children, factory):
        self.gid, self.children, self.factory = gid, list(children), factory
        self.browser, self.state, self.steps = None, None, 0

    @property
    def parked(self):
        return self.state == "waiting_for_owner"

    def step(self):
        """Advance once. False when nothing more can run in this pass."""
        try:
            if not self.browser:
                self.browser = self.factory(Dispatcher(builtin=self.gid, child=self.children[0]))
                self.steps = 0
            self.state = self.browser.advance()
            self.steps += not self.parked
            if self.state not in ("waiting", "finished") and self.steps < 4 * work.SESSION_SIZE:
                return True
        except Exception:
            # Authority ended or the worker failed. No detail is logged. Committed
            # intent stays for lease recovery and never affects another adult's lane.
            self.state = None
        self.close()
        self.children.pop(0)
        return bool(self.children)

    def close(self):
        browser, self.browser = self.browser, None
        if browser:
            browser.close()


def _grants():
    found = {}
    with database.Sessions() as db:
        for grant in db.scalars(select(BrowserGrant).where(BrowserGrant.expires > database.now())):
            meta = unseal(grant.encrypted, work._context(grant))
            if meta["method"] == "builtin":
                found[grant.id] = list(meta.get("children", [None]))
    return found


class Follower:
    """Approved continuations, in one separate browser that is replaced after a failure."""

    def __init__(self, factory):
        self.factory, self.browser = factory, None

    def step(self):
        """One continuation. False when none is due or the worker failed."""
        try:
            self.browser = self.browser or self.factory(None)
            return continuation(self.browser) != "idle"
        except (Refused, BrokenPipeError):
            # Leave the committed intent intact. Recovery will reconcile its lease.
            self.close()
            return False

    def close(self):
        browser, self.browser = self.browser, None
        if browser:
            browser.close()


def cycle(browser_factory):
    """Operator-supplied private worker transport. Never exposed as a dashboard endpoint.

    A supervised form can wait five minutes for its owner. Other adults' lanes and approved
    follow-ups keep running meanwhile. Each grant has at most one open browser.
    """
    if not settings.builtin or settings.demo:
        return
    lanes, again = {}, {}
    follower = Follower(browser_factory)

    def advance(gid):
        if gid in lanes and not lanes[gid].step():
            del lanes[gid]
            again[gid] = time.monotonic() + PAUSE

    try:
        while True:
            for gid, children in _grants().items():
                if gid not in lanes and time.monotonic() >= again.get(gid, 0):
                    lanes[gid] = Lane(gid, children, browser_factory)
            if not lanes:
                break
            for gid in [g for g, lane in lanes.items() if not lane.parked]:
                advance(gid)
                # An allowed form has a short lease. Look at waiting owners after every step.
                for other in [g for g, lane in lanes.items() if lane.parked and g != gid]:
                    advance(other)
            follower.step()
            if lanes and all(lane.parked for lane in lanes.values()):
                time.sleep(3)
                for gid in list(lanes):
                    advance(gid)
        for _ in range(work.SESSION_SIZE):
            if not follower.step():
                break
    finally:
        for lane in lanes.values():
            lane.close()
        follower.close()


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
                        "check_pending",
                        "check_passed",
                        "check_unknown",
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

        try:
            self.process.stdin.close()
        except BrokenPipeError:
            pass
        try:
            self.process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait()
        self.process.stdout.close()


def main():
    from app import auth, cases, identity  # noqa: F401

    settings.validate()
    if not settings.builtin or settings.demo or not work.reviewed.REVIEWED:
        raise SystemExit("No reviewed built-in workflows enabled.")
    while True:
        try:
            cycle(PrivateBrowser)
        except Exception:
            # A database restart must not end the worker. No details are logged.
            print('{"event":"executor.unavailable","retry_seconds":10}', flush=True)
        time.sleep(PAUSE)


if __name__ == "__main__":
    main()
