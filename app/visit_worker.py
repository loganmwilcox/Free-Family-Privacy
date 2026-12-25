"""Private dispatcher. Networkless Chromium asks for each request over its own pipe."""

import threading
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urljoin

from sqlalchemy import select

from app import db, visits
from app.models import WebVisit
from app.workflows.web import allowed
from tools.worker_socket import RELAY, RENDER, RESOURCE, connect, exchange


def relay(request, hosts):
    try:
        with connect(RELAY, 11002) as sock:
            response = exchange(sock, {"resource": request}, time.monotonic() + 25, RESOURCE)
        if response.get("deny"):
            return response
        location = response["headers"].get("location")
        if location and not allowed(urljoin(request["url"], location), hosts):
            return {"deny": True, "signal": "redirect_outside_scope"}
        return response
    except (ValueError, OSError):
        return {"deny": True, "signal": "relay_failed"}


def reserve(session, key):
    """Serialize starts for a product without holding a slot while another adult waits."""
    visits.ops.lock_work(session)
    row = session.get(WebVisit, key, populate_existing=True)
    at = visits.now()
    if not row or row.state != "queued" or row.until > at:
        return None
    for previous in session.scalars(
        select(WebVisit).where(
            (WebVisit.site == row.product) | WebVisit.site.startswith(row.product + "."),
            (WebVisit.profile_id != row.profile_id) | (WebVisit.site != row.site),
        )
    ):
        row.until = max(row.until, visits.read(previous).get("started", 0) + 10)
    return visits.claim(session, key) if row.until <= at else None


def execute(key):
    proof = None
    try:
        with db.Sessions.begin() as session:
            reserved = reserve(session, key)
            if not reserved:
                return
            proof, command = reserved
        hosts = command["program"]["hosts"]
        with connect(RENDER, 11001) as sock:
            for _ in range(2500):
                msg = exchange(sock, command, time.monotonic() + 70, 1048576)
                if msg["op"] == "network" and not allowed(msg["request"]["url"], hosts):
                    command = {"deny": True}
                    continue
                with db.Sessions.begin() as session:
                    command = visits.handle(session, key, proof, msg)
                if msg["op"] in ("challenge", "adapt") and command.get("wait"):
                    command = {}
                    for _ in range(45):
                        time.sleep(1)
                        with db.Sessions.begin() as session:
                            row, _, _ = visits.current(session, key, proof)
                            data = visits.transient(row)
                            if "reply" in data:
                                command = data["reply"]
                                row.transient = None
                                break
                if msg["op"] == "result":
                    sock.sendall(b"{}\n")
                    return
                if msg["op"] == "network":
                    command = relay(msg["request"], hosts)
    except Exception:
        # A failed renderer cannot supply evidence. Only expire our own attempt.
        with db.Sessions.begin() as session:
            visits.ops.lock_work(session)
            row = session.get(WebVisit, key)
            if row and row.state in visits.BUSY and proof and visits.read(row)["proof"] == proof:
                row.until = 0
                visits.recover(session)
            elif not proof and row and row.state == "queued" and row.until <= db.now():
                visits.halt(session, row, "changed")


def ready(rows, active, limit=4):
    """Reserve one slot per adult on the first pass, oldest deadline first.

    A site is not a shared session. Each claimed visit gets its own isolated
    browser. Cap one adult below pool size so newcomers can make progress.
    """
    from collections import Counter

    occupied = Counter(pid for pid, _ in active)
    pending = []
    for row in rows:
        key = (row.profile_id, row.site)
        if key in active:
            continue
        d = visits.read(row)
        priority = d["deadline"] if d["phase"] == "confirm" else float("inf")
        pending.append((priority, row.until, key))
    selected = []
    for count in range(max(1, limit - 1)):
        for _, _, key in sorted(pending):
            if len(selected) + len(active) >= limit:
                return selected
            if occupied[key[0]] == count and key not in selected:
                selected.append(key)
                occupied[key[0]] += 1
    return selected


def loop(stop=None):
    active = {}
    with ThreadPoolExecutor(max_workers=4) as pool:
        while stop is None or not stop.is_set():
            try:
                active = {k: v for k, v in active.items() if not v.done()}
                with db.Sessions.begin() as session:
                    visits.recover(session)
                    due = ready(
                        session.scalars(
                            select(WebVisit).where(
                                WebVisit.state == "queued", WebVisit.until <= db.now()
                            )
                        ),
                        active,
                    )
                for key in due:
                    active[key] = pool.submit(execute, key)
            except Exception:
                print('{"event":"web.worker_unavailable"}', flush=True)
            time.sleep(3)


def start():
    from app.qualification import inspection_loop

    threading.Thread(target=loop, daemon=True).start()
    threading.Thread(target=inspection_loop, daemon=True).start()
