"""Runtime configuration. A missing key never creates an accidental new vault."""

import base64
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import quote, urlsplit


def flag(name: str, default=False) -> bool:
    raw = os.getenv("FP_" + name, str(default)).lower()
    if raw not in ("true", "false", "1", "0"):
        raise ValueError(f"FP_{name} must be true or false")
    return raw in ("1", "true")


def secret(path: str) -> str:
    value = Path(path).read_text(encoding="ascii").strip()
    if not value or len(value) > 1024:
        raise RuntimeError("Missing or invalid secret")
    return value


def read_key(path: str) -> bytes:
    key = base64.b64decode(secret(path), validate=True)
    if len(key) != 32:
        raise RuntimeError("Expected 32 random bytes encoded in base64")
    return key


def db_url() -> str:
    if file := os.getenv("FP_DB_PASSWORD_FILE"):
        password = quote(secret(file), safe="")
        role = os.getenv("FP_DB_ROLE", "privacy")
        if role not in ("privacy", "privacy_owner"):
            raise RuntimeError("Unexpected database role")
        return f"postgresql+psycopg://{role}:{password}@db:5432/privacy"
    return os.getenv("FP_DATABASE_URL", "sqlite:///.private/local.sqlite3")


@dataclass
class Settings:
    demo: bool = flag("DEMO")
    secure_cookie: bool = flag(
        "SECURE_COOKIE", not flag("DEMO") and not os.getenv("FP_ORIGIN", "").startswith("http://")
    )
    origin: str = os.getenv(
        "FP_ORIGIN", "http://127.0.0.1:3000" if flag("DEMO") else "https://privacy.home.arpa"
    )
    key_file: str = os.getenv("FP_KEY_FILE", ".private/vault.key")
    backup_key_file: str = os.getenv("FP_BACKUP_KEY_FILE", ".private/backup.key")
    database_url: str = field(default_factory=db_url, repr=False)
    catalog_file: str = os.getenv("FP_CATALOG_FILE", ".private/catalog.csv")
    key: bytes = field(default=b"", repr=False)
    agents: bool = flag("AGENTS")
    # An owner trial on real forms through the confined browser. No site is qualified.
    agent_forms: bool = flag("AGENT_FORMS")
    builtin: bool = flag("BUILTIN")
    mcp: bool = flag("MCP")
    discovery: bool = flag("DISCOVERY")
    external_requests: bool = flag("EXTERNAL_REQUESTS")
    confirmations: bool = flag("CONFIRMATIONS")
    recurring: bool = flag("RECURRING")
    email: bool = flag("EMAIL")
    microsoft_client_id: str = os.getenv("FP_MICROSOFT_CLIENT_ID", "")
    ai: bool = flag("AI")
    updates: bool = flag("UPDATES")
    concurrency: int = int(os.getenv("FP_CONCURRENCY", "2"))
    mail_file: str = os.getenv("FP_MAIL_FILE", "")
    ai_origin: str = os.getenv("FP_AI_ORIGIN", "http://127.0.0.1:11434")
    ai_model: str = os.getenv("FP_AI_MODEL", "")

    @property
    def controls(self):
        return {
            k: getattr(self, k)
            for k in (
                "discovery",
                "external_requests",
                "confirmations",
                "recurring",
                "email",
                "ai",
                "updates",
            )
        }

    def validate(self):
        origin = urlsplit(self.origin)
        if (
            not origin.hostname
            or origin.username
            or origin.password
            or origin.path
            or origin.query
            or origin.fragment
            or origin.scheme not in ("http", "https")
            or not re.fullmatch(r"[a-zA-Z0-9.-]+", origin.hostname)
        ):
            raise RuntimeError("Set FP_ORIGIN to one exact HTTP(S) origin without a path")
        # The gateway publishes on loopback only, so this traffic never leaves the computer.
        if origin.scheme != "https" and origin.hostname not in (
            "localhost",
            "127.0.0.1",
            *(("testserver",) if self.demo else ()),
        ):
            raise RuntimeError("HTTP is limited to this computer. Use HTTPS for other devices")
        if origin.scheme == "http" and self.secure_cookie:
            raise RuntimeError("Secure cookies need an HTTPS origin")
        if origin.scheme == "https" and not self.secure_cookie:
            raise RuntimeError("HTTPS requires secure cookies")
        if not 1 <= self.concurrency <= 4:
            raise RuntimeError("Concurrency must be 1–4")
        if not self.key:
            self.key = read_key(self.key_file)
        if (self.discovery or self.recurring) and not self.demo:
            raise RuntimeError("No commissioned external discovery or remediation adapters")
        if self.external_requests or self.updates or self.confirmations:
            raise RuntimeError(
                "Browser submissions, automatic confirmation and remote definition updates are not available."
            )
        if self.agent_forms and (self.demo or not self.agents):
            raise RuntimeError("Agent forms need a household installation with FP_AGENTS=true")
        if self.microsoft_client_id and not re.fullmatch(
            r"[0-9a-fA-F]{8}-(?:[0-9a-fA-F]{4}-){3}[0-9a-fA-F]{12}", self.microsoft_client_id
        ):
            raise RuntimeError("Expected Microsoft public application ID")
        if self.email and self.demo:
            raise RuntimeError("The demonstration cannot send email")
        if self.mail_file and self.demo:
            raise RuntimeError("Real inboxes cannot be connected to a demonstration")


settings = Settings()
