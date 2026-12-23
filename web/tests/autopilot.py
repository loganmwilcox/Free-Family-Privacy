"""A new adult goes from an empty install to processed broker replies, in a real browser.

Runs migrations, the web server and the courier's own code against a local TLS mail
server. All name resolution is redirected to loopback, so nothing can leave the machine.
Set FP_TEST_DATABASE_URL to an empty PostgreSQL database, or SQLite is used.
Usage: .venv/bin/python web/tests/autopilot.py [--out DIRECTORY]
"""

import argparse
import os
import re
import secrets
import shutil
import socket
import ssl
import subprocess
import sys
import threading
import time
from pathlib import Path
from tempfile import TemporaryDirectory

import pyotp
import uvicorn
from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[2]
SENDER = "avery@mail.test"


def journey(origin, password, server, out):
    from app import courier, db, routes
    from app.autopilot import Grant, Mailbox, Outreach

    def shot(page, name):
        if out:
            page.wait_for_timeout(400)
            page.screenshot(path=str(out / f"{name}.png"), full_page=name == "extras")

    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path=os.environ.get("CHROMIUM_PATH") or shutil.which("chromium")
        )
        page = browser.new_page(viewport={"width": 1440, "height": 1000})
        page.set_default_timeout(8000)
        faults = []
        page.on("pageerror", lambda e: faults.append(str(e)))
        page.on("console", lambda m: faults.append(m.text) if m.type == "error" else None)

        def click(name):
            page.get_by_role("button", name=name, exact=True).click()

        page.goto(origin)
        page.wait_for_load_state("networkidle")
        page.get_by_label("Username").fill("avery")
        page.get_by_label("Password").fill(password)
        click("Sign in")
        page.get_by_label("Current password").fill(password)
        click("Continue")
        expect(page.get_by_role("img", name="Authenticator setup code")).to_be_visible()
        secret = page.locator("pre").text_content()
        page.get_by_label("Authenticator code").fill(pyotp.TOTP(secret).now())
        click("Verify and enable")

        page.get_by_role("navigation").get_by_role("button", name="Autopilot").click()
        shot(page, "setup-1")
        page.get_by_label("First name").fill("Avery")
        page.get_by_label("Last name").fill("Bennett")
        page.get_by_label("City").fill("Testville")
        page.get_by_label("State").fill("CA")
        page.get_by_label("Phone (optional)").fill("615-555-0100")
        page.get_by_label("These are my own details", exact=False).check()
        click("Save my details")
        expect(page.get_by_role("heading", name="Start with California DROP")).to_be_visible()

        page.get_by_label("Email address", exact=True).fill(SENDER)
        page.get_by_label("App password").fill("app-password")
        page.get_by_label("Provider").select_option("custom")
        page.get_by_label("Incoming server (IMAP)").fill("imap.mail.test")
        page.get_by_label("Outgoing server (SMTP)").fill("smtp.mail.test")
        click("Connect mailbox")
        expect(page.get_by_text("Checking " + SENDER)).to_be_visible()
        courier.cycle()
        expect(page.get_by_text(SENDER + " is connected.")).to_be_visible(timeout=12000)
        shot(page, "setup-3")

        # Phone was saved but is not suggested, so it must stay out of the letter.
        expect(page.get_by_role("checkbox", name="Phone")).not_to_be_checked()
        page.get_by_role("combobox", name="Coverage", exact=True).select_option("recurring")
        page.get_by_label("Corroborated brokers").check()
        page.get_by_label("Extended reach").check()
        click("Review the letter")
        dialog = page.get_by_role("dialog")
        expect(dialog).to_contain_text("896 broker contacts")
        expect(dialog.locator("pre")).to_contain_text("Avery Bennett")
        expect(dialog.locator("pre")).not_to_contain_text("615")
        shot(page, "approve")
        assert not server.sent, "Nothing may be sent before approval"
        dialog.get_by_role("button", name="Approve and start").click()
        expect(page.get_by_text("Running since", exact=False)).to_be_visible()

        def profile_id():
            with db.Sessions() as session:
                return session.query(Grant).one().profile_id

        def advance():
            with db.Sessions.begin() as session:
                for grant in session.query(Grant):
                    grant.next_send_at = 0
                for box in session.query(Mailbox):
                    box.checked_at = 0
            courier.cycle()

        for _ in range(3):
            advance()
        assert len(server.sent) == 3
        first, second = server.sent[0].decode(), server.sent[1].decode()
        assert "615" not in first and "Avery Bennett" in first
        for message, text in (
            (first, "Your personal information has been deleted from our systems."),
            (second, "Please verify your identity to continue."),
        ):
            ref = re.search(r"Message-ID: (<fp\.[^>]+>)", message)[1]
            server.receive(
                (
                    f"From: Privacy <privacy@broker.test>\nTo: {SENDER}\nSubject: Ticket\n"
                    f"In-Reply-To: {ref}\nContent-Type: text/plain\n\n{text}\n"
                ).encode()
            )
        advance()
        page.reload()
        totals = page.get_by_label("Autopilot totals")
        expect(totals).to_contain_text("Settled1")
        expect(totals).to_contain_text("Need you1")
        shot(page, "running")
        click("Mark handled")
        expect(totals).to_contain_text("Need you0")

        # A reply sorted as done can be reopened.
        click("Settled")
        click("Not settled")
        expect(totals).to_contain_text("Settled1")

        # Alerts reach the saved everyday address with a count and nothing else.
        mails = len(server.sent)
        alerts = (
            page.locator("section, article")
            .filter(has=page.get_by_role("heading", name="Alerts", exact=True))
            .last
        )
        alerts.get_by_label("Your everyday email address").fill("everyday@mail.test")
        alerts.get_by_role("button", name="Save address").click()
        expect(alerts.get_by_label("Send alerts to")).to_be_visible()
        alerts.get_by_role("button", name="Save & send").click()
        expect(alerts.get_by_role("button", name="Save & send")).to_be_enabled()
        courier.check_notifications(profile_id())
        assert len(server.sent) == mails + 1
        alert = server.sent[-1].decode()
        assert "To: everyday@mail.test" in alert and "Bennett" not in alert
        page.reload()
        expect(page.get_by_text("My everyday email").first).to_be_attached()

        # The general quick-copy menu no longer exports the whole vault and site list.
        click("Quick-copy my details for web forms")
        expect(page.get_by_role("button", name="Open browser tasks")).to_be_visible()
        expect(page.get_by_role("button", name="Copy for browser helper")).to_have_count(0)
        shot(page, "extras")

        page.get_by_label("Done with Intelius").click()
        remaining = routes.summary()["guided_priority"] - 1
        expect(page.get_by_text(f"{remaining} left ·", exact=False)).to_be_visible()

        sent = len(server.sent)
        click("Pause")
        expect(page.get_by_role("button", name="Resume", exact=True)).to_be_visible()
        advance()
        assert len(server.sent) == sent, "Pausing must stop delivery"
        click("Resume")
        expect(page.get_by_role("button", name="Pause", exact=True)).to_be_visible()
        advance()
        assert len(server.sent) == sent + 1

        with db.Sessions() as session:
            assert session.query(Outreach).filter_by(state="sent").count() >= 1
        assert not faults, faults
        browser.close()


def run(out, scenario=journey, **extra):
    if not (ROOT / "web/dist/index.html").exists():
        raise ValueError("Run npm ci and npm run build in web first")
    url = os.environ.pop("FP_TEST_DATABASE_URL", "")
    for name in [n for n in os.environ if n.startswith("FP_")]:
        del os.environ[name]
    with TemporaryDirectory(prefix="family-synthetic-") as path, socket.socket() as listener:
        directory = Path(path)
        listener.bind(("127.0.0.1", 0))
        origin = f"http://127.0.0.1:{listener.getsockname()[1]}"
        sys.path.insert(0, str(ROOT))
        os.chdir(ROOT)
        os.environ.update(
            FP_ORIGIN=origin,
            FP_EMAIL="true",
            FP_DATABASE_URL=url or "sqlite:///" + str(directory / "synthetic.sqlite3"),
            FP_KEY_FILE=str(directory / "keys/vault.key"),
            FP_CATALOG_FILE=str(directory / "none"),
            **extra,
        )
        for command in (
            ("app.bootstrap", "--directory", str(directory / "keys")),
            ("alembic", "upgrade", "head"),
            ("app.cli", "commission"),
        ):
            subprocess.run([sys.executable, "-m", *command], check=True, stdout=subprocess.DEVNULL)

        from app import auth, courier, db, mail
        from app.config import settings
        from app.main import app
        from tests.mailserver import MailServer, certificate

        settings.validate()
        courier.ALIVE = directory / "alive"
        cert = certificate(directory / "mail.pem")
        mailbox = MailServer(cert)
        dial, resolve, trust = (
            socket.create_connection,
            socket.getaddrinfo,
            ssl.create_default_context,
        )
        socket.getaddrinfo = lambda host, port, *a, **k: (
            [(socket.AF_INET, 1, 6, "", ("127.0.0.1", port))]
            if str(host).endswith("mail.test")
            else resolve(host, port, *a, **k)
        )
        socket.create_connection = lambda address, timeout=None, **k: dial(
            ("127.0.0.1", mailbox.ports.get(address[1], address[1])), timeout=timeout
        )
        mail._public_address = lambda value: True
        ssl.create_default_context = lambda: trust(cafile=str(cert))

        password = secrets.token_urlsafe(24)
        with db.Sessions.begin() as session:
            auth.create_user(session, "avery", password, admin=True)
        server = uvicorn.Server(uvicorn.Config(app, access_log=False, log_level="error"))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        thread.start()
        try:
            while not server.started:
                time.sleep(0.05)
            scenario(origin, password, mailbox, out)
        finally:
            server.should_exit = True
            thread.join(5)
            mailbox.close()
            db.engine.dispose()


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Tests require Python assertions. Disable optimization.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path)
    run(parser.parse_args().out)
    print("Passed setup, approval, delivery, replies, pause and resume with a local mail server.")
