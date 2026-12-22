"""Time a synthetic mobile onboarding with one pause. Use only the loopback TLS mail fixture.

Run .venv/bin/python web/tests/onboarding.py after building the frontend.
Timing includes simulated typing, page rendering, accessibility checks and the local mail test.
An automated run is not a measurement of a human's reading or decision time.
"""

import os
import shutil
import time
from email import message_from_bytes, policy

import pyotp
from accessibility import AXE, inspect
from autopilot import SENDER, run
from playwright.sync_api import expect, sync_playwright


def pilot_journey(origin, password, server, _out):
    from app import courier, db
    from app.autopilot import Grant, Outreach
    from app.operations import DAY

    with sync_playwright() as engine:
        browser = engine.chromium.launch(
            executable_path=os.getenv("CHROMIUM_PATH") or shutil.which("chromium"),
            args=["--disable-background-networking"],
        )
        page = browser.new_page(viewport={"width": 390, "height": 844}, service_workers="block")
        page.set_default_timeout(10000)
        issues, actions = [], []

        def route_local(route):
            if not route.request.url.startswith(origin + "/"):
                issues.append("Unexpected external request")
                return route.abort()
            route.continue_()

        page.route("**/*", route_local)
        page.on("pageerror", lambda _: issues.append("Uncaught script error"))

        def press(name):
            page.get_by_role("button", name=name, exact=True).click()
            actions.append("button")

        def enter(label, text):
            page.get_by_label(label, exact=True).press_sequentially(text, delay=35)
            actions.append("field")

        def check(locator):
            locator.check()
            actions.append("checkbox")

        def choose(label, value):
            page.get_by_role("combobox", name=label, exact=True).select_option(value)
            actions.append("choice")

        def inspect_step(label):
            page.evaluate(AXE.read_text(encoding="utf-8"))
            issues.extend(inspect(page, "mobile setup " + label))

        page.goto(origin)
        expect(page.get_by_role("heading", name="Sign in")).to_be_visible()
        start = time.monotonic()
        enter("Username", "avery")
        enter("Password", password)
        press("Sign in")
        enter("Current password", password)
        press("Continue")
        secret = page.locator("pre").text_content()
        enter("Authenticator code", pyotp.TOTP(secret).now())
        press("Verify and enable")
        press("Start setup")
        expect(page.get_by_label("First name", exact=True)).to_be_visible()
        inspect_step("profile")
        enter("First name", "Avery")
        enter("Last name", "Bennett")
        enter("City (optional)", "Testville")
        check(page.get_by_label("Use my name and location"))
        check(page.get_by_label("These are my own details"))
        press("Save my details")
        expect(page.get_by_text("Plan a first check", exact=False)).to_be_visible()
        page.get_by_text("Plan a first check", exact=False).click()
        actions.append("expand")
        press("Preview private search terms")
        expect(page.get_by_text("Avery Bennett", exact=False).first).to_be_visible()
        press("Start monitoring")
        expect(page.get_by_text("Review scheduled", exact=False)).to_be_visible()
        local_at = time.monotonic() - start
        local_actions = len(actions)

        enter("Email address", SENDER)
        enter("App password", "app-password")
        choose("Provider", "custom")
        enter("Incoming server (IMAP)", "imap.mail.test")
        enter("Outgoing server (SMTP)", "smtp.mail.test")
        press("Connect mailbox")
        expect(page.get_by_text("Checking " + SENDER)).to_be_visible()
        courier.cycle()
        expect(page.get_by_text(SENDER + " is connected.")).to_be_visible(timeout=12000)
        expect(page.get_by_role("combobox", name="Coverage", exact=True)).to_have_value("pilot")
        expect(page.get_by_label("City Testville")).not_to_be_checked()
        expect(page.get_by_label("Privacy law to cite", exact=False)).to_have_value("voluntary")
        contacts = page.get_by_role("group", name="Choose up to three contacts")
        check(contacts.get_by_role("checkbox").first)
        recipient = contacts.get_by_role("checkbox").first.input_value()
        inspect_step("contact selection")
        press("Save for later")
        expect(page.get_by_role("heading", name="Overview", exact=True)).to_be_visible()
        page.reload()
        press("Resume setup")
        expect(contacts.get_by_role("checkbox").first).to_be_checked()
        assert contacts.get_by_role("checkbox").first.input_value() == recipient
        press("Review the letter")
        dialog = page.get_by_role("dialog")
        expect(dialog).to_contain_text("No reminder")
        expect(dialog).to_contain_text("Avery Bennett")
        expect(dialog).not_to_contain_text("Testville")
        inspect_step("approval")
        assert not server.sent
        with db.Sessions() as session:
            assert not session.query(Grant).count() and not session.query(Outreach).count()

        press("Approve pilot")
        expect(page.get_by_text("Supervised pilot", exact=True).first).to_be_visible()
        elapsed = time.monotonic() - start
        assert elapsed < 900
        courier.cycle(replenishing=True)
        with db.Sessions() as session:
            row = session.query(Outreach).one()
            assert row.route_id == recipient and row.state == "sent"
            assert not courier.claim(row.profile_id, row.sent_at + 400 * DAY)
        assert len(server.sent) == 1
        message = message_from_bytes(server.sent[0], policy=policy.default)
        assert "Avery Bennett" in message.get_content()
        assert "Testville" not in message.get_content()
        assert page.evaluate(
            """() => Object.keys(localStorage).every(k => k === 'family-privacy-theme')
               && sessionStorage.length === 0"""
        )
        assert not issues, issues
        print(
            f"Mobile onboarding passed. Local monitoring {local_at:.1f}s / {local_actions} controls. "
            f"Approved pilot {elapsed:.1f}s / {len(actions)} controls including one pause. "
            "3 axe checks, 1 synthetic letter, 0 unexpected location disclosures."
        )
        browser.close()


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Tests require assertions")
    run(None, scenario=pilot_journey)
