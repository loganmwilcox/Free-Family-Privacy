"""One dispatcher-generated request per connection. No proxy, cookies or redirects."""

import base64
import http.client
import ipaddress
import json
import re
import signal
import socket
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


def handle(sock):
    signal.alarm(25)
    with sock.makefile("rb") as reader:
        raw = reader.readline(65537)
        if len(raw) > 65536 or not raw.endswith(b"\n"):
            return
        result = fetch(**json.loads(raw))
        sock.sendall(json.dumps(result).encode() + b"\n")


if __name__ == "__main__":
    # More than the renderer can ask for, so an admitted request is never refused here.
    listen(RELAY, handle, limit=16)
