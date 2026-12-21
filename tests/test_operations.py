import base64
import json
import os
import secrets
import sys

import pytest
from sqlalchemy import select

from app import bootstrap, cli, operations
from app import db as database
from app.config import Settings, read_key, settings
from app.models import Installation


def test_bootstrap_never_overwrites_or_shares_secrets(tmp_path):
    target = tmp_path / "keys"
    bootstrap.initialize(target)
    snapshot = {p.name: p.read_bytes() for p in target.iterdir()}
    assert len(set(snapshot.values())) == 5
    assert all(os.stat(p).st_mode & 0o077 == 0 for p in target.iterdir())
    bootstrap.initialize(target)
    assert snapshot == {p.name: p.read_bytes() for p in target.iterdir()}
    assert read_key(str(target / "backup.key")) != read_key(str(target / "vault.key"))
    (target / "vault.key").write_bytes(base64.b64encode(secrets.token_bytes(12)))
    with pytest.raises(RuntimeError):
        read_key(str(target / "vault.key"))


@pytest.mark.parametrize(
    "updates",
    [
        {"origin": "http://private.invalid"},
        {"origin": "https://private.invalid/path"},
        {"origin": "https://operator@private.invalid"},
        {"secure_cookie": False},
        {"origin": "http://127.0.0.1:3101"},
        {"origin": "http://192.168.1.4", "secure_cookie": False},
        {"external_requests": True},
        {"updates": True},
        {"discovery": True},
        {"recurring": True},
        {"confirmations": True},
        {"concurrency": 99},
    ],
)
def test_configuration_rejects_unsafe_overrides(updates):
    initial = Settings(
        demo=False,
        recurring=False,
        secure_cookie=True,
        origin="https://private.invalid",
        key=secrets.token_bytes(32),
    )
    initial.validate()
    for name, value in updates.items():
        setattr(initial, name, value)
    with pytest.raises(RuntimeError):
        initial.validate()


def test_operator_stop_is_audited_and_support_has_no_identifiers(
    db, profile, adult, monkeypatch, capsys
):
    monkeypatch.setattr(sys, "argv", ["app.cli", "stop"])
    cli.main()
    db.expire_all()
    assert db.get(Installation, 1).stopped
    assert db.scalar(select(database.Audit.id).filter_by(event="operator.stopped"))
    capsys.readouterr()
    monkeypatch.setattr(sys, "argv", ["app.cli", "support"])
    cli.main()
    output = capsys.readouterr().out
    assert json.loads(output)["stopped"]
    assert all(
        item not in output for item in (profile.id, adult.id, adult.username, adult.password_hash)
    )


def test_mode_sentinel_and_tamper_detection(db, monkeypatch):
    original = settings.key
    monkeypatch.setattr(settings, "key", secrets.token_bytes(32))
    with pytest.raises(ValueError):
        operations.installation(db)
    monkeypatch.setattr(settings, "key", original)
    monkeypatch.setattr(settings, "demo", False)
    with pytest.raises(RuntimeError):
        operations.installation(db)


def test_health_has_no_personal_payload_and_oversize_rejected(client):
    assert client.get("/healthz").json() == {"ready": True, "worker": False}
    r = client.post("/api/import/stage", content=b"x" * (5 * 1024 * 1024 + 1))
    assert r.status_code == 413
    assert r.headers["cache-control"] == "no-store"
    assert "frame-ancestors 'none'" in r.headers["content-security-policy"]
    assert "unsafe-inline" not in r.headers["content-security-policy"]


@pytest.mark.parametrize("damage", ["missing", "symlink", "group", "truncated", "duplicate"])
def test_bootstrap_refuses_damaged_secret_set(tmp_path, damage):
    target = tmp_path / "secrets"
    bootstrap.initialize(target)
    key = target / "backup.key"
    if damage == "missing":
        key.unlink()
    elif damage == "symlink":
        key.unlink()
        key.symlink_to(target / "vault.key")
    elif damage == "group":
        key.chmod(0o640)
    elif damage == "truncated":
        key.write_text("broken")
    else:
        key.write_bytes((target / "vault.key").read_bytes())
    snapshot = {p.name: p.read_bytes() for p in target.iterdir()}
    with pytest.raises(RuntimeError):
        bootstrap.initialize(target)
    assert snapshot == {p.name: p.read_bytes() for p in target.iterdir()}


def test_bootstrap_recovery_requires_both_keys_and_fresh_database(tmp_path):
    target = tmp_path / "recovery"
    bootstrap.initialize(target)
    keys = {p.name: p.read_bytes() for p in target.glob("*.key")}
    with pytest.raises(RuntimeError):
        bootstrap.initialize(target, recover=True)
    for password in target.glob("*.password"):
        password.unlink()
    with pytest.raises(RuntimeError):
        bootstrap.initialize(target)
    bootstrap.initialize(target, recover=True)
    assert len(list(target.glob("*.password"))) == 3
    assert keys == {p.name: p.read_bytes() for p in target.glob("*.key")}


@pytest.mark.parametrize(
    "value", [b" leading", b"trailing ", b"x\x00y", b"\xff", b"x\ny", b"x\n\n"]
)
def test_bootstrap_rejects_inconsistent_password_encoding(tmp_path, value):
    bootstrap.initialize(tmp_path)
    (tmp_path / "owner.password").write_bytes(value)
    with pytest.raises(RuntimeError):
        bootstrap.initialize(tmp_path)
