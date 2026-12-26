"""One dispatcher-generated request per connection. No proxy, cookies or redirects."""

import base64
import http.client
import ipaddress
import json
import re
import signal
import socket
import ssl
from ssl import create_default_context
from urllib.parse import urlencode, urlsplit

from tools.worker_socket import DOCUMENT, RELAY, listen


def resolve(host):
    targets = {row[4][0] for row in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)}
    for value in targets:
        address = ipaddress.ip_address(value)
        if (
            not address.is_global
            or address.is_multicast
            or (
                address.version == 6
                and (
                    address.ipv4_mapped
                    or address.sixtofour
                    or address.teredo
                    or address in ipaddress.ip_network("64:ff9b::/96")
                )
            )
        ):
            raise OSError
    return [(ip, 443) for ip in sorted(targets, key=lambda ip: ":" in ip)]


def fetch(url, fields=None):
    parts = urlsplit(url)
    host = parts.hostname
    if (
        not host
        or parts.netloc != host
        or not re.fullmatch(r"(?:[a-z0-9-]+\.)+[a-z]{2,63}", host)
        or parts.scheme != "https"
        or parts.fragment
        or not parts.path.startswith("/")
        or parts.path.startswith("//")
        or len(url) > 1024
        or not url.isascii()
        or (fields is not None and (not fields or parts.query))
    ):
        raise ValueError
    target = parts.path + ("?" + parts.query if parts.query else "")
    context = create_default_context()
    addresses = resolve(host)
    if not addresses:
        raise OSError
    conn = http.client.HTTPSConnection(host, timeout=10, context=context)
    try:
        with socket.create_connection(addresses[0], timeout=10) as raw:
            conn.sock = context.wrap_socket(raw, server_hostname=host)
            headers = {"Accept": "text/html", "Connection": "close"}
            if fields is not None:
                headers["Content-Type"] = "application/x-www-form-urlencoded"
                conn.request("POST", target, urlencode(fields), headers)
            else:
                conn.request("GET", target, headers=headers)
            response = conn.getresponse()
            if response.status != 200:
                return {"status": response.status, "body": ""}
            if (
                response.headers.get_content_type() != "text/html"
                or response.getheader("Content-Encoding", "identity") != "identity"
                or response.getheader("Content-Disposition")
                or response.getheader("Refresh")
                or response.headers.get_content_charset("utf-8") != "utf-8"
            ):
                return {"status": 415, "body": ""}
            body = response.read(DOCUMENT + 1)
            if len(body) > DOCUMENT:
                return {"status": 413, "body": ""}
            body.decode("utf-8")
            return {"status": 200, "body": base64.b64encode(body).decode("ascii")}
    finally:
        conn.close()


def browser_headers(url, method, headers):
    safe = {
        "accept",
        "accept-language",
        "user-agent",
        "content-type",
        "cookie",
        "origin",
        "referer",
        "access-control-request-method",
        "access-control-request-headers",
        "sec-fetch-mode",
        "sec-fetch-site",
    }
    # The public PeopleConnect client creates these on the page. Its site
    # headers stay on this exact write. Never forward ambient authorization.
    if method == "POST" and url == "https://suppression-api.peopleconnect.us/v1/users":
        safe.update(("app-id", "api-key", "device-id", "app-version"))
    outbound = {k: v for k, v in headers.items() if k in safe and v.isascii() and v.isprintable()}
    outbound.update({"Accept-Encoding": "identity", "Connection": "close"})
    return outbound


def resource(url, method, headers, body):
    """One bounded Chromium request. No implicit redirects or ambient auth."""
    parts = urlsplit(url)
    host = parts.hostname
    if (
        parts.scheme != "https"
        or parts.netloc != host
        or not re.fullmatch(r"(?:[a-z0-9-]+\.)+[a-z]{2,63}", host)
        or method not in {"HEAD", "GET", "POST", "OPTIONS"}
        or not parts.path.startswith("/")
        or parts.path.startswith("//")
    ):
        raise ValueError
    target = parts.path + ("?" + parts.query if parts.query else "")
    outbound = browser_headers(url, method, headers)
    try:
        addresses = resolve(host)
    except socket.gaierror:
        return {"deny": True, "signal": "dns_failed"}
    except OSError:
        return {"deny": True, "signal": "address_denied"}
    if not addresses:
        return {"deny": True, "signal": "dns_failed"}
    address = addresses[0]
    context = create_default_context()
    conn = http.client.HTTPSConnection(host, timeout=12, context=context)
    stage = "connect_failed"
    try:
        with socket.create_connection(address, timeout=10) as raw:
            stage = "tls_failed"
            conn.sock = context.wrap_socket(raw, server_hostname=host)
            stage = "http_failed"
            conn.request(
                method,
                target,
                base64.b64decode(body, validate=True) if method == "POST" else None,
                outbound,
            )
            response = conn.getresponse()
            content = response.read(5 * DOCUMENT + 1)
            if len(content) > 5 * DOCUMENT or response.getheader(
                "Content-Disposition", ""
            ).startswith("attachment"):
                raise ValueError
            reply = {}
            for name, value in response.getheaders():
                k = name.lower()
                if k in {
                    "content-type",
                    "content-security-policy",
                    "set-cookie",
                    "location",
                    "vary",
                    "x-frame-options",
                    "cross-origin-resource-policy",
                    "referrer-policy",
                    "content-encoding",
                } or k.startswith("access-control-"):
                    reply[k] = (
                        reply[k] + "\n" + value if k in reply and k == "set-cookie" else value
                    )
            return dict(
                status=response.status,
                headers=reply,
                body=base64.b64encode(content).decode(),
                challenge=any(
                    response.getheader(h) in ("challenge", "captcha")
                    for h in ("x-amzn-waf-action", "cf-mitigated")
                ),
            )
    except ssl.SSLCertVerificationError:
        return {"deny": True, "signal": "certificate_failed"}
    except (OSError, http.client.HTTPException):
        return {"deny": True, "signal": stage}
    finally:
        conn.close()


def handle(sock):
    signal.alarm(25)
    with sock.makefile("rb") as reader:
        raw = reader.readline(65537)
        if len(raw) > 65536 or not raw.endswith(b"\n"):
            return
        command = json.loads(raw)
        result = resource(**command["resource"]) if "resource" in command else fetch(**command)
        sock.sendall(json.dumps(result).encode() + b"\n")


if __name__ == "__main__":
    # More than the renderer can ask for, so an admitted request is never refused here.
    listen(RELAY, handle, limit=16)
