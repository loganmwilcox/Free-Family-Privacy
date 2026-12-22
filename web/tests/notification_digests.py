"""Verify mobile notification preferences, delivery and revocation without a broker mail plan.

Run .venv/bin/python web/tests/notification_digests.py after building the frontend.
"""

import os
import shutil
from unittest.mock import patch

import pyotp
from accessibility import AXE, inspect
from autopilot import run
from playwright.sync_api import expect, sync_playwright


def configure_alerts(origin, password, server, _out):
    from app import courier, db, notify, operations
    from app.identity import Profile
    from app.operations import DAY

    with db.Sessions.begin() as session:
        owner = session.query(Profile).one()
        owner.authorized = True
        operations.task(session, owner.id, "research", "spokeo")

    with sync_playwright() as engine:
        browser = engine.chromium.launch(
            executable_path=os.getenv("CHROMIUM_PATH") or shutil.which("chromium"),
            args=["--disable-background-networking"],
        )
        page = browser.new_page(viewport={"width": 390, "height": 844}, service_workers="block")
        page.set_default_timeout(10000)
        issues = []

        def route_local(route):
            if not route.request.url.startswith(origin + "/"):
                issues.append("Unexpected external request")
                return route.abort()
            route.continue_()

        page.route("**/*", route_local)
        page.on("pageerror", lambda _: issues.append("Uncaught script error"))
        page.goto(origin + "/#autopilot")
        page.get_by_label("Username").fill("avery")
        page.get_by_label("Password", exact=True).fill(password)
        page.get_by_role("button", name="Sign in", exact=True).click()
        page.get_by_label("Current password").fill(password)
        page.get_by_role("button", name="Continue", exact=True).click()
        secret = page.locator("pre").text_content()
        page.get_by_label("Authenticator code").fill(pyotp.TOTP(secret).now())
        page.get_by_role("button", name="Verify and enable").click()
        alerts = (
            page.locator("section")
            .filter(has=page.get_by_role("heading", name="Alerts", exact=True))
            .last
        )
        digest = alerts.get_by_role("combobox", name="Action Center digest")
        zone = alerts.get_by_role("combobox", name="Time zone")
        urgent = alerts.get_by_role("checkbox", name="Send urgent alerts", exact=False)
        save = alerts.get_by_role("button", name="Save & send test alert")
        expect(digest).to_have_value("off")
        expect(urgent).not_to_be_checked()
        provider = alerts.get_by_role("combobox", name="Alert service")
        provider.select_option("pushover")
        alerts.get_by_label("Application token").fill("fixture-only")
        provider.select_option("ntfy")
        provider.select_option("pushover")
        expect(alerts.get_by_label("Application token")).to_have_value("")
        provider.select_option("ntfy")
        alerts.get_by_label("Private topic name").fill("synthetic-messages")
        digest.select_option("weekly")
        alerts.get_by_label("Use quiet hours").check()
        zone.select_option("UTC")
        alerts.get_by_label("Resume at").fill("22:00")
        expect(save).to_be_disabled()
        alerts.get_by_label("Resume at").fill("08:00")
        alerts.get_by_label("Alert me when a broker reply", exact=False).uncheck()
        urgent.check()
        page.evaluate(AXE.read_text(encoding="utf-8"))
        issues.extend(inspect(page, "mobile quiet hours"))
        save.click()
        expect(alerts.get_by_text("Sending test…")).to_be_visible()

        received = []

        def local_send(_url, data, headers):
            received.append((data.decode("utf8"), headers["Priority"]))

        assert courier.check_notifications(owner.id, poster=local_send)
        page.reload()
        expect(alerts.get_by_text("Connected", exact=True)).to_be_visible()
        expect(digest).to_have_value("weekly")
        expect(zone).to_have_value("UTC")
        expect(urgent).to_be_checked()
        expect(alerts.get_by_label("Resume at")).to_have_value("08:00")
        with db.Sessions() as session:
            due = notify.notification_state(session, owner)["next_digest_at"]
        midnight = due - due % DAY + DAY
        with patch.object(courier, "now", return_value=midnight):
            assert not courier.alert(owner.id, poster=local_send)
        with patch.object(courier, "now", return_value=midnight + 8 * 3600):
            assert courier.alert(owner.id, poster=local_send)
        assert len(received) == 2 and received[-1] == (
            "1 item needs your attention. Open Family Privacy to review.",
            "default",
        )
        alerts.get_by_role("button", name="Turn off alerts").click()
        expect(alerts.get_by_text("Off", exact=True).first).to_be_visible()
        expect(alerts.get_by_label("Private topic name")).to_have_value("")
        expect(urgent).not_to_be_checked()
        with patch.object(courier, "now", return_value=midnight + 8 * DAY + 8 * 3600):
            assert not courier.alert(owner.id, poster=local_send)
        assert len(received) == 2 and not issues and not server.sent, issues
        browser.close()
    print("Passed mobile weekly digest setup, quiet hours, accessibility and revocation.")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Tests require assertions")
    run(None, scenario=configure_alerts)
