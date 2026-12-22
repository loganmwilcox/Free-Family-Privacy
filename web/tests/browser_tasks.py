"""Check the manual queue on a local synthetic installation, with no outside navigation."""

import argparse
import os
import re
import shutil
from pathlib import Path

from accessibility import AXE, inspect
from playwright.sync_api import expect, sync_playwright


def run(origin, out):
    if not re.fullmatch(r"http://127\.0\.0\.1:[1-9][0-9]{2,4}", origin):
        raise ValueError("Use an isolated loopback demo")
    issues = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path=os.getenv("CHROMIUM_PATH") or shutil.which("chromium"),
            args=["--disable-background-networking"],
        )
        page = browser.new_page(reduced_motion="reduce", service_workers="block")
        page.set_default_timeout(6000)
        assert page.request.get(origin + "/api/session", max_redirects=0).json()["demo"]

        def route(r):
            if r.request.url.startswith(origin + "/"):
                return r.continue_()
            issues.append("External request")
            r.abort()

        page.route("**/*", route)
        page.on("pageerror", lambda _: issues.append("Page error"))
        page.on(
            "console", lambda e: issues.append(e.type) if e.type in ("error", "warning") else None
        )
        page.goto(origin + "/#action-center", wait_until="networkidle")
        expect(page).to_have_title("Action Center · Family Privacy")
        page.evaluate(AXE.read_text())

        def check(name):
            issues.extend(inspect(page, name))
            if out:
                out.mkdir(exist_ok=True, parents=True)
                page.screenshot(path=out / (name + ".png"))

        def click(label):
            page.get_by_role("button", name=label, exact=True).click()

        page.get_by_text("Set up browser tasks", exact=True).press("Enter")
        # The most useful ready work is suggested. Choose the public review for this check.
        page.get_by_label("What to do").select_option("research")
        page.get_by_label("Atlas Search", exact=True).check()
        page.get_by_label("Elm Pages", exact=True).check()
        click("Review session")
        expect(page.get_by_text("Atlas Search · https://atlas.test/search")).to_be_visible()
        check("browser-review")
        page.set_viewport_size({"width": 390, "height": 844})
        page.get_by_label("I approve").check()
        click("Start session")
        click("Start next task")
        page.get_by_label("Task outcome").select_option("human_required")
        click("Save outcome")
        expect(page.get_by_text("Human required", exact=True)).to_be_visible()
        click("Start next task")
        page.get_by_label("Task outcome").select_option("reviewed")
        check("browser-next")
        click("Save outcome")
        click("Revoke session")
        expect(page.get_by_text("Set up browser tasks", exact=True)).to_be_visible()
        assert not page.evaluate(
            "JSON.stringify(localStorage).includes('proof') || sessionStorage.length"
        )
        browser.close()
    assert not issues, issues
    print("Browser queue, two tasks, one handoff, keyboard, desktop and mobile axe passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("origin")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    run(args.origin, args.out)
