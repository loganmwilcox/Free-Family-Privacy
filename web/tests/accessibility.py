"""Repeatable WCAG 2.1 A/AA, responsive and navigation smoke checks.

Run after npm ci, npm run build, and starting a loopback demo installation.
Usage: .venv/bin/python web/tests/accessibility.py http://127.0.0.1:3100
Requires playwright from requirements-dev and Chromium (or CHROMIUM_PATH).
"""

import argparse
import os
import re
import shutil
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import Page, expect, sync_playwright

AXE = Path(__file__).resolve().parents[1] / "node_modules/axe-core/axe.min.js"
PAGES = (
    "Overview",
    "Autopilot",
    "Family",
    "Exposures",
    "Brokers",
    "Removals",
    "Action Center",
    "Monitoring",
    "Reports",
    "Settings",
)


def inspect(page: Page, context: str) -> list[str]:
    issues = []
    page.evaluate("document.fonts.ready")
    page.wait_for_timeout(180)  # allow CSS color transitions to settle
    clipped = page.evaluate(
        """() => ({
            document: Math.max(0, document.documentElement.scrollWidth - innerWidth),
            controls: [...document.querySelectorAll('button')].filter(
                b => b.clientWidth > 0 && b.scrollWidth > b.clientWidth + 2
            ).map(b => b.tagName + '.' + b.className)
        })"""
    )
    if clipped["document"] or clipped["controls"]:
        issues.append(f"{context} layout overflow {clipped}")
    result = page.evaluate(
        """async () => {
          const r = await axe.run(document, {
            runOnly: {type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]}
          });
          return r.violations.map(v => ({
            id: v.id,
            nodes: v.nodes.slice(0, 3).map(n => [n.target, n.failureSummary])
          }));
        }"""
    )
    issues.extend(f"{context} {violation}" for violation in result)
    return issues


def run(base: str) -> None:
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
        page = browser.new_page(viewport={"width": 1536, "height": 1024})
        page.set_default_timeout(5000)
        issues: list[str] = []

        def guard(route):
            if route.request.url.startswith(base + "/"):
                route.continue_()
            else:
                issues.append("Unexpected external request")
                route.abort()

        page.route("**/*", guard)
        page.on("pageerror", lambda _: issues.append("Uncaught script error"))
        page.on(
            "console",
            lambda event: (
                issues.append("Browser console " + event.type)
                if event.type in {"error", "warning"}
                else None
            ),
        )
        session = page.request.get(base + "/api/session", max_redirects=0)
        if not session.ok or session.json().get("demo") is not True:
            raise ValueError("Run against an isolated synthetic demo")
        page.goto(base + "/", wait_until="networkidle")
        page.evaluate(AXE.read_text(encoding="utf-8"))
        checked = 0
        for width, height, dark in [(1536, 1024, False), (390, 844, True)]:
            page.set_viewport_size({"width": width, "height": height})
            if dark:
                page.get_by_role("button", name="Use dark mode").click()
                expect(page.locator("html")).to_have_attribute("data-theme", "dark")
            for name in PAGES:
                if width < 1001:
                    page.get_by_role("button", name="Open menu").click()
                page.get_by_role("navigation", name="Primary").get_by_role(
                    "button", name=re.compile("^" + name)
                ).click()
                expect(page.get_by_role("heading", level=1)).to_have_text(name)
                expect(page).to_have_title(name + " · Family Privacy")
                expect(page.get_by_role("alert")).to_have_count(0)
                issues.extend(inspect(page, f"{width} {name}"))
                checked += 1
                if name == "Family":
                    page.get_by_role("button", name="Profile controls", exact=True).click()
                    expect(page.get_by_role("dialog")).to_be_visible()
                    issues.extend(inspect(page, f"{width} profile controls"))
                    checked += 1
                    page.keyboard.press("Escape")
                if name == "Brokers":
                    box = page.get_by_role("searchbox")
                    box.fill("Whitepages")
                    page.locator(".row").filter(has_text="Whitepages").first.click()
                    expect(page.get_by_role("dialog")).to_be_visible()
                    issues.extend(inspect(page, f"{width} broker details"))
                    checked += 1
                    page.keyboard.press("Escape")
        browser.close()
        if issues:
            raise AssertionError("\n".join(issues))
        print(f"Passed {checked} rendered views. No automated WCAG 2.1 A/AA violations detected.")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Tests require Python assertions. Disable optimization.")
    parser = argparse.ArgumentParser()
    parser.add_argument("origin")
    run(parser.parse_args().origin.rstrip("/"))
