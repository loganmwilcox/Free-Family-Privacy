"""A full destructive-to-fixture-only journey. Requires a fresh loopback demo."""

import argparse
import os
import re
import shutil
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


def run(base: str, out: Path | None):
    if not re.fullmatch(r"http://127\.0\.0\.1:[1-9][0-9]{2,4}", base):
        raise ValueError("Local demo only")
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path=os.environ.get("CHROMIUM_PATH") or shutil.which("chromium"),
            args=["--disable-background-networking"],
        )
        page = browser.new_page(
            viewport={"width": 1536, "height": 1024},
            reduced_motion="reduce",
            service_workers="block",
        )
        page.set_default_timeout(8000)
        assert page.request.get(base + "/api/session", max_redirects=0).json() == {
            "demo": True,
            "user": None,
        }
        errors = []

        def route(request):
            if request.request.url.startswith(base + "/"):
                request.continue_()
            else:
                errors.append("Unexpected request")
                request.abort()

        page.route("**/*", route)
        page.on("pageerror", lambda _: errors.append("Uncaught script error"))
        page.on(
            "console", lambda m: errors.append(m.type) if m.type in ("error", "warning") else None
        )
        page.goto(base + "/", wait_until="networkidle")
        expect(page.get_by_role("heading", name="Overview", exact=True)).to_be_visible()
        expect(page).to_have_title("Overview · Family Privacy")

        def state():
            return page.request.get(base + "/api/state", max_redirects=0).json()

        def find_case():
            return next(c for c in state()["cases"] if c["broker_id"] == "demo-atlas")

        def snap(name):
            page.evaluate("document.fonts.ready")
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
            if out:
                out.mkdir(parents=True, exist_ok=True)
                page.screenshot(path=out / (name + ".png"), animations="disabled")

        assert state()["profile"]["synthetic"] and state()["demo"]
        assert find_case()["progress"] == "prepared", "Use a fresh demonstration database"
        with page.expect_response("**/api/scan") as req:
            page.get_by_role("button", name="Run scan").click()
        assert req.value.ok and req.value.json()["scanned"] == 16
        expect(page.get_by_role("button", name="Run scan")).to_be_enabled()
        expect(page.get_by_text("Synthetic scan complete.", exact=True)).to_be_hidden(timeout=7000)
        snap("overview")
        page.get_by_role("button", name="Use dark mode").click()
        page.set_viewport_size({"width": 390, "height": 844})
        snap("mobile-dark")
        page.get_by_role("button", name="Use light mode").click()
        snap("mobile")
        page.set_viewport_size({"width": 1536, "height": 1024})
        page.get_by_role("button", name="Exposures", exact=True).click()
        page.get_by_placeholder("Search by broker").fill("Atlas Search")
        page.get_by_role("button", name=re.compile("Atlas Search")).click()
        modal = page.get_by_role("dialog")
        expect(modal.get_by_text("Review disclosure", exact=True)).to_be_visible()
        initial = find_case()
        assert initial["exposure"] == "confirmed" and initial["score"] >= 70
        assert set(initial["preview"]["fields"]) == {"email", "listing_url"}
        assert initial["preview"]["destination"] == "https://atlas.test/suppress"
        modal.get_by_role("checkbox", name=re.compile("Allow repeat removal")).check()
        expect(modal.get_by_text("1 second", exact=True)).to_be_visible()
        expect(modal.get_by_text("Listing URL", exact=True)).to_be_visible()
        modal.get_by_text("Review disclosure", exact=True).evaluate(
            """node => {
                const dialog = node.closest('dialog');
                const head = dialog.querySelector('.modal-title');
                dialog.scrollTop += node.getBoundingClientRect().top -
                    head.getBoundingClientRect().bottom - 22;
            }"""
        )
        expect(modal.get_by_text(initial["preview"]["destination"], exact=True)).to_be_in_viewport()
        snap("approval")

        def step(button, action, progress):
            with page.expect_response("**/api/cases/*/" + action) as req:
                modal.get_by_role("button", name=button, exact=True).click()
            assert req.value.ok and req.value.json()["progress"] == progress
            expect(modal.get_by_role("button", name="Correspondence", exact=True)).to_be_enabled()
            current = find_case()
            assert current["progress"] == progress
            return current

        step("Approve removal", "approve", "authorized")
        sent = step("Simulate submission", "submit", "submitted")
        assert sent["verification"] == "unverified"
        received = step("Process confirmation", "confirm", "verifying")
        assert received["verification"] == "unverified"
        first = step("Check for absence", "verify", "verifying")
        assert first["verification"] == "first_check"
        page.wait_for_timeout(1200)
        second = step("Check for absence", "verify", "completed")
        assert second["exposure"] == "absent" and second["verification"] == "verified"
        snap("verified")
        reopened = step("Simulate reappearance", "relist", "submitted")
        assert reopened["exposure"] == "reappeared" and reopened["url"] != initial["url"]
        assert reopened["verification"] == "unverified"
        assert sum(e["event"] == "recurring_submission" for e in reopened["history"]) == 1
        modal.evaluate("dialog => dialog.scrollTop = 0")
        snap("reappearance")
        assert not errors, errors
        print(
            "PASS · synthetic match, minimum disclosure, approval, submission, confirmation, two checks, changed URL and one automatic remediation"
        )
        browser.close()


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Tests require Python assertions. Disable optimization.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    run(args.base, args.out)
