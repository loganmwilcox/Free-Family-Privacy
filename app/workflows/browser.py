"""Development-only, networkless Playwright adapter for the synthetic form.

This module takes a single scoped task. It does not import the application
database, session, profile vault or any secrets. It is never run by the API.
"""

from dataclasses import dataclass
from urllib.parse import parse_qs

from app.workflows import directory
from app.workflows.recipes import REVIEWED, SITES, revision


@dataclass(frozen=True)
class BrowserResult:
    redacted_png: bytes
    submitted_fields: tuple[str, ...]


def exercise(browser, key: str, destination: str, fields: dict) -> BrowserResult:
    """Verify a reviewed synthetic form, intercept all navigation and redact fields."""
    if key not in SITES or revision(key) != REVIEWED[key]:
        raise directory.ChangedSite
    rule = SITES[key]
    response = directory.form(rule)
    directory.preflight(rule, destination, fields, response)
    context = browser.new_context(
        java_script_enabled=False, service_workers="block", accept_downloads=False, offline=True
    )
    writes, denials = [], []

    def route(binding):
        request = binding.request
        if request.url == destination and request.resource_type == "document":
            if request.method == "GET" and not writes:
                return binding.fulfill(status=200, body=response.content, content_type="text/html")
            if request.method == "POST" and not writes:
                payload = parse_qs(request.post_data or "", strict_parsing=True)
                if payload == {k: [v] for k, v in fields.items()}:
                    writes.append(tuple(sorted(payload)))
                    return binding.fulfill(
                        status=200, body="<h1>Test request received</h1>", content_type="text/html"
                    )
        denials.append(request.method)
        return binding.abort()

    try:
        context.route("**/*", route)
        page = context.new_page()
        page.set_default_timeout(5000)
        page.goto(destination)
        form = page.locator("form")
        if (
            form.count() != 1
            or form.get_attribute("action") != destination
            or form.get_attribute("method") != "post"
            or form.locator("input").count() != len(fields)
        ):
            raise directory.ChangedSite
        for name in rule.required_fields:
            form.get_by_label(name, exact=True).fill(fields[name])
        redacted = form.screenshot(
            mask=[form.locator("input")],
            mask_color="#111827",
            caret="hide",
            animations="disabled",
            type="png",
        )
        form.get_by_role("button", name="Request suppression", exact=True).click()
        page.get_by_role("heading", name="Test request received", exact=True).wait_for()
        if len(writes) != 1 or denials or page.url != destination:
            raise directory.ChangedSite
        return BrowserResult(redacted, writes[0])
    finally:
        context.close()
