"""Create operator-owned secrets without printing them. Run before starting Compose."""

import argparse
import base64
import os
import secrets
from pathlib import Path


def initialize(directory: Path):
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    for name in ("vault.key", "backup.key", "db.password", "postgres.password", "owner.password"):
        path = directory / name
        if path.exists():
            continue
        value = (
            base64.b64encode(secrets.token_bytes(32)).decode()
            if name.endswith(".key")
            else secrets.token_hex(32)
        )
        with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
            f.write(value + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=Path(".private"))
    initialize(parser.parse_args().directory)
