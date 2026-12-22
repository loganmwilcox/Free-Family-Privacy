"""Bounded local IPC. Each project volume has one writer and one trusted client."""

import json
import os
import socket
import socketserver
import struct
import time
from pathlib import Path

RENDER = "/run/render/browser.sock"
RELAY = "/run/relay/https.sock"
DOCUMENT = 512 * 1024
FRAME = 2 * DOCUMENT
RESOURCE = 8 * DOCUMENT


def connect(path, uid):
    sock = socket.socket(socket.AF_UNIX)
    try:
        sock.settimeout(5)
        sock.connect(path)
        _, peer, _ = struct.unpack("3i", sock.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
        if peer != uid:
            raise OSError("Unexpected worker identity")
        return sock
    except Exception:
        sock.close()
        raise


def exchange(sock, message, deadline, limit=65536):
    raw = json.dumps(message).encode() + b"\n"
    if len(raw) > FRAME:
        raise ValueError
    sock.settimeout(max(0, deadline - time.monotonic()))
    sock.sendall(raw)
    data = bytearray()
    while len(data) < limit:
        sock.settimeout(max(0, deadline - time.monotonic()))
        chunk = sock.recv(min(65536, limit - len(data)))
        if not chunk:
            raise OSError
        data.extend(chunk)
        if b"\n" in chunk:
            if not data.endswith(b"\n") or data.count(b"\n") != 1:
                raise ValueError
            return json.loads(data)
    raise ValueError


def listen(path, run, limit=6):
    class Server(socketserver.ForkingUnixStreamServer):
        max_children = limit + 1  # Never reached. The base class would block every client.

        def process_request(self, request, client_address):
            # Refuse at once when full. A silent wait would hold up the whole dispatcher.
            self.collect_children()
            if len(self.active_children or ()) >= limit:
                return self.shutdown_request(request)
            super().process_request(request, client_address)

        def handle_error(self, request, client_address):
            pass  # Never log request data or upstream error text.

    class Handler(socketserver.BaseRequestHandler):
        def handle(self):
            self.request.settimeout(320)
            run(self.request)

    Path(path).unlink(missing_ok=True)
    with Server(path, Handler) as server:
        # Access is limited to the service and its client by the private volume.
        os.chmod(path, 0o666)
        server.serve_forever()
