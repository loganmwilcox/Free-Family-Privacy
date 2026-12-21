"""Disposable TLS login, MFA enrollment and vault-scope browser regression.

Run .venv/bin/python web/tests/enrollment.py after building the frontend.
No flags, installation, prior database or household credentials are used.
"""

import base64
import hashlib
import os
import secrets
import shutil
import socket
import sys
import threading
import time
from datetime import UTC, datetime, timedelta
from ipaddress import ip_address
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import parse_qs, urlsplit

import pyotp
import uvicorn
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID
from playwright.sync_api import Page, expect, sync_playwright

ROOT = Path(__file__).resolve().parents[2]
HOST = "127.0.0.1"
HANDLE = "synthetic_operator"
NAME = "Synthetic Local Test"


def local_tls(directory: Path):
    """Grant Chromium trust for only this test's ephemeral public key."""
    key = ec.generate_private_key(ec.SECP256R1())
    subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, HOST)])
    now = datetime.now(UTC)
    certificate = (
        x509.CertificateBuilder()
        .issuer_name(subject)
        .subject_name(subject)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=2))
        .not_valid_after(now + timedelta(minutes=15))
        .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ip_address(HOST))]), False)
        .sign(key, hashes.SHA256())
    )
    secret = directory / "temporary.key"
    cert = directory / "temporary.pem"
    secret.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    secret.chmod(0o600)
    cert.write_bytes(certificate.public_bytes(serialization.Encoding.PEM))
    public = key.public_key().public_bytes(
        serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    pin = base64.b64encode(hashlib.sha256(public).digest()).decode("ascii")
    return str(secret), str(cert), pin


def button(page: Page, name: str):
    return page.get_by_role("button", name=name, exact=True)


def login(page: Page, password: str, code: str = ""):
    page.locator('input[name="username"]').fill(HANDLE)
    page.locator('input[name="password"]').fill(password)
    if code:
        page.locator('input[name="otp"]').fill(code)
    button(page, "Sign in").click()


def check_browser(origin: str, password: str, pin: str):
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path=os.getenv("CHROMIUM_PATH") or shutil.which("chromium"),
            args=[
                "--disable-background-networking",
                "--ignore-certificate-errors-spki-list=" + pin,
            ],
        )
        page = browser.new_page(service_workers="block")
        page.set_default_timeout(7000)
        faults = []
        reads = []

        def confine(route):
            if not route.request.url.startswith(origin + "/"):
                faults.append("Unexpected external destination")
                return route.abort()
            url = urlsplit(route.request.url)
            if url.path == "/api/state":
                reads.append(parse_qs(url.query).get("vault") == ["true"])
            route.continue_()

        page.route("**/*", confine)
        page.on("pageerror", lambda _: faults.append("Uncaught script error"))
        page.on(
            "console",
            lambda m: (
                faults.append("Browser console " + m.type)
                if m.type in {"error", "warning"}
                else None
            ),
        )
        page.goto(origin + "/", wait_until="networkidle")
        login(page, password)
        expect(button(page, "Create setup key")).to_be_visible()
        page.reload(wait_until="networkidle")
        expect(button(page, "Create setup key")).to_be_visible()
        button(page, "Sign out").click()
        expect(button(page, "Sign in")).to_be_visible()
        login(page, password)
        page.get_by_label("Current password").fill(password)
        button(page, "Create setup key").click()
        totp = pyotp.TOTP(page.locator("pre").inner_text())
        assert reads == [], "Household reads before mandatory MFA"
        page.locator('input[name="otp"]').fill(totp.now())
        button(page, "Verify and enable").click()
        expect(button(page, "Review consent")).to_be_visible()
        assert reads == [False]
        cookies = page.context.cookies()
        assert cookies and all(
            c["secure"] and c["httpOnly"] and c["sameSite"] == "Strict" for c in cookies
        )

        button(page, "Family").click()
        button(page, "Add identifier").click()
        page.get_by_label("Value", exact=True).fill(NAME)
        button(page, "Save identifier").click()
        expect(page.get_by_role("dialog")).to_have_count(0)
        button(page, "Show values").click()
        expect(page.get_by_text(NAME, exact=False)).to_be_visible()
        assert reads == [False, True, False, True]
        button(page, "Settings").click()
        expect(page.get_by_text(NAME, exact=False)).to_have_count(0)
        expect(button(page, "Disable authenticator")).to_have_count(0)
        assert page.evaluate(
            """async () => {
               const r = await fetch('/api/state');
               const {profile} = await r.json();
               return profile.vault_loaded === false && profile.identifiers.length === 0;
            }"""
        )
        assert page.evaluate(
            """() => Object.keys(localStorage).every(k => k === 'family-privacy-theme')
                && sessionStorage.length === 0"""
        )
        button(page, "Family").click()
        expect(button(page, "Show values")).to_be_visible()
        assert reads[-2:] == [False, True]
        expect(page.get_by_text(NAME, exact=False)).to_have_count(0)
        button(page, "Settings").click()
        button(page, "Sign out").click()
        expect(button(page, "Sign in")).to_be_visible()
        # Use the next accepted clock step to avoid reusing the enrollment code.
        login(page, password, totp.at(time.time() + 30))
        expect(button(page, "Review consent")).to_be_visible()
        assert not faults, faults
        browser.close()


def run():
    if not (ROOT / "web/dist/index.html").exists():
        raise ValueError("Run npm ci and npm run build in web first")
    if "app.config" in sys.modules:
        raise RuntimeError("Use a fresh Python process")
    for name in list(os.environ):
        if name.startswith("FP_"):
            del os.environ[name]
    with TemporaryDirectory(prefix="family-synthetic-") as path, socket.socket() as listener:
        directory = Path(path)
        listener.bind((HOST, 0))
        origin = f"https://{HOST}:{listener.getsockname()[1]}"
        os.environ.update(
            FP_DEMO="false",
            FP_ORIGIN=origin,
            FP_SECURE_COOKIE="true",
            FP_DATABASE_URL="sqlite:///" + str(directory / "synthetic.sqlite3"),
            FP_CATALOG_FILE=str(directory / "none"),
        )
        sys.path.insert(0, str(ROOT))
        from app import auth, db, operations
        from app.config import settings
        from app.main import app
        from app.workflows import store

        assert store.Case.__table__.name in db.Base.metadata.tables
        settings.key = secrets.token_bytes(32)
        db.Base.metadata.create_all(db.engine)
        password = secrets.token_urlsafe(32)
        with db.Sessions.begin() as session:
            operations.installation(session, create=True)
            auth.create_user(session, HANDLE, password, admin=True)
        key, cert, pin = local_tls(directory)
        server = uvicorn.Server(
            uvicorn.Config(
                app,
                ssl_keyfile=key,
                ssl_certfile=cert,
                access_log=False,
                log_level="error",
                proxy_headers=False,
            )
        )
        worker = threading.Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        worker.start()
        try:
            for _ in range(100):
                if server.started:
                    break
                time.sleep(0.05)
            assert server.started, "Disposable HTTPS server failed to start"
            check_browser(origin, password, pin)
        finally:
            server.should_exit = True
            worker.join(5)
            db.engine.dispose()
    print(
        "Passed isolated TLS enrollment, secure cookies, fresh-code sign-in and vault boundaries."
    )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Tests require Python assertions. Disable optimization.")
    run()
