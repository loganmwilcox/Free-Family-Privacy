"""Run only against a local demo. Adds audit rows and a rolled-back batch.

Usage: .venv/bin/python web/tests/browser_flows.py http://127.0.0.1:3100
"""

import argparse
import json
import os
import re
import shutil
from urllib.parse import urlsplit

from playwright.sync_api import Page, expect, sync_playwright


def button(page: Page, name: str):
    return page.get_by_role("button", name=name, exact=True)


def navigate(page: Page, name: str):
    page.get_by_role("navigation").get_by_role("button", name=name, exact=True).click()
    expect(page.get_by_role("heading", level=1)).to_have_text(name)


def review_guidance(page: Page):
    # Mail and browser exceptions can legitimately precede the case actions.
    page.locator(".actions .row").filter(
        has_text=re.compile("Process confirmation|Approve removal")
    ).first.click()
    button(page, "Review guidance").click()
    expect(
        page.get_by_text(re.compile("Rule-based guidance|Local model suggestion"))
    ).to_be_visible()
    page.get_by_text("Visibility by channel").click()
    expect(button(page, "Save visibility report")).to_be_visible()
    page.keyboard.press("Escape")


def export_summary(page: Page):
    navigate(page, "Reports")
    button(page, "Export summary").click()
    with page.expect_download() as downloaded:
        button(page, "Download JSON").click()
    summary = json.loads(downloaded.value.path().read_text())
    assert summary["synthetic"] is True
    assert summary["format"] == "family-privacy-summary-v1"
    assert set(summary) == {"format", "generated_at", "synthetic", "current", "snapshots"}
    allowed = {"active", "verified_absent", "limited", "reappeared", "total"}
    assert set(summary["current"]) == allowed
    assert all(type(v) is int for v in summary["current"].values())
    for record in summary["snapshots"]:
        assert set(record) == allowed | {"at"}
        assert all(type(v) is int for v in record.values())


def import_report(page: Page, base: str):
    def claims():
        return page.request.get(base + "/api/state", max_redirects=0).json()["imports"]

    if any(batch["status"] != "rolled_back" for batch in claims()["history"]):
        raise ValueError("Use an isolated demo without active imports")
    button(page, "Import report").click()
    page.locator("input[type=file]").set_input_files(
        {
            "name": "synthetic.csv",
            "mimeType": "text/csv",
            "buffer": (
                b"Broker,Status\nWhitepages,Removed\nSynthetic sample,Exposed\nWhitepages,Removed\n"
            ),
        }
    )
    button(page, "Inspect file").click()
    button(page, "Preview reconciliation").click()
    expect(button(page, "Edit mapping")).to_be_visible()
    page.get_by_role("dialog").get_by_role("button", name="Import report", exact=True).click()
    button(page, "Source").click()
    expect(page.get_by_text("Column mapping")).to_be_visible()
    page.keyboard.press("Escape")
    comparison = claims()["comparison"]
    assert comparison["recognized"] == 1
    assert comparison["missing"] == 1
    assert comparison["verification_gaps"] == 1
    button(page, "Rollback").click()
    button(page, "Roll back").click()
    expect(button(page, "Rollback")).to_have_count(0)
    assert not claims()["claims"]


def delegate_boundaries(page: Page):
    navigate(page, "Family")
    button(page, "Add identifier").click()
    page.get_by_label("Value", exact=True).fill("Alex Test")
    page.keyboard.press("Escape")
    button(page, "My household").click()
    page.get_by_role("button", name=re.compile("Jordan Bennett")).first.click()
    expect(page.get_by_text("Viewing Jordan", exact=False)).to_be_visible()
    navigate(page, "Family")
    expect(button(page, "Add identifier")).to_have_count(0)
    expect(button(page, "Profile controls")).to_have_count(0)
    navigate(page, "Reports")
    expect(button(page, "Export summary")).to_have_count(0)
    expect(button(page, "Import report")).to_have_count(0)
    page.locator(".switcher > button").click()
    page.get_by_role("button", name=re.compile("Avery Bennett")).first.click()
    expect(button(page, "Run scan")).to_be_visible()


def review_request(page: Page):
    navigate(page, "Removals")
    button(page, "Draft request").click()
    dialog = page.get_by_role("dialog")
    dialog.get_by_role("combobox", name="Broker", exact=True).select_option(value="whitepages")
    dialog.get_by_role("combobox", name="Basis", exact=True).select_option(value="TN")
    button(page, "Preview draft").click()
    # Eligibility must be explicitly established before a Tennessee draft is shown.
    expect(dialog.locator("input:invalid").first).to_be_visible()
    dialog.get_by_role("combobox", name="Basis", exact=True).select_option(value="voluntary")
    button(page, "Preview draft").click()
    expect(button(page, "Edit details")).to_be_visible()
    expect(dialog.locator("pre")).to_contain_text("voluntary privacy request")
    expect(button(page, "Track existing request")).to_have_count(0)
    page.keyboard.press("Escape")


def run(base: str):
    parsed = urlsplit(base)
    if (
        parsed.scheme not in {"http", "https"}
        or parsed.hostname not in {"127.0.0.1", "localhost", "::1"}
        or parsed.path
        or parsed.query
        or parsed.fragment
        or parsed.username is not None
    ):
        raise ValueError("Use the loopback demo origin only")
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path=os.environ.get("CHROMIUM_PATH") or shutil.which("chromium"),
            args=["--disable-background-networking"],
        )
        page = browser.new_page(viewport={"width": 1440, "height": 960})
        page.set_default_timeout(7500)
        faults = []

        def guard(route):
            if route.request.url.startswith(base + "/"):
                route.continue_()
            else:
                faults.append("Unexpected external request")
                route.abort()

        page.route("**/*", guard)
        page.on("pageerror", lambda _: faults.append("Uncaught script error"))
        page.on(
            "console",
            lambda event: (
                faults.append("Browser console " + event.type)
                if event.type in {"error", "warning"}
                else None
            ),
        )
        session = page.request.get(base + "/api/session", max_redirects=0)
        if not session.ok or session.json().get("demo") is not True:
            raise ValueError("Run only against an isolated synthetic demo")
        page.goto(base + "/", wait_until="networkidle")
        review_guidance(page)
        export_summary(page)
        import_report(page, base)
        delegate_boundaries(page)
        review_request(page)
        browser.close()
        assert not faults, faults
        print("Passed guidance, export, migration, rollback, delegation and voluntary draft.")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Tests require Python assertions. Disable optimization.")
    parser = argparse.ArgumentParser()
    parser.add_argument("origin")
    run(parser.parse_args().origin.rstrip("/"))
