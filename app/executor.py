"""Trusted side of reviewed browser work. No database transaction spans browser I/O."""

import secrets
import time
from urllib.parse import parse_qsl

from fastapi import HTTPException
from sqlalchemy import select

from app import browser_tasks as work
from app import db as database
from app import followups
from app.config import settings
from app.crypto import unseal
from app.models import BrowserGrant
from tools.browser_client import Refused
from tools.worker_socket import FRAME, RELAY, RENDER, connect, exchange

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

    def recheck(self, packet, method):
        """The renderer may have stalled after the claim or admission was committed."""
        with database.Sessions.begin() as db:
            g, p, meta = work._authorize(db, key=self.key, builtin=self.builtin)
            at = work.now()
            session = work._session(meta, self.child, at)
            work.require(g.id == packet["grant_id"] and packet["task_id"] in session["tasks"])
            t, w = next((t, w) for t, w in work._rows(db, p.id, g.id) if t.id == packet["task_id"])
            d = work._read(t, w)
            work.require(
                w.lease_until > at
                and w.state in ({"admitted"} if method == "POST" else {"leased", "observing"})
                and secrets.compare_digest(work._digest(packet["proof"]), d["proof"])
            )
            # The admitted row itself now blocks competing requests. Exclude only
            # that verified intent, preserving every other cross-channel hold.
            work._current(db, p, meta, d, admitted_task=t.id if method == "POST" else None)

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
    """Unprivileged renderer. Only this dispatcher can request a network effect."""

    def __init__(self, dispatcher):
        self.gateway = dispatcher
        self.job = None
        self.packet = self.pending = self.rule = None
        self.values = {}
        try:
            self.sock = connect(RENDER, 11001)
        except OSError:
            raise Refused("Renderer unavailable.") from None

    def _document(self, method, url, body):
        # No renderer-supplied bytes cross the HTTPS boundary. Consume permission
        # before I/O, even on a timeout, disconnect or malformed response.
        pending, self.pending = self.pending, None
        work.require(pending and pending[:2] == (method, url))
        _, destination, fields = pending
        if fields is not None:
            work.require(
                sorted(parse_qsl(body, keep_blank_values=True, strict_parsing=True))
                == sorted(fields.items())
            )
        else:
            work.require(body == "")
        if self.job:
            with database.Sessions.begin() as db:
                followups.recheck(db, self.job)
        else:
            self.gateway.recheck(self.packet, method)
        return document(destination, fields)

    def _step(self, action, options):
        work.require(self.gateway is not None)
        if action == "claim":
            work.require(not self.packet and not options)
            claim = self.gateway.call("claim")
            if "workflow" in claim:
                self.packet = claim
                self.rule = claim["workflow"]
                self.pending = ("GET", claim.get("check_url", claim["destination"]), None)
            reply = claim
        else:
            work.require(self.packet and not self.pending)
            if action == "field":
                work.require(set(options) == {"field"})
                name = next(
                    c["name"] for c in self.rule["controls"] if c["field"] == options["field"]
                )
                reply = self.gateway.call("field", self.packet, field=options["field"])
                self.values[name] = reply["value"]
                self.packet = reply
            elif action == "admit":
                work.require(not options and self.values)
                reply = self.gateway.call("admit", self.packet)
                self.packet = reply
                if reply.get("admitted"):
                    self.pending = (
                        "POST",
                        self.rule["origin"] + self.rule["submit"],
                        self.values.copy(),
                    )
            else:
                work.require(action == "result" and set(options) == {"outcome", "receipt"})
                reply = self.gateway.call("result", self.packet, **options)
                self.packet = self.rule = None
                self.values.clear()
        return {
            k: v
            for k, v in reply.items()
            if k
            in {
                "destination",
                "workflow",
                "check_url",
                "check_reference",
                "reference",
                "waiting",
                "finished",
                "value",
                "waiting_for_owner",
                "admitted",
                "recorded",
            }
        }

    def _exchange(self, request, statuses):
        deadline = time.monotonic() + 90
        expected = None
        try:
            for _ in range(10):
                message = exchange(self.sock, request, deadline)
                if set(message) == {"result"}:
                    result = message["result"]
                    work.require(result in statuses and self.pending is None)
                    work.require(self.job or result == expected)
                    return result
                work.require(expected is None)
                if set(message) == {"document"}:
                    request = self._document(**message["document"])
                else:
                    work.require(set(message) == {"action", "options"} and self.gateway is not None)
                    request = self._step(message["action"], message["options"])
                    expected = request.get("recorded") or next(
                        (
                            state
                            for state in ("waiting", "waiting_for_owner", "finished")
                            if request.get(state)
                        ),
                        None,
                    )
        except Exception:
            self.close()
            raise Refused("Worker unavailable.") from None
        self.close()
        raise Refused("Transition limit.")

    def advance(self):
        return self._exchange(
            "advance",
            {
                "check_pending",
                "check_passed",
                "check_unknown",
                "submitted",
                "owner_submission_required",
                "waiting",
                "finished",
                "waiting_for_owner",
                "delivery_uncertain",
                *work.EXCEPTIONS,
            },
        )

    def visit(self, job):
        self.job = job
        self.pending = ("GET", job["url"], None)
        result = self._exchange(
            {k: job[k] for k in ("action", "url", "reference", "workflow")},
            {"confirmed", "unknown"}
            if job["action"] == "confirm"
            else {"visible", "absent", "unknown", "blocked"},
        )

        self.job = None
        return result

    def close(self):
        self.job = None
        self.sock.close()
        self.packet = self.rule = self.pending = None
        self.values.clear()


def document(url, fields):
    try:
        with connect(RELAY, 11002) as sock:
            return exchange(sock, dict(url=url, fields=fields), time.monotonic() + 26, FRAME)
    except (ValueError, OSError):
        # An interrupted POST is uncertain. Only an initial GET may retry.
        return {"status": 503, "body": ""}


def main():
    from app import auth, cases, identity  # noqa: F401

    settings.validate()
    if settings.demo:
        raise SystemExit("Live browser unavailable in demo.")
    from app.visit_worker import start

    start()
    if settings.builtin and not work.reviewed.REVIEWED:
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
