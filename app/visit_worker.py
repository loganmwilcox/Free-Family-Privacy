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
        location = response["headers"].get("location")
        if location and not allowed(urljoin(request["url"], location), hosts):
            raise ValueError
        return response
    except (ValueError, OSError):
        return {"deny": True}


def execute(key):
    proof = None
    try:
        with db.Sessions.begin() as session:
            proof, command = visits.claim(session, key)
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
            elif not proof and row and row.state == "queued":
                visits.halt(session, row, "changed")


def loop():
    active = {}
    with ThreadPoolExecutor(max_workers=4) as pool:
        while True:
            try:
                active = {k: v for k, v in active.items() if not v.done()}
                with db.Sessions.begin() as session:
                    visits.recover(session)
                    due = session.execute(
                        select(WebVisit.profile_id, WebVisit.site)
                        .where(WebVisit.state == "queued", WebVisit.until <= db.now())
                        .order_by(WebVisit.until)
                    ).all()
                for key in due:
                    if len(active) >= 4:
                        break
                    if key not in active and key.site not in {k.site for k in active}:
                        active[key] = pool.submit(execute, tuple(key))
            except Exception:
                print('{"event":"web.worker_unavailable"}', flush=True)
            time.sleep(3)


def start():
    threading.Thread(target=loop, daemon=True).start()
