"""Authenticated, context-bound envelopes for sensitive JSON values."""

import base64
import json
import secrets
from typing import Any

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from app.config import settings


def _cipher(context: str) -> AESGCM:
    if not context or len(settings.key) != 32:
        raise ValueError("Missing encryption key or context")
    # Derive a different key for each field, binding owner, row and purpose.
    key = HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=None,
        info=b"family-privacy:field:v1:" + context.encode(),
    ).derive(settings.key)
    return AESGCM(key)


def seal(value: Any, context: str) -> str:
    nonce = secrets.token_bytes(12)
    payload = json.dumps(value, separators=(",", ":"), allow_nan=False).encode()
    encrypted = _cipher(context).encrypt(nonce, payload, context.encode())
    return "v1." + base64.b64encode(nonce + encrypted).decode()


def unseal(ciphertext: str, context: str) -> Any:
    try:
        if not ciphertext.startswith("v1."):
            raise ValueError
        raw = base64.b64decode(ciphertext[3:], validate=True)
        clear = _cipher(context).decrypt(raw[:12], raw[12:], context.encode())
        return json.loads(clear)
    except (ValueError, InvalidTag):
        raise ValueError("Cannot open encrypted value") from None
