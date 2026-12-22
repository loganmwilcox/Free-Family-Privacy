"""Open a genuine standalone encrypted draft inside an isolated full app."""

import shutil
from pathlib import Path

import pytest
from playwright.sync_api import expect, sync_playwright

from app import demo
from app.config import settings
from tools.build_planner import build
from web.tests.accessibility import AXE, inspect


@pytest.mark.skipif(
    not Path("web/dist/index.html").exists() or not AXE.exists(),
    reason="Build the web app and install its pinned dependencies first",
)
def test_planner_handoff_stays_in_browser(db, client, tmp_path):
    demo.household(db)
    db.commit()
    public = tmp_path / "planner"
    build(public)
    issues = []
    visits = []
    phrase = "Test phrase for a synthetic draft"
    person = "Avery <strong>Example</strong>"
    address = "planner-canary@example.test"

    def intercept(route):
        req = route.request
        if req.url.startswith("https://planner.test/"):
            name = req.url.removeprefix("https://planner.test/")
            if name in {p.name for p in public.iterdir()}:
                return route.fulfill(path=public / name)
        elif req.url.startswith("https://testserver/"):
            url = req.url.replace("https://testserver", settings.origin, 1)
            visits.append((req.method, url))
            packet = str((req.url, req.headers, req.post_data))
            if any(
                value in packet for value in (phrase, "Avery", address, "planner-canary", ".fpplan")
            ):
                issues.append("Draft data in request")
                return route.abort()
            response = client.request(
                req.method,
                url,
                headers={**req.headers, "origin": settings.origin},
                content=req.post_data_buffer,
                follow_redirects=False,
            )
            return route.fulfill(
                status=response.status_code, headers=dict(response.headers), body=response.content
            )
        issues.append("Unexpected origin")
        return route.abort()

    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=shutil.which("chromium"))
        page = browser.new_page(service_workers="block", viewport={"width": 390, "height": 844})
        page.set_default_timeout(7000)
        page.route("**/*", intercept)
        page.goto("https://planner.test/index.html")
        page.locator("#find").fill("fastpeoplesearch")
        page.locator("#service").select_option(index=1)
        page.locator("#person").fill(person)
        page.locator("#email").fill(address)
        expected = page.locator("#letter").inner_text()
        recipient = page.locator("#address").inner_text()
        page.locator("summary").click()
        page.locator("#password").fill(phrase)
        with page.expect_download() as saved:
            page.locator("#download").click()
        content = saved.value.path().read_bytes()
        assert address.encode() not in content
        page.goto("https://testserver/#brokers", wait_until="networkidle")
        page.get_by_role("button", name="Open offline plan").press("Enter")
        dialog = page.get_by_role("dialog")

        def submit(payload):
            dialog.locator("input[type=file]").set_input_files(
                dict(name="local.fpplan", mimeType="application/octet-stream", buffer=payload)
            )
            dialog.get_by_label("Plan passphrase").fill(phrase)
            dialog.get_by_role("button", name="Preview draft").click()

        visits.clear()
        submit(content[:-1] + bytes([content[-1] ^ 1]))
        expect(dialog.get_by_role("alert")).to_be_visible()
        assert not dialog.get_by_label("Plan passphrase").input_value()
        assert not any("/api/planner" in url for _, url in visits)
        submit(content)
        expect(dialog.locator("pre")).to_have_text(expected)
        expect(dialog.get_by_text(recipient, exact=False)).to_be_visible()
        assert not dialog.locator("pre strong").count()
        assert all(method == "GET" for method, _ in visits)
        assert sum("/api/planner?" in url for _, url in visits) == 1
        assert not any("fastpeoplesearch" in url for _, url in visits)
        page.evaluate(AXE.read_text())
        assert not inspect(page, "Local plan preview")
        dialog.get_by_role("button", name="Open broker record").click()
        expect(dialog.get_by_role("heading", level=2)).to_contain_text("FastPeopleSearch")
        assert address not in page.content()
        assert not page.evaluate(
            "JSON.stringify([localStorage,sessionStorage]).includes('planner-canary')"
        )
        assert not issues and not any(method != "GET" for method, _ in visits)
        browser.close()


def test_planner_and_release_routes_never_read_operator_inventory(monkeypatch):
    from app import planner, registry, routes

    def refuse():
        raise AssertionError("Tried to load operator inventory")

    routes.book.cache_clear()
    routes.guided.cache_clear()
    monkeypatch.setattr(registry, "_catalog", refuse)
    try:
        catalog = planner.projection()
        assert len(catalog["services"]) >= 1110
        assert len(routes.guided()) == 246
    finally:
        routes.book.cache_clear()
        routes.guided.cache_clear()
