"""Offline inventory of unique guided endpoints and their product-specific gaps."""

from collections import defaultdict

from app import browser_tasks, registry, route_review, routes
from app.workflows.assisted import ADAPTERS
from app.workflows.public_forms import FORMS, contract
from app.workflows.web import PROGRAMS


def review(site, bid, matches):
    owner = site["id"]
    group = {owner, *site["covers"]}
    # A related product is a distinct target, even on the same URL.
    compatible = [r for r in matches if r.covers_target(bid, group)]
    observation = route_review.sample(bid) if owner == bid and site["priority"] else None
    rule = PROGRAMS.get(bid)
    return dict(
        sample=observation,
        sample_date=route_review.REVIEWED if observation else None,
        historical_challenge=route_review.HISTORICAL.get(bid),
        conflicting_instructions=bid in route_review.CONFLICTS,
        mail_candidates=sorted(r.id for r in matches),
        scope_candidates={r.id: r.group for r in compatible},
        scope_conflicts={
            r.id: sorted(set(r.brokers) - group) for r in matches if r not in compatible
        },
        mail_action="unproven" if compatible else "no_compatible_contact",
        program=rule.goal if rule else None,
        revision=rule.digest if rule else None,
        active_revision=rule.active() if rule else None,
        inspection=contract(bid),
        live_qualified=bool(rule and rule.qualified()),
        # A catalog cannot tell us which letter and authority the adult approved.
        approved_fallback=None,
    )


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
            mail[bid].append(route)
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
                    next_test=route_review.GAPS.get(bid, test),
                    method=adapter.method if adapter else "guided",
                    last_test=route_review.REPLAYS.get(bid)
                    or ("controlled browser contract only" if "agent_form" in steps else None),
                    **review(site, bid, mail[bid]),
                )
            )
    destinations = []
    for url, products in endpoints.items():
        # A planning estimate, never a measured success probability. Count
        # one assisted visit per product and one extra step where documented.
        actions = sum(
            1
            + int(bool(p["historical_challenge"] or p["sample"] in {"listing_and_email", "login"}))
            for p in products
        )
        destinations.append(
            dict(
                url=url,
                products=products,
                estimated_actions=actions,
                affected_products=len(products),
            )
        )
    destinations.sort(key=lambda r: (-r["estimated_actions"], -r["affected_products"], r["url"]))
    for rank, destination in enumerate(destinations, 1):
        destination["rank"] = rank
    held = [
        dict(
            broker=bid,
            reason=reason,
            next_test=route_review.GAPS.get(bid, "Recheck control and scope."),
            sample=route_review.sample(bid) if bid == "radaris" else None,
        )
        for bid, reason in sorted(registry.HOLDS.items())
    ]
    observations = [p for d in destinations for p in d["products"] if p["sample"]]
    inaccessible = [p for p in observations if p["sample"] in {"network_error", "browser_policy"}]
    return dict(
        guided_rows=len(routes.guided()),
        unique_urls=len(endpoints),
        products=len(represented),
        assisted_without_guided=sorted(ADAPTERS.keys() - represented),
        counts={
            s: sum(s in steps for steps in capabilities.values())
            for s in ("research", "discovery", "helper", "agent_form")
        },
        held=held,
        sample=dict(
            date=route_review.REVIEWED,
            rendered=len(observations) - len(inaccessible),
            inaccessible=len(inaccessible) + sum(bool(p["sample"]) for p in held),
            in_scope=sum(bool(p["scope_candidates"]) for p in inaccessible),
            conflicts=sum(bool(p["scope_conflicts"]) for p in inaccessible),
            no_match=sum(not p["mail_candidates"] for p in inaccessible),
            held=sum(bool(p["sample"]) for p in held),
        ),
        controllers=None,
        v2_operations=len(PROGRAMS),
        inspection_contracts=len(FORMS),
        request_pilots=sum(r.goal == "request" for r in PROGRAMS.values()),
        owner_qualified_revisions=sum(r.qualified() for r in PROGRAMS.values()),
        destinations=destinations,
    )
