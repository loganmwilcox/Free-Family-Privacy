"""Exercise two local parsers, accessibility and repeat imports on a disposable demo."""

import argparse
import os
import re
import shutil

from accessibility import AXE, inspect
from browser_flows import button
from playwright.sync_api import expect, sync_playwright


def run(origin):
    if not re.fullmatch(r"http://127\.0\.0\.1:[1-9][0-9]{2,4}", origin):
        raise ValueError("Use a loopback demo only")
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
            if not route.request.url.startswith(origin + "/"):
                issues.append("Off-site request")
                return route.abort()
            route.continue_()

        def state():
            return page.request.get(origin + "/api/state", max_redirects=0).json()

        page.route("**/*", guard)
        page.on("pageerror", lambda _: issues.append("Browser error"))
        page.goto(origin + "/", wait_until="networkidle")
        page.evaluate(AXE.read_text(encoding="utf-8"))
        assert state()["profile"]["synthetic"]
        button(page, "Check a broker").click()
        page.get_by_placeholder("Search name, domain or parent").fill("whitepages.com")
        page.get_by_role("button", name=re.compile("^Whitepages ")).first.click()
        dialog = page.get_by_role("dialog")
        dialog.get_by_text("Discovery and rechecks", exact=True).press("Enter")
        dialog.get_by_text("Compare a saved listing file", exact=True).press("Enter")
        control = dialog.get_by_label("Saved listings up to 64 KB")
        submit = button(dialog, "Compare listings")
        consent = dialog.get_by_label("I have permission to compare", exact=False)
        item = {
            "name": "fixture.csv",
            "mimeType": "text/csv",
            "buffer": b"name,email,birth_year,url\n"
            b"Avery Bennett,avery@example.test,1985,https://whitepages.com/sample/fictional\n",
        }
        control.set_input_files(item)
        expect(submit).to_be_disabled()
        issues.extend(inspect(page, "Desktop import"))
        consent.check()
        with page.expect_response("**/api/discovery/import") as request:
            submit.press("Enter")
        assert request.value.ok and request.value.json()["outcome"] == "candidate"
        expect(dialog.get_by_text("Matching details found.", exact=False)).to_be_visible()
        expect(dialog.get_by_text("https://whitepages.com/sample/fictional")).to_be_visible()
        expect(dialog.get_by_text("avery@example.test")).to_have_count(0)
        expect(consent).not_to_be_checked()
        page.set_viewport_size({"width": 375, "height": 812})
        issues.extend(inspect(page, "Mobile result"))
        control.set_input_files(
            {
                "name": "list.jsonld",
                "mimeType": "application/ld+json",
                "buffer": b'{"@context":"https://schema.org","@type":"ItemList",'
                b'"numberOfItems":0,"itemListElement":[]}',
            }
        )
        expect(submit).to_be_disabled()
        consent.check()
        submit.click()
        expect(dialog.get_by_text("The file lists no results.", exact=False)).to_be_visible()
        view = state()
        row = next(c for c in view["cases"] if c["broker_id"] == "whitepages")
        assert row["verification"] == "limited" and not row["owner_absent"] and not row["urls"]
        assert (
            len([t for t in view["tasks"] if t["case_id"] == row["id"] and t["status"] == "open"])
            == 1
        )
        browser.close()
    assert not issues, issues
    print(
        "Passed local CSV, empty JSON-LD, owner consent, review deduplication and two axe checks."
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("origin")
    run(parser.parse_args().origin)
