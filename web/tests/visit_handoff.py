"""Household dashboard approval and revocation, with no live workers or provider."""

import json
import os
import shutil

import pyotp
from autopilot import run
from playwright.sync_api import expect, sync_playwright


def journey(origin, password, _server, _out):
    from sqlalchemy import select

    from app import auth, db, identity, qualification, visits
    from app.models import WebVisit
    from tests.test_request_pilots import PERSON, PF

    with sync_playwright() as engine:
        browser = engine.chromium.launch(
            executable_path=os.getenv("CHROMIUM_PATH") or shutil.which("chromium"),
            args=[
                "--disable-background-networking",
                "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1",
            ],
        )
        page = browser.new_page(viewport={"width": 390, "height": 844}, service_workers="block")
        page.set_default_timeout(8000)
        errors = []
        page.on("pageerror", lambda _: errors.append("page error"))

        def local(route):
            if route.request.url.startswith(origin + "/"):
                return route.continue_()
            errors.append("unexpected request")
            route.abort()

        page.route("**/*", local)

        def enter(label, value):
            page.get_by_label(label, exact=True).fill(value)

        def tap(label):
            page.get_by_role("button", name=label, exact=True).click()

        page.goto(origin)
        enter("Username", "avery")
        enter("Password", password)
        tap("Sign in")
        enter("Current password", password)
        tap("Continue")
        secret = pyotp.TOTP(page.locator("pre").text_content())
        enter("Authenticator code", secret.now())
        tap("Verify and enable")
        expect(page.get_by_role("heading", name="Overview", exact=True)).to_be_visible()
        with db.Sessions.begin() as session:
            user = session.scalar(select(auth.User))
            profile = session.scalar(select(identity.Profile).filter_by(owner_id=user.id))
            identity.save_profile(
                session,
                user,
                profile,
                dict(
                    authorized=True, identifiers=[dict(kind=k, value=v) for k, v in PERSON.items()]
                ),
            )
        page.goto(origin + "/#action-center")
        page.reload()

        def approve(button):
            with db.Sessions.begin() as session:
                session.scalar(select(auth.User)).last_step = -1
            page.get_by_label("I agree to the Terms of Use").check()
            enter("Password", password)
            enter("Browser visit authenticator code", secret.now())
            tap(button)

        expect(page.get_by_role("combobox", name="Browser", exact=True)).to_have_value("local")
        # No executor runs here. Exercise durable scheduling, narrow screens and stop.
        section = (
            page.locator("section")
            .filter(has=page.get_by_role("heading", name="Check sites before sending"))
            .last
        )
        if os.getenv("TEST_QUALIFICATION_SCREENSHOTS") == "1":
            section.screenshot(path="docs/images/qualification-mobile.png")
        section.get_by_text("Sites and results", exact=True).click()
        expect(section.get_by_text("Script checks · assets.production.spokeo.com")).to_be_visible()
        tap("Check public pages")
        expect(page.get_by_text("0 of 12 checked.", exact=False)).to_be_visible()
        page.set_viewport_size({"width": 1280, "height": 850})
        page.reload()
        expect(page.get_by_text("0 of 12 checked.", exact=False)).to_be_visible()
        if os.getenv("TEST_QUALIFICATION_SCREENSHOTS") == "1":
            section.screenshot(path="docs/images/qualification-desktop.png")
        # A simulated current observation, no network or worker. Check real MFA and atomic queue.
        with db.Sessions.begin() as session:
            run = session.scalar(select(qualification.InspectionRun))
            report = qualification.load(run)
            report["pending"] = []
            report["results"] = {"peoplefinders": {"signal": "form_observed", "at": db.now()}}
            qualification.save(run, report)
            session.scalar(select(auth.User)).last_step = -1
        page.reload()
        page.get_by_text("Review eligible requests", exact=False).click()
        for i, url in enumerate((PF, PF.replace("G-123", "G-423"))):
            page.get_by_role("button", name="Add PeopleFinders listing", exact=False).click()
            page.get_by_label("Exact public listing URL").nth(i).fill(url)
            page.get_by_label("I checked the name and location", exact=False).nth(i).check()
        section.get_by_label("Current password").fill(password)
        section.get_by_label("Fresh authenticator code").fill(secret.now())
        with page.expect_response("**/api/qualification/commission") as commission:
            tap("Approve and send selected requests")
        assert commission.value.ok and commission.value.json() == {"queued": 2}
        tap("Stop checks and related pilots")
        expect(page.get_by_role("button", name="Check public pages", exact=True)).to_be_disabled()
        page.set_viewport_size({"width": 390, "height": 844})
        approve("Approve one owner test for 24 hours")
        expect(page.get_by_text("./tools/qualify.sh intelius", exact=True)).to_be_visible()
        tap("Stop and revoke")
        page.get_by_role("combobox", name="Browser", exact=True).select_option("cloud")
        enter("Provider name", "Fixture")
        page.get_by_label("The provider sees every detail").check()
        approve("Approve one 15-minute handoff")
        packet = json.loads(page.get_by_label("Private packet").input_value())
        assert packet["fields"] == {"email": "river@example.test"}
        assert not {"ticket", "token", "password", "key", "mailbox"}.intersection(packet)
        tap("Accepted")
        expect(
            page.get_by_text("The external browser reported acceptance", exact=False)
        ).to_be_visible()
        with db.Sessions.begin() as session:
            row = session.scalar(select(WebVisit).filter_by(site="intelius"))
            assert row.state == "reported"
            visits.halt(session, row)
            task = visits.read(row)["task"]
        page.goto(origin + "/#action-center/visit/" + task)
        page.reload()
        visit = page.locator("#visit-" + task)
        expect(visit).to_be_focused()
        visit.get_by_text("Report a matching receipt").click()
        tap("I checked the receipt for this request")
        expect(page.get_by_text("Receipt reported privately.", exact=False)).to_be_visible()
        with db.Sessions() as session:
            row = session.scalar(select(WebVisit).filter_by(site="intelius"))
            assert row.state == "owner_reported"
            assert row.site in visits.ops.delivery_holds(session, row.profile_id)
            assert visits.read(row)["interventions"] == 1
        assert not errors and page.evaluate("sessionStorage.length") == 0
        browser.close()
        print("Approved, revoked, returned to the exact private exception and preserved the hold")


if __name__ == "__main__":
    run(None, journey)
