"""Count-only profile reports. Neither private strings nor remote content reach the renderer."""

from datetime import UTC, datetime

from sqlalchemy import func, select

from app import operations as ops
from app.config import settings
from app.db import now
from app.models import BrowserWork, Task
from app.workflows.assisted import ADAPTERS


def summary(db, profile, rows, days: int):
    from app.autopilot import counts
    from app.browser_tasks import work_summary
    from app.targets import Target

    at = now()
    start = at - days * ops.DAY

    def within(event):
        return start <= event["at"] <= at

    positive = {"confirmed", "reappeared"}
    first = []
    events = []
    for row in rows:
        first_match = next(
            (
                e
                for e in row["history"]
                if e["event"] in {"matched", "owner_observation"} and e["exposure"] in positive
            ),
            None,
        )
        if first_match and within(first_match):
            first.append(row)
        events.extend(e for e in row["history"] if within(e))
    current = ops.metrics(rows)
    open_tasks = select(Task).filter_by(profile_id=profile.id, completed_at=None)
    due = list(db.scalars(open_tasks.with_only_columns(Task.due_at)))
    targets = [t.contents() for t in db.scalars(select(Target).filter_by(profile_id=profile.id))]
    mail = counts(db, profile.id)
    browser = select(Task, BrowserWork).join(BrowserWork).where(Task.profile_id == profile.id)
    reports = db.execute(browser.where(Task.completed_at.between(start, at)))
    uncertain = db.scalar(
        browser.with_only_columns(func.count())
        .select_from(Task)
        .where(Task.completed_at.is_(None), BrowserWork.state == "uncertain")
    )
    catalog = [b for b in ops.inventory()[1] if b["tier"] != "Synthetic"]
    verified = [r for r in rows if r["verification"] == "verified" and r["exposure"] == "absent"]
    trajectory = ops.trend(rows, days)
    return {
        **current,
        "at": at,
        "days": days,
        "synthetic": settings.demo,
        "first_seen": len(first),
        "additional_findings": sum(e["event"] == "additional_exposure" for e in events),
        "absence_events": sum(e["event"] == "verified_public_absence" for e in events),
        "returns": sum(e["event"] in {"reappeared", "owner_reappeared"} for e in events),
        "unresolved": sum(
            r["exposure"] in positive | {"possible", "unknown"} and r["progress"] != "dismissed"
            for r in rows
        ),
        "high_risk": sum(r["severity"] == "high" and r["progress"] != "dismissed" for r in rows),
        "check_issues": sum(r["health"] in {"failed", "broken", "restricted"} for r in rows),
        "recent_verified": sum(
            r["health"] == "healthy" and (r.get("last_valid_at") or 0) >= at - 30 * ops.DAY
            for r in verified
        ),
        "broker_claims": sum(
            r["response"] in {"suppression_confirmed", "no_record_claimed"} for r in rows
        ),
        "agent_reports": sum(work_summary(t, w)["evidence"] == "agent_report" for t, w in reports),
        "browser_uncertain": uncertain,
        "tasks": len(due),
        "overdue": sum(t is not None and t <= at for t in due),
        "upcoming": sum(t is not None and at < t <= at + 7 * ops.DAY for t in due),
        "mail_pending": mail["waiting"] + mail["queued"],
        "mail_attention": mail["review"],
        "custom_open": sum(
            t["status"] != "closed" and t["category"] != "search_result" for t in targets
        ),
        "index_open": sum(
            t["status"] != "closed" and t["category"] == "search_result" for t in targets
        ),
        "catalog": len(catalog),
        "new_brokers": db.scalar(
            select(func.count())
            .select_from(Task)
            .where(
                Task.profile_id == profile.id, Task.kind == "new_broker", Task.created_at >= start
            )
        ),
        "assisted_guides": len(ADAPTERS),
        "held_guides": sum(r.health in {"changed", "restricted"} for r in ADAPTERS.values()),
        "commissioned": sum(bool(b["tested"]) for b in catalog),
        "trend": trajectory,
    }


def _pdf(objects):
    # Fixed PDF 1.4 objects with byte offsets calculated after ASCII encoding.
    output = bytearray(b"%PDF-1.4\n")
    offsets = []
    for i, obj in enumerate(objects, 1):
        offsets.append(len(output))
        output.extend(f"{i} 0 obj\n{obj}\nendobj\n".encode("ascii"))
    pos = len(output)
    size = len(objects) + 1
    output.extend(f"xref\n0 {size}\n0000000000 65535 f \n".encode())
    for off in offsets:
        output.extend(f"{off:010} 00000 n \n".encode())
    output.extend(f"trailer\n<< /Size {size} /Root 1 0 R >>\nstartxref\n{pos}\n%%EOF\n".encode())
    return bytes(output)


def pdf(s: dict):
    """One page of fixed headings and integers. Never embed evidence or user labels."""
    lines = []
    ink = "0.09 0.18 0.24"
    teal = "0.02 0.36 0.34"

    def label(x, y, text, size=10, bold=False, color=ink):
        safe = str(text).replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        lines.append(f"{color} rg BT /F{2 if bold else 1} {size} Tf {x} {y} Td ({safe}) Tj ET")

    def number(key):
        return int(s[key])

    stamp = datetime.fromtimestamp(number("at"), UTC).strftime("%d %b %Y")
    label(
        44,
        747,
        "FAMILY PRIVACY   /   SYNTHETIC DEMO" if s["synthetic"] else "FAMILY PRIVACY   /   PRIVATE",
        11,
        True,
        teal,
    )
    label(44, 710, "Privacy progress", 26, True)
    label(
        44,
        687,
        f"Last {number('days')} days through {stamp} UTC   /   One profile   /   Retained evidence only",
    )
    lines.append("0.92 0.96 0.95 rg 44 600 524 66 re f")
    for x, key, caption in [
        (56, "active", "Active exposures"),
        (224, "verified", "Verified absent"),
        (406, "tasks", "Open tasks"),
    ]:
        label(x, 632, number(key), 21, True, teal)
        label(x, 614, caption)
    if number("owner_absent"):
        label(
            56,
            588,
            f"Of the active exposures, {number('owner_absent')} were absent in two rounds of owner checks.",
            8,
        )
    label(44, 571, "Active exposures over time", 13, True)
    trend = s["trend"]
    if trend:
        high = max(1, max(int(p["active"]) for p in trend))
        step = 518 / len(trend)
        for i, p in enumerate(trend):
            height = round(48 * int(p["active"]) / high, 2)
            lines.append(
                f"{teal} rg {44 + i * step:.2f} 502 {step * 0.88:.2f} {max(1, height)} re f"
            )
        label(44, 486, f"First retained day   {int(trend[0]['active'])}")
        label(482, 486, f"Latest   {int(trend[-1]['active'])}")
    else:
        label(44, 522, "No retained observations in this period.")
    for x, y, heading, items in [
        (
            44,
            449,
            "Changes this period",
            [
                ("First recorded matches", "first_seen"),
                ("Verified absence events", "absence_events"),
                ("Re-exposure events", "returns"),
                ("New catalog entries", "new_brokers"),
                ("Additional findings", "additional_findings"),
            ],
        ),
        (
            318,
            449,
            "Current coverage",
            [
                ("Tracked cases", "total"),
                ("Verified in the last 30 days", "recent_verified"),
                ("Limited verification", "limited"),
                ("Check issues", "check_issues"),
                ("Broker claims", "broker_claims"),
            ],
        ),
        (
            44,
            318,
            "Requires attention",
            [
                ("Unresolved cases", "unresolved"),
                ("High risk", "high_risk"),
                ("Due or overdue", "overdue"),
                ("Due in the next week", "upcoming"),
                ("Uncertain browser deliveries", "browser_uncertain"),
            ],
        ),
        (
            318,
            318,
            "Open requests and reviews",
            [
                ("Pending case actions", "pending"),
                ("Queued or waiting for mail", "mail_pending"),
                ("Custom sources", "custom_open"),
                ("Search results", "index_open"),
                ("Mail for review", "mail_attention"),
            ],
        ),
    ]:
        label(x, y, heading, 13, True, teal)
        for i, (caption, key) in enumerate(items, 1):
            label(x, y - 21 * i, caption)
            label(x + 205, y - 21 * i, number(key), 11, True)
    label(44, 182, "Broker coverage", 13, True, teal)
    label(
        44,
        161,
        f"{number('catalog')} catalog entries    /    {number('assisted_guides')} local guides    /    {number('held_guides')} restricted or held    /    {number('commissioned')} live-tested adapters",
    )
    label(
        44,
        145,
        f"Agent reports this period   {number('agent_reports')}    /    Unverified statements only",
    )
    label(44, 124, "How to read this report", 12, True)
    label(
        44,
        104,
        "Only repeated independent checks of the original listings and a fresh search verify public absence.",
    )
    label(
        44,
        88,
        "Broker replies and owner checks are separate. Paid, internal and affiliated records remain unknown.",
    )
    label(
        44,
        72,
        "The first retained match may predate this period if older evidence expired. Counts can overlap.",
    )
    label(
        44, 46, "Review high-risk cases and overdue actions in the Action Center.", 10, True, teal
    )
    stream = "\n".join(lines) + "\n"
    return _pdf(
        [
            "<< /Type /Catalog /Pages 2 0 R >>",
            "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R /F2 5 0 R >> >> /Contents 6 0 R >>",
            "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
            "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>",
            f"<< /Length {len(stream)} >>\nstream\n{stream}endstream",
        ]
    )
