"""Two independent browsers, one local invitation and no external requests."""

import os
import secrets
import shutil
import time

import pyotp
from accessibility import AXE, inspect
from autopilot import run
from enrollment import button
from playwright.sync_api import expect, sync_playwright


def journey(origin, password, server, _out):
    from app import db, routes
    from app.identity import Profile
    from tests.test_autopilot import connect

    issues = []
    with sync_playwright() as engine:
        browser = engine.chromium.launch(
            executable_path=os.getenv("CHROMIUM_PATH") or shutil.which("chromium")
        )

        def confine(route):
            if not route.request.url.startswith(origin + "/"):
                issues.append("Unexpected external request")
                return route.abort()
            route.continue_()

        def tab():
            page = browser.new_page(
                viewport={"width": 1366, "height": 950}, service_workers="block"
            )
            page.set_default_timeout(12000)
            page.route("**/*", confine)
            page.on("pageerror", lambda e: issues.append(str(e)))
            page.goto(origin)
            return page

        def check(page, label):
            page.evaluate(AXE.read_text(encoding="utf-8"))
            for width in [390, 1366]:
                page.set_viewport_size({"width": width, "height": 900})
                issues.extend(inspect(page, f"{width} {label}"))

        admin = tab()
        admin.get_by_label("Username", exact=True).fill("avery")
        admin.get_by_label("Password", exact=True).fill(password)
        button(admin, "Sign in").click()
        admin.get_by_label("Current password").fill(password)
        button(admin, "Continue").click()
        totp = pyotp.TOTP(admin.locator("pre").text_content())
        admin.get_by_label("Authenticator code").fill(totp.now())
        button(admin, "Verify and enable").click()
        button(admin, "Settings").click()
        button(admin, "Invite an adult").click()
        admin.get_by_label("Current password").fill(password)
        admin.get_by_label("Fresh authenticator code").fill(totp.at(time.time() + 30))
        button(admin, "Create invitation").click()
        invite = admin.locator("pre.private-code").text_content()
        check(admin, "invitation")
        button(admin, "Done").click()

        subject = tab()
        subject.get_by_role("link", name="Join with an invitation").click()
        subject.get_by_label("Invitation code").fill(invite)
        subject.get_by_label("New username").fill("synthetic-guest")
        button(subject, "Set up authenticator").click()
        key = pyotp.TOTP(subject.locator("pre.private-code").text_content())
        check(subject, "new adult")
        private = secrets.token_urlsafe(24)
        subject.get_by_label("New password").fill(private)
        subject.get_by_label("Authenticator code").fill(key.now())
        button(subject, "Verify and create account").click()
        button(subject, "Start setup").click()
        subject.get_by_label("First name", exact=True).fill("Synthetic")
        subject.get_by_label("Last name", exact=True).fill("Guest")
        subject.get_by_label("State (optional)").fill("CA")
        subject.get_by_label("These are my own details").check()
        button(subject, "Save my details").click()
        button(subject, "Record filing").click()
        subject.get_by_label("Filing date").fill("2026-02-01")
        subject.get_by_label("Confirmation reference").fill("sample-ref")
        subject.get_by_label("I am a California resident").check()
        check(subject, "DROP record")
        button(subject, "Save filing").click()
        expect(subject.get_by_text("Filed 2026-02-01", exact=False)).to_contain_text("2026-05-02")
        button(subject, "Draft a complaint").click()
        subject.get_by_role("combobox", name="Registered broker", exact=True).select_option(
            "beenverified"
        )
        subject.get_by_label("I checked again").check()
        button(subject, "Prepare draft").click()
        expect(subject.get_by_role("dialog")).to_contain_text(
            "I submitted a California DROP request"
        )
        subject.keyboard.press("Escape")

        button(subject, "Family").click()
        button(subject, "Share checklist").click()
        subject.get_by_label("Manager’s household username").fill("avery")
        subject.get_by_label("I give this adult").check()
        subject.get_by_label("Current password").fill(private)
        subject.get_by_label("Fresh authenticator code").fill(key.at(time.time() + 30))
        button(subject, "Grant checklist access").click()
        stop = subject.locator("pre.private-code").text_content()
        button(subject, "Done").click()

        admin.reload()
        button(admin, "My household").click()
        button(admin, "synthetic-guest · Manage checklist").click()
        admin.get_by_placeholder("Search opt-out sites").fill("Spokeo")
        item = admin.get_by_label("Done with Spokeo")
        item.click()
        expect(item).to_be_checked()
        check(admin, "managed checklist")
        assert "sample-ref" not in admin.locator("body").inner_text()
        guest = tab()
        guest.get_by_text("Stop checklist sharing with a code").click()
        guest.get_by_label("Private stop code").fill(stop)
        button(guest, "Stop sharing").click()
        expect(guest.get_by_text("Any matching permission", exact=False)).to_be_visible()
        # A still-open manager page cannot roll back the owner's activity.
        item.click()
        expect(item).to_have_count(0)
        with db.Sessions() as session:
            profile = session.query(Profile).filter_by(authorized=True).one()
            connect(session, profile.id)
        button(subject, "Autopilot").click()
        subject.get_by_placeholder("Search opt-out sites").fill("Spokeo")
        expect(subject.get_by_label("Done with Spokeo")).to_be_checked()
        subject.get_by_role("combobox", name="Coverage", exact=True).select_option("recurring")
        subject.get_by_label("Corroborated brokers", exact=False).check()
        subject.get_by_label("Privacy law to cite").select_option("CA")
        subject.get_by_label("I live in this jurisdiction").check()
        subject.get_by_label("Skip registered broker").check()
        button(subject, "Review the letter").click()
        dialog = subject.get_by_role("dialog")
        expected = sum(r.group == "corroborated" for r in routes.book().values())
        expect(dialog).to_contain_text(f"{expected} broker contacts")
        expect(dialog).to_contain_text("Registered broker contacts are excluded")
        check(subject, "filtered preview")
        button(subject, "Go back").click()
        admin.reload()
        button(admin, "Overview").click()
        button(admin, "Start setup").click()
        admin.get_by_label("First name", exact=True).fill("Avery")
        admin.get_by_label("Last name", exact=True).fill("Manager")
        admin.get_by_label("These are my own details").check()
        button(admin, "Save my details").click()
        expect(admin.get_by_label("First name", exact=True)).to_have_count(0)
        subject.get_by_label("Authorize another adult").check()
        subject.get_by_label("Agent’s household username").fill("avery")
        subject.get_by_label("Agent’s name for the letter").fill("Avery Manager")
        button(subject, "Review the letter").click()
        expect(dialog).to_contain_text("authorized household agent for Synthetic Guest")
        check(subject, "agent consent")
        time.sleep(31 - time.time() % 30)
        subject.get_by_label("I authorize Avery Manager").check()
        subject.get_by_label("Current password").fill(private)
        subject.get_by_label("Fresh authenticator code").fill(key.at(time.time() + 30))
        button(subject, "Grant sending permission").click()
        code = subject.locator("pre.private-code").text_content()
        subject.emulate_media(media="print")
        assert not subject.locator("pre.private-code").is_visible()
        assert subject.locator("pre.permission-slip").is_visible()
        subject.emulate_media(media="screen")
        button(subject, "Done").click()
        admin.reload()
        button(admin, "Family").click()
        button(admin, "Review sending plan").click()
        review = admin.get_by_role("dialog")
        expect(review).to_contain_text("Avery Manager")
        expect(review).to_contain_text(f"{expected} contacts")
        expect(review).not_to_contain_text("sample-ref")
        check(admin, "agent review")
        admin.get_by_label("I am Avery Manager").check()
        admin.get_by_label("Current password").fill(password)
        admin.get_by_label("Fresh authenticator code").fill(totp.at(time.time() + 30))
        button(admin, "Accept and start sending").click()
        expect(review).to_have_count(0)
        guest.get_by_label("Private stop code").fill(code)
        button(guest, "Stop sharing").click()
        expect(guest.get_by_text("Any matching permission", exact=False)).to_be_visible()
        admin.reload()
        button(admin, "Family").click()
        expect(button(admin, "Review sending plan")).to_have_count(0)
        assert not server.sent and not issues, issues
        browser.close()


if __name__ == "__main__":
    run(None, scenario=journey)
    print(
        "Passed adult invitation, scoped sharing, stop code and DROP. Fourteen accessibility checks."
    )
