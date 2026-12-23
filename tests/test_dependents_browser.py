"""Exercise the built app against the isolated SQLite API, including keyboard + mobile."""

import shutil
from datetime import UTC, datetime
from pathlib import Path

import pytest
from playwright.sync_api import expect, sync_playwright

from app import demo
from app.config import settings
from web.tests.accessibility import AXE, inspect


@pytest.mark.skipif(
    not Path("web/dist/index.html").exists() or not AXE.exists(),
    reason="Build web and install its pinned dependencies for the browser journey",
)
def test_private_review_uses_no_network_or_persistent_client_storage(client, db):
    demo.household(db)
    db.commit()
    issues = []

    def intercept(route):
        request = route.request
        if not request.url.startswith(settings.origin + "/"):
            issues.append("Unexpected external destination")
            return route.abort()
        response = client.request(
            request.method,
            request.url,
            content=request.post_data_buffer,
            headers=request.headers,
            follow_redirects=False,
        )
        route.fulfill(
            status=response.status_code, headers=dict(response.headers), body=response.content
        )

    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path=shutil.which("chromium"), args=["--disable-background-networking"]
        )
        page = browser.new_page(service_workers="block", reduced_motion="reduce")
        page.set_default_timeout(5000)
        page.route("**/*", intercept)
        page.on("pageerror", lambda _: issues.append("Browser error"))
        page.on(
            "console",
            lambda event: (
                issues.append("Browser console " + event.type)
                if event.type in {"error", "warning"}
                else None
            ),
        )
        page.goto(settings.origin + "/#family", wait_until="networkidle")
        page.evaluate(AXE.read_text(encoding="utf-8"))
        expect(page).to_have_url(settings.origin + "/#family")
        expect(page).to_have_title("Family · Family Privacy")
        expect(page.get_by_role("heading", level=1)).to_have_text("Family")

        def button(name):
            return page.get_by_role("button", name=name, exact=True)

        expect(button("Open dependent records")).to_be_visible()
        button("Open dependent records").press("Enter")
        button("Add dependent").click()
        dialog = page.get_by_role("dialog")
        dialog.get_by_label("Local label").select_option("Clover")
        dialog.get_by_label("Your relationship").select_option("parent")
        dialog.get_by_label("Birth year").fill(str(datetime.now(UTC).year - 8))
        assert not dialog.get_by_label("Allow local removal").is_checked()
        assert not dialog.locator("form").evaluate("element => element.checkValidity()")
        dialog.get_by_label("I have verified").check()
        dialog.get_by_label("Allow local removal").check()
        issues.extend(inspect(page, "guardian declaration"))
        button("Enroll locally").click()
        expect(dialog).to_have_count(0)
        page.set_viewport_size({"width": 390, "height": 844})
        button("Record observation").click()
        dialog.get_by_label("Broker").select_option("spokeo")
        dialog.get_by_label("What you observed").select_option("possible")
        button("Save observation").click()
        button("Review concern").press("Enter")
        dialog.get_by_label("Decision").select_option("assess")
        issues.extend(inspect(page, "mobile guardian review"))
        button("Save review").click()
        expect(page.get_by_text("On hold", exact=True)).to_be_visible()
        expect(button("Guardian draft")).to_have_count(0)
        button("Record observation").click()
        dialog.get_by_label("Broker").select_option("spokeo")
        dialog.get_by_label("What you observed").select_option("possible")
        button("Save observation").click()
        button("Review concern").click()
        dialog.get_by_label("Decision").select_option("assess")
        for check in dialog.get_by_role("checkbox").all():
            check.check()
        button("Save review").click()
        button("Guardian draft").click()
        dialog.get_by_label("I confirmed this exact").check()
        button("Prepare guardian draft").click()
        expect(dialog.locator("pre")).to_contain_text("[exact listing URL]")
        expect(dialog.locator("pre")).not_to_contain_text("Clover")
        issues.extend(inspect(page, "mobile guardian draft"))
        dialog.get_by_label("I sent this request").check()
        button("Record manual request").click()
        expect(page.get_by_text("You reported a manual request", exact=False)).to_be_visible()
        button("Hide dependent records").click()
        expect(page.get_by_text("Clover", exact=True)).to_have_count(0)
        button("Open dependent records").click()
        button("Revoke authority").click()
        button("Revoke and erase").click()
        expect(page.get_by_text("No active enrollments.", exact=True)).to_be_visible()
        assert page.evaluate(
            "() => !sessionStorage.length && !JSON.stringify(localStorage).includes('Clover')"
        )
        browser.close()
    assert not issues, issues
