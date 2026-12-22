"""Local synthetic discovery, action, index tracking and PDF checks with keyboard and axe."""

import argparse
import base64
import os
import re
import shutil
from pathlib import Path

from accessibility import AXE, inspect
from browser_flows import button, navigate
from playwright.sync_api import expect, sync_playwright
from pypdf import PdfReader


def run(origin: str, out: Path | None):
    if not re.fullmatch(r"http://127\.0\.0\.1:[1-9][0-9]{2,4}", origin):
        raise ValueError("Loopback demo only")
    issues = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path=os.getenv("CHROMIUM_PATH") or shutil.which("chromium"),
            args=["--disable-background-networking"],
        )
        page = browser.new_page(reduced_motion="reduce", service_workers="block")
        page.set_default_timeout(7500)
        assert page.request.get(origin + "/api/session", max_redirects=0).json()["demo"]

        def guard(route):
            if route.request.url.startswith(origin + "/"):
                route.continue_()
            else:
                issues.append("Off-site request")
                route.abort()

        def state():
            return page.request.get(origin + "/api/state", max_redirects=0).json()

        def snapshot(name):
            issues.extend(inspect(page, name))
            if out:
                out.mkdir(parents=True, exist_ok=True)
                page.screenshot(path=out / (name + ".png"))

        page.route("**/*", guard)
        page.on("pageerror", lambda _: issues.append("Browser error"))
        page.set_viewport_size({"width": 1440, "height": 980})
        page.goto(origin + "/", wait_until="networkidle")
        page.evaluate(AXE.read_text(encoding="utf-8"))
        assert state()["profile"]["synthetic"]
        snapshot("operations")
        button(page, "Check a broker").press("Enter")
        page.get_by_placeholder("Search name, domain or parent").fill("spokeo.com")
        page.get_by_role("button", name=re.compile("^Spokeo ")).first.click()
        dialog = page.get_by_role("dialog")
        dialog.get_by_text("Discovery and rechecks", exact=True).press("Enter")
        dialog.get_by_label("Location combinations").select_option("state")
        assert not dialog.get_by_label("Include phone numbers").is_checked()
        button(dialog, "Preview private search terms").press("Enter")
        expect(button(dialog, "Hide terms")).to_be_visible()
        button(dialog, "Hide terms").click()
        dialog.get_by_label("Review frequency").select_option("monthly")
        with page.expect_response("**/api/discovery/watch") as response:
            button(dialog, "Save schedule").click()
        assert response.value.ok
        page.set_viewport_size({"width": 390, "height": 844})
        dialog.get_by_label("Check result").select_option("explicit_empty")
        assert not dialog.locator('input[name="complete"]').evaluate("e => e.checkValidity()")
        dialog.get_by_label("Check result").select_option("captcha")
        button(dialog, "Save check").scroll_into_view_if_needed()
        snapshot("assisted")
        with page.expect_response("**/api/discovery/check") as response:
            button(dialog, "Save check").click()
        assert response.value.ok and response.value.json()["outcome"] == "inaccessible"
        assert any(
            t["kind"] == "check_review" and t["broker_id"] == "spokeo" for t in state()["tasks"]
        )
        expect(button(dialog, "Close")).to_be_enabled()
        page.keyboard.press("Escape")
        expect(dialog).to_have_count(0)
        # A synthetic image generated inside Chromium. No local or broker image is read.
        page.get_by_role("button", name=re.compile("^Spokeo ")).first.click()
        button(dialog, "View case").click()
        active = page.get_by_role("dialog").last
        active.get_by_text("Private screenshots", exact=True).press("Enter")
        pixel = page.evaluate("""() => {
            const c = document.createElement("canvas");
            c.width = 12; c.height = 12;
            return c.toDataURL().split(",")[1];
        }""")
        active.locator('input[name="crop"]').set_input_files(
            {"name": "fixture.png", "mimeType": "image/png", "buffer": base64.b64decode(pixel)}
        )
        active.get_by_label(
            "I have permission and removed all identifying details.", exact=True
        ).check()
        button(active, "Save redacted screenshot").click()
        button(active, "View screenshot").click()
        expect(active.get_by_role("img", name=re.compile("owner-redacted"))).to_be_visible()
        assert active.locator("img.private-crop").evaluate("e=>e.complete && e.naturalWidth===12")
        button(active, "Delete screenshot").click()
        button(page, "Delete").click()
        expect(button(active, "Save redacted screenshot")).to_be_visible()
        button(active, "Close").click()
        expect(dialog).to_have_count(1)
        button(dialog, "Close").click()
        button(page, "Track search result").click()
        for engine in ("Bing", "DuckDuckGo", "Yahoo", "Google"):
            dialog.get_by_label("Search engine").select_option(label=engine)
        dialog.get_by_label("Public source URL").fill(
            f"https://example.test/fictional-result-{len(state()['targets'])}"
        )
        snapshot("search")
        button(dialog, "Save for review").click()
        expect(dialog).to_have_count(0)
        page.get_by_role("button", name=re.compile("^Google Search result", re.I)).first.click()
        dialog.get_by_text("Log a visibility check").press("Enter")
        dialog.get_by_label("Surface checked").select_option("index")
        dialog.get_by_label("What you observed").select_option("not_observed")
        with page.expect_response("**/check") as observation:
            button(dialog, "Record check").click()
        assert observation.value.ok
        expect(button(dialog, "Close")).to_be_enabled()
        page.keyboard.press("Escape")
        expect(dialog).to_have_count(0)
        button(page, "Open menu").click()
        navigate(page, "Overview")
        snapshot("mobile")
        button(page, "Review progress").click()
        page.get_by_label("Summary period").select_option("90")
        button(page, "Generate report").click()
        expect(button(page, "Download PDF")).to_be_visible()
        snapshot("report")
        button(page, "Download PDF").click()
        with page.expect_download() as download:
            button(dialog, "Save PDF").click()
        pdf = download.value
        assert pdf.suggested_filename == "privacy-progress-90-days.pdf"
        text = PdfReader(pdf.path()).pages[0].extract_text()
        assert (
            "90" in text and "example.test" not in text and state()["profile"]["name"] not in text
        )
        if out:
            pdf.save_as(out / "progress.pdf")
        page.get_by_label("Summary period").select_option("30")
        expect(button(page, "Download PDF")).to_have_count(0)
        browser.close()
    assert not issues, issues
    print(
        "Passed assisted check, evidence round trip, review queue, engine guidance, report download and five axe views."
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("origin")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    run(args.origin, args.out)
