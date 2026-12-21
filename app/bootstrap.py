"""Provision operator-owned secrets without silently repairing an existing installation."""

import argparse
import base64
import os
import secrets
import stat
from pathlib import Path

KEYS = ("vault.key", "backup.key")
PASSWORDS = ("db.password", "postgres.password", "owner.password")


def _check(path: Path, directory: bool = False):
    metadata = path.lstat()
    kind = stat.S_ISDIR if directory else stat.S_ISREG
    if (
        not kind(metadata.st_mode)
        or metadata.st_uid != os.getuid()
        or metadata.st_mode & 0o077
        or (not directory and (metadata.st_nlink != 1 or metadata.st_size > 1024))
    ):
        raise RuntimeError("Require private operator-owned directories and regular secret files")


def initialize(directory: Path, *, recover: bool = False):
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    _check(directory, directory=True)
    files = KEYS + PASSWORDS
    present = {name for name in files if os.path.lexists(directory / name)}
    if recover:
        if present != set(KEYS):
            raise RuntimeError("Recovery requires both original keys and no database passwords")
    elif present and present != set(files):
        raise RuntimeError("Incomplete secret set. Restore the missing files from recovery media")

    existing = set()
    for name in present:
        path = directory / name
        _check(path)
        value = path.read_bytes().removesuffix(b"\n")
        if not value or value.strip() != value or any(c < 32 or c > 126 for c in value):
            raise RuntimeError("Invalid secret file encoding")
        if name in KEYS:
            try:
                value = base64.b64decode(value, validate=True)
                if len(value) != 32:
                    raise ValueError
            except ValueError as exc:
                raise RuntimeError("Invalid encryption key. Restore the original key") from exc
        if value in existing:
            raise RuntimeError("Require independent, nonempty secrets")
        existing.add(value)

    # Never overwrite a secret. Interrupted provisioning requires explicit reconciliation.
    for name in files:
        if name in present:
            continue
        path = directory / name
        generated = (
            base64.b64encode(secrets.token_bytes(32)).decode()
            if name in KEYS
            else secrets.token_hex(32)
        )
        with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
            f.write(generated + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=Path(".private"))
    parser.add_argument(
        "--recover",
        action="store_true",
        help="Generate fresh database passwords beside both recovered keys on a new host",
    )
    args = parser.parse_args()
    initialize(args.directory, recover=args.recover)
