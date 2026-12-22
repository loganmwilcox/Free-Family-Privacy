"""A tiny local SMTP and IMAP server over TLS. Loopback only, synthetic mail only."""

import re
import socket
import ssl
import threading
from datetime import UTC, datetime, timedelta

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

HOSTS = ("imap.mail.test", "smtp.mail.test")


def certificate(path):
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "mail.test")])
    start = datetime.now(UTC) - timedelta(minutes=5)
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(start)
        .not_valid_after(start + timedelta(hours=2))
        .add_extension(x509.SubjectAlternativeName([x509.DNSName(h) for h in HOSTS]), False)
        .add_extension(x509.BasicConstraints(ca=True, path_length=0), True)
        .sign(key, hashes.SHA256())
    )
    path.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
        + cert.public_bytes(serialization.Encoding.PEM)
    )
    return path


class MailServer:
    """`sent` holds what brokers received. `inbox` holds (uid, raw message).

    Set `spam` to a list to advertise a junk folder.
    """

    def __init__(self, cert, password="app-password"):
        self.sent, self.inbox, self.fetched = [], [], []
        self.spam = None
        self.password, self.validity, self.next_uid = password, 7, 1
        self.refusal = b"535 5.7.8 no\r\n"
        self.rcpt, self.drop_after_data = "250 ok", False
        self.data = "354 go"
        self.context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self.context.load_cert_chain(cert)
        self.ports, self.closing = {}, False
        self.listeners = []
        for port, handler in ((465, self._smtp), (587, self._smtp_plain), (993, self._imap)):
            listener = socket.create_server(("127.0.0.1", 0))
            self.ports[port] = listener.getsockname()[1]
            self.listeners.append(listener)
            threading.Thread(target=self._serve, args=(listener, handler), daemon=True).start()

    def receive(self, raw: bytes, spam=False):
        (self.spam if spam else self.inbox).append(
            (self.next_uid, raw.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
        )
        self.next_uid += 1

    def close(self):
        self.closing = True
        for listener in self.listeners:
            listener.close()

    def _serve(self, listener, handler):
        while not self.closing:
            try:
                conn, _ = listener.accept()
            except OSError:
                return
            threading.Thread(target=self._guard, args=(conn, handler), daemon=True).start()

    def _guard(self, conn, handler):
        try:
            conn.settimeout(5)
            handler(conn)
        except (OSError, ValueError):
            pass
        finally:
            conn.close()

    def _smtp(self, conn, greet=True):
        tls = self.context.wrap_socket(conn, server_side=True)
        self._smtp_loop(tls, greet)

    def _smtp_plain(self, conn):
        f = conn.makefile("rwb", 0)
        f.write(b"220 mail.test\r\n")
        f.readline()
        f.write(b"250-mail.test\r\n250 STARTTLS\r\n")
        assert f.readline().strip().upper() == b"STARTTLS"
        f.write(b"220 go\r\n")
        self._smtp(conn, greet=False)

    def _smtp_loop(self, conn, greet):
        import base64

        f = conn.makefile("rwb", 0)
        if greet:
            f.write(b"220 mail.test\r\n")
        while line := f.readline():
            verb = line.split()[0].upper()
            if verb == b"EHLO":
                f.write(b"250-mail.test\r\n250 AUTH PLAIN\r\n")
            elif verb == b"AUTH":
                given = base64.b64decode(line.split()[2]).split(b"\0")[-1].decode()
                f.write(b"235 ok\r\n" if given == self.password else self.refusal)
            elif verb == b"RCPT":
                f.write(self.rcpt.encode() + b"\r\n")
            elif verb == b"DATA":
                f.write(self.data.encode() + b"\r\n")
                if not self.data.startswith("354"):
                    continue
                data = b""
                while not data.endswith(b"\r\n.\r\n"):
                    data += f.readline()
                self.sent.append(data[:-3])
                if self.drop_after_data:
                    conn.close()
                    return
                f.write(b"250 queued\r\n")
            elif verb == b"QUIT":
                f.write(b"221 bye\r\n")
                return
            else:
                f.write(b"250 ok\r\n")

    def _imap(self, conn):
        f = self.context.wrap_socket(conn, server_side=True).makefile("rwb", 0)
        f.write(b"* OK ready\r\n")
        folder = self.inbox
        while line := f.readline():
            tag, _, rest = line.strip().partition(b" ")
            command = rest.upper()
            if command.startswith(b"CAPABILITY"):
                f.write(b"* CAPABILITY IMAP4rev1\r\n" + tag + b" OK done\r\n")
            elif command.startswith(b"LOGIN"):
                good = rest.endswith(f'"{self.password}"'.encode())
                f.write(tag + (b" OK in\r\n" if good else b" NO bad credentials\r\n"))
            elif command.startswith(b"LIST"):
                f.write(b'* LIST (\\HasNoChildren) "/" "INBOX"\r\n')
                if self.spam is not None:
                    f.write(b'* LIST (\\HasNoChildren \\Junk) "/" "Bulk"\r\n')
                f.write(tag + b" OK done\r\n")
            elif command.startswith(b"EXAMINE"):
                folder = self.spam if b"BULK" in command else self.inbox
                f.write(
                    f"* {len(folder)} EXISTS\r\n* OK [UIDVALIDITY {self.validity}] v\r\n"
                    f"* OK [UIDNEXT {self.next_uid}] n\r\n".encode()
                    + tag
                    + b" OK [READ-ONLY] done\r\n"
                )
            elif found := re.match(rb"UID FETCH (\d+)(?::(\d+))? \((.+)\)$", rest, re.I):
                low, high = int(found[1]), int(found[2] or found[1])
                headers = b"HEADER.FIELDS" in found[3]
                for seq, (uid, raw) in enumerate(list(folder), 1):
                    if not low <= uid <= high:
                        continue
                    if headers:
                        head = raw.partition(b"\r\n\r\n")[0].split(b"\r\n")
                        keep = (b"from:", b"subject:", b"in-reply-to:", b"references:")
                        body = b"\r\n".join(h for h in head if h.lower().startswith(keep))
                        body += b"\r\n\r\n"
                    else:
                        self.fetched.append(uid)
                        body = raw[: 512 * 1024]
                    f.write(
                        b"* %d FETCH (UID %d BODY[] {%d}\r\n" % (seq, uid, len(body))
                        + body
                        + b")\r\n"
                    )
                f.write(tag + b" OK done\r\n")
            elif command.startswith(b"LOGOUT"):
                f.write(b"* BYE\r\n" + tag + b" OK done\r\n")
                return
            else:
                f.write(tag + b" BAD what\r\n")
