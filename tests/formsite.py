"""A local TLS stand-in for every pinned form site. It records what each host received."""

import contextlib
import datetime
import ssl
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec


@contextlib.contextmanager
def fictional_site(directory):
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "fixture.test")])
    at = datetime.datetime.now(datetime.UTC)
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(1)
        .not_valid_before(at - datetime.timedelta(1))
        .not_valid_after(at + datetime.timedelta(1))
        .sign(key, hashes.SHA256())
    )
    pem = directory / "fixture.crt"
    pem.write_bytes(
        cert.public_bytes(serialization.Encoding.PEM)
        + key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )

    class Site:
        def posts(self):
            return [r for r in self.seen if r[0] == "POST"]

    site = Site()
    site.pages, site.seen, site.resolved = {}, [], []

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def _go(self):
            size = int(self.headers.get("content-length") or 0)
            body = self.rfile.read(size).decode()
            host = self.headers["host"]
            site.seen.append((self.command, host, self.path, body))
            path = urlsplit(self.path).path
            reply = site.pages.get(
                (host, self.command, path),
                site.pages.get((self.command, path), site.pages.get(path, (404, "missing"))),
            )
            if isinstance(reply, str):
                reply = (200, reply)
            status, text, *headers = reply
            raw = text.encode()
            self.send_response(status)
            self.send_header("content-type", "text/html; charset=utf-8")
            for k, v in headers:
                self.send_header(k, v)
            self.send_header("content-length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        do_GET = do_POST = do_PUT = _go

        def log_message(self, *args):
            pass

    class Server(ThreadingHTTPServer):
        daemon_threads = True

        def handle_error(self, *args):
            pass

    server = Server(("127.0.0.1", 0), Handler)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(pem)
    server.socket = context.wrap_socket(server.socket, server_side=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()

    def resolve(host):
        site.resolved.append(host)
        return [("127.0.0.1", server.server_address[1])]

    site.resolve = resolve
    yield site
    server.shutdown()
