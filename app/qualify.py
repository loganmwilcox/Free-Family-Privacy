"""Run exactly one pre-approved owner visit. Output contains fixed codes only."""

import json
import sys
import time

from sqlalchemy import select

from app import db, visits
from app.config import settings
from app.models import WebVisit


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
        main(sys.argv[1])
    except Exception:
        raise SystemExit("Qualification unavailable. Review the approval and stops.") from None
