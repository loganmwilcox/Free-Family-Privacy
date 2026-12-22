"""Public route book and voluntary template shared with the offline planner."""

from app import autopilot, registry, routes


def projection():
    records = {record["id"]: record for record in registry.bundled_catalog()}
    entries = []
    for route in routes.book().values():
        for bid in route.brokers:
            product = records[bid]
            entries.append(
                dict(
                    id=bid + "." + route.id,
                    product=product["name"],
                    email=route.mailbox,
                    domains=product["domains"],
                    region="Europe" if route.group == "europe" else "Other",
                )
            )
    template = autopilot.letter(
        ["{{product}}"], [dict(kind="name", value="{{full name}}")], "{{email}}"
    )
    return dict(
        snapshot="2026-12-22",
        template=template.replace("{{full name}}", "{{person}}"),
        services=sorted(entries, key=lambda e: e["product"].casefold()),
    )
