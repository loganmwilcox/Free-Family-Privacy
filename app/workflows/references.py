"""Validation for encrypted, display-only references. Never an egress policy."""

import re
from urllib.parse import urlsplit


def plain_label(value: str) -> str:
    if (
        not value.isprintable()
        or any(c in value for c in "<>\\@")
        or re.search(r"(?<!\d)(?:\d{3}[ -]?\d{2}[ -]?\d{4}|(?:\d[ -]?){13,19})(?!\d)", value)
    ):
        raise ValueError("Use a public reference without credentials or sensitive numbers")
    return value


def display_reference(value: str):
    # No redirects, browsing, DNS, fetches or previews, even for valid references.
    url = urlsplit(plain_label(value))
    host = url.hostname or ""
    if (
        url.scheme != "https"
        or url.netloc.lower() != host
        or len(host) > 253
        or not re.fullmatch(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}", host)
        or host.endswith((".arpa", ".internal", ".local", ".localhost", ".lan", ".onion"))
        or re.search(r"[?#\s]|%(?:00|0a|0d|23|3f|40|5c)", value, re.I)
        or any(segment in (".", "..") for segment in url.path.split("/"))
    ):
        raise ValueError("Use an HTTPS reference without credentials, query or fragment")
    return f"https://{host}{url.path or '/'}"
