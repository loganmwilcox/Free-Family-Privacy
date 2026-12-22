"""Offline inventory of unique guided endpoints and their product-specific gaps."""

from collections import defaultdict

from app import browser_tasks, registry, routes
from app.workflows.assisted import ADAPTERS


def inventory():
    capabilities = defaultdict(set)
    for route in browser_tasks.destinations(inventory=True):
        bid = route["broker_id"]
        if route["purpose"] == "removal":
            capabilities[bid].add("helper")
            if None not in route["needs"]:
                capabilities[bid].add("agent_form")
        else:
            capabilities[bid].add(route["purpose"])
    mail = defaultdict(list)
    for route in routes.book().values():
        for bid in route.brokers:
            mail[bid].append(route.id)
    endpoints = defaultdict(list)
    records = {row["id"]: row for row in registry.load_catalog()}
    represented = set()
    for site in routes.guided():
        for bid in (site["id"], *site["covers"]):
            record = records[bid]
            represented.add(bid)
            steps = sorted(capabilities[bid])
            adapter = ADAPTERS.get(bid)
            if site["covers"]:
                gap = "shared_scope"
                test = "Verify this product and controller independently. Replay an unrelated sibling and a changed listing."
            elif "agent_form" in steps:
                gap = "missing_receipt_workflow"
                test = "Capture exact controls and receipt. Replay an authenticated link, duplicate mail and changed sender."
            elif "helper" in steps:
                gap = "unapproved_fields"
                test = "Review minimum disclosure. Reject extra personal fields before typing."
            elif adapter and adapter.health == "restricted":
                gap = "missing_record_selection"
                test = "Replay a clear search and a real challenge. Recheck authority on return."
            else:
                gap = "missing_adapter"
                test = "Verify product, controller and endpoint. Capture redacted positive, drift and challenge fixtures."
            endpoints[site["url"]].append(
                dict(
                    broker=bid,
                    route_owner=site["id"],
                    steps=steps,
                    evidence_date=record.get("adapter_reviewed_on") or record.get("reviewed_on"),
                    checkpoint=adapter.checkpoint if adapter else None,
                    gap=gap,
                    next_test=test,
                    approved_fallback=None,
                    mail_candidates=sorted(mail[bid]),
                    last_test="controlled browser contract only" if "agent_form" in steps else None,
                    live_qualified=False,
                )
            )
    return dict(
        guided_rows=len(routes.guided()),
        unique_urls=len(endpoints),
        products=len(represented),
        assisted_without_guided=sorted(ADAPTERS.keys() - represented),
        counts={
            s: sum(s in steps for steps in capabilities.values())
            for s in ("research", "discovery", "helper", "agent_form")
        },
        destinations=[
            dict(url=url, products=products) for url, products in sorted(endpoints.items())
        ],
    )
