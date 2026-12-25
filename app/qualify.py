"""Run exactly one pre-approved owner visit. Output contains fixed codes only."""

import base64
import json
import sys
import time

from sqlalchemy import select

from app import db, visits
from app.config import settings
from app.models import WebVisit


def inspect(site):
    """One public read through the shipped relay, then inert DOM comparison."""
    from app import visit_worker
    from app.workflows.public_forms import inspection
    from tools.worker_socket import RENDER, connect, exchange

    rule = inspection(site)
    with db.Sessions.begin() as session:
        system = visits.ops.lock_work(session)
        visits.require(
            not settings.demo
            and not system.stopped
            and visits.group(site).isdisjoint(json.loads(system.paused))
        )
    response = visit_worker.relay(
        dict(url=rule["start"], method="GET", body="", headers={}), rule["hosts"]
    )
    if response.get("deny"):
        return "unreachable"
    if 300 <= response["status"] < 400:
        return "redirect"
    if (
        response["status"] != 200
        or response["headers"].get("content-type", "").split(";")[0] != "text/html"
    ):
        return "inconclusive"
    html = base64.b64decode(response["body"], validate=True).decode()
    if not 0 < len(html) <= 524288:
        return "inconclusive"
    with connect(RENDER, 11001) as sock:
        msg = exchange(sock, dict(program=rule, html=html), time.monotonic() + 60)
        sock.sendall(b"{}\n")
    visits.require(
        msg["op"] == "result"
        and msg["signal"]
        in {
            "form_observed",
            "form_changed",
            "fields_changed",
            "button_changed",
            "destination_changed",
            "scripts_changed",
        }
    )
    return msg["signal"]


def main(site):
    settings.validate()
    if site not in visits.PROGRAMS:
        raise SystemExit("Blocked: no observed recipe for this site. See docs/brokers/live.md.")
    with db.Sessions.begin() as session:
        visits.ops.lock_work(session)
        rows = session.scalars(
            select(WebVisit).where(WebVisit.site == site, WebVisit.state == "armed")
        ).all()
        if len(rows) != 1:
            raise SystemExit("Exactly one adult must approve this site in Browser tasks first.")
        row = rows[0]
        d = visits.read(row)
        visits.check(session, row, d)
        visits.available(session, row)
        key = (row.profile_id, row.site)
        row.state = "queued"
    for _ in range(1800):
        time.sleep(1)
        with db.Sessions() as session:
            row = session.get(WebVisit, key)
            if not row or visits.read(row)["id"] != d["id"]:
                break
            if row.state not in (*visits.BUSY, "queued", "pending_mail"):
                print(json.dumps(visits.report(row, visits.read(row))))
                return
    raise SystemExit("No final result. Check Browser tasks before any further action.")


if __name__ == "__main__":
    try:
        if len(sys.argv) == 3 and sys.argv[1] == "--inspect":
            settings.validate()
            signal = inspect(sys.argv[2])
            print(json.dumps(dict(site=sys.argv[2], mode="inspection", signal=signal)))
            raise SystemExit(0 if signal == "form_observed" else 1)
        main(sys.argv[1])
    except Exception:
        raise SystemExit("Qualification unavailable. Review the approval and stops.") from None
