"""Run exactly one pre-approved owner visit. Output contains fixed codes only."""

import base64
import json
import sys
import time

from sqlalchemy import select

from app import db, visits
from app.config import settings
from app.models import WebVisit

# These are entry-point checks only. A 200 cannot qualify a form or write.
ENTRY = {
    "idcrawl": "https://www.idcrawl.com/remove-my-information",
    "intelius": "https://suppression.peopleconnect.us/",
    "truepeoplesearch": "https://www.truepeoplesearch.com/removal",
    "beenverified": "https://www.beenverified.com/app/optout/search",
    "familytreenow": "https://www.familytreenow.com/optout",
    "anywho": "https://www.anywho.com/optout/",
}
FORM_SIGNALS = {
    "form_observed",
    "form_changed",
    "fields_changed",
    "button_changed",
    "destination_changed",
    "scripts_changed",
    "verification_changed",
}
NETWORK = {
    "dns_failed",
    "address_denied",
    "connect_failed",
    "tls_failed",
    "certificate_failed",
    "http_failed",
    "relay_failed",
    "redirect_outside_scope",
}
SIGNALS = (
    FORM_SIGNALS
    | NETWORK
    | {
        "unreachable",
        "redirect",
        "access_challenge",
        "rate_limited",
        "refused",
        "missing",
        "inconclusive",
        "page_reached",
        "renderer_failed",
        "review_expired",
        "paused",
        "unavailable",
    }
)


def destinations():
    from app.workflows.public_forms import FORMS

    return {**{k: v["url"] for k, v in FORMS.items()}, **ENTRY}


def inspect(site):
    """One public read through the shipped relay, then inert DOM comparison."""
    from urllib.parse import urlsplit

    from app import visit_worker
    from app.workflows.public_forms import inspection
    from tools.worker_socket import RENDER, connect, exchange

    start = destinations()[site]
    try:
        rule = None if site in ENTRY else inspection(site)
    except (ValueError, StopIteration):
        return "review_expired"
    with db.Sessions.begin() as session:
        system = visits.ops.lock_work(session)
        visits.require(
            not settings.demo
            and not system.stopped
            and visits.group(site).isdisjoint(json.loads(system.paused))
        )
    response = visit_worker.relay(
        dict(url=start, method="GET", body="", headers={}), [urlsplit(start).hostname]
    )
    if response.get("deny"):
        return response["signal"] if response.get("signal") in NETWORK else "unreachable"
    status = response["status"]
    if response.get("challenge"):
        return "access_challenge"
    if 300 <= status < 400:
        return "redirect"
    if status in (404, 410):
        return "missing"
    if status in (401, 403):
        return "refused"
    if status == 429:
        return "rate_limited"
    if (
        status != 200
        or response["headers"].get("content-type", "").split(";")[0].lower() != "text/html"
    ):
        return "inconclusive"
    try:
        html = base64.b64decode(response["body"], validate=True).decode()
    except ValueError:
        return "inconclusive"
    if not 0 < len(html) <= 524288:
        return "inconclusive"
    if not rule:
        return "page_reached"
    try:
        with connect(RENDER, 11001) as sock:
            msg = exchange(sock, dict(program=rule, html=html), time.monotonic() + 60)
            sock.sendall(b"{}\n")
        if msg.get("op") == "result" and msg.get("signal") in FORM_SIGNALS:
            return msg["signal"]
    except (OSError, ValueError):
        pass
    return "renderer_failed"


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
