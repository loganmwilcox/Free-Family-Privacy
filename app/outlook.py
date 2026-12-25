"""Consumer Microsoft OAuth. Only the courier calls the fixed network endpoint."""

import http.client
import json
import re
import socket
import ssl
from urllib.parse import urlencode

from sqlalchemy import select

from app import autopilot, mail
from app import db as database
from app import operations as ops
from app.config import settings
from app.crypto import seal
from app.db import now
from app.identity import Profile

HOST = "login.microsoftonline.com"
SCOPE = "offline_access https://outlook.office.com/IMAP.AccessAsUser.All https://outlook.office.com/SMTP.Send"
IMAP = "outlook.office365.com"
SMTP = "smtp-mail.outlook.com"


def post(endpoint, data):
    addresses = socket.getaddrinfo(HOST, 443, type=socket.SOCK_STREAM)
    if not addresses or not all(mail._public_address(o[4][0]) for o in addresses):
        raise OSError
    context = ssl.create_default_context()
    conn = http.client.HTTPSConnection(HOST, timeout=15, context=context)
    try:
        with socket.create_connection((addresses[0][4][0], 443), timeout=15) as raw:
            conn.sock = context.wrap_socket(raw, server_hostname=HOST)
            conn.request(
                "POST",
                "/consumers/oauth2/v2.0/" + endpoint,
                urlencode(data),
                {"Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json"},
            )
            response = conn.getresponse()
            body = response.read(65537)
            if response.status not in (200, 400) or len(body) > 65536:
                raise OSError
            result = json.loads(body)
            if not isinstance(result, dict) or (response.status == 400 and not result.get("error")):
                raise ValueError
            return result
    finally:
        conn.close()


def token(value):
    if not isinstance(value, str) or not re.fullmatch(r"[!-~]{16,32768}", value):
        raise ValueError
    return value


def next_state(box, at):
    """Exactly one device or renewal exchange, with no busy waiting."""
    client = box["client"]
    if not client or client != settings.microsoft_client_id:
        raise ValueError
    if "refresh" in box:
        result = post(
            "token",
            dict(
                client_id=client,
                grant_type="refresh_token",
                refresh_token=box["refresh"],
                scope=SCOPE,
            ),
        )
    elif "device" in box:
        if at >= box["expires"]:
            raise ValueError
        result = post(
            "token",
            dict(
                client_id=client,
                grant_type="urn:ietf:params:oauth:grant-type:device_code",
                device_code=box["device"],
            ),
        )
        if result.get("error") in ("authorization_pending", "slow_down"):
            delay = box["interval"] + (5 if result["error"] == "slow_down" else 0)
            return box | dict(interval=delay, poll=at + delay)
    else:
        result = post("devicecode", dict(client_id=client, scope=SCOPE))
        code = result["user_code"]
        if not re.fullmatch("[A-Z0-9-]{6,16}", code):
            raise ValueError
        seconds = min(900, int(result["expires_in"]))
        interval = max(5, int(result.get("interval", 5)))
        if not 0 < interval < seconds:
            raise ValueError
        return box | dict(
            pair=code,
            device=token(result["device_code"]),
            expires=at + seconds,
            interval=interval,
            poll=at + interval,
        )
    if result.get("error") or result.get("token_type", "").casefold() != "bearer":
        raise ValueError
    seconds = min(7200, int(result["expires_in"]))
    if seconds < 180:
        raise ValueError
    return dict(
        address=box["address"],
        client=client,
        imap=IMAP,
        smtp=SMTP,
        port=587,
        access=token(result["access_token"]),
        refresh=token(result.get("refresh_token", box.get("refresh"))),
        expires=at + seconds,
        poll=at + seconds - 120,
    )


def public_status(row):
    if not row or row.status != "pending":
        return
    box = autopilot.mailbox_settings(row)
    if (
        box.get("pair")
        and box.get("client") == settings.microsoft_client_id
        and now() < box["expires"]
    ):
        return {"code": box["pair"], "expires": box["expires"]}


def advance(pid):
    """Fence concurrent couriers and ignore late results after stop or reconnect."""
    at = now()
    with database.Sessions.begin() as db:
        initial = db.get(autopilot.Mailbox, pid)
        if not initial or not autopilot.mailbox_settings(initial).get("client"):
            return
        profile = ops.guard(db, db.get(Profile, pid))
        row = db.get(autopilot.Mailbox, pid, with_for_update=True, populate_existing=True)
        if not row or row.status == "failed" or not settings.email or settings.demo:
            return
        box = autopilot.mailbox_settings(row)
        if not box.get("client") or at < box.get("poll", 0):
            return
        revision = row.revision
        policy = profile.policy_version
        context = f"mailbox:{pid}:{revision}"
        if "refresh" not in box:
            box.setdefault("until", at + 900)
        row.encrypted = claim = seal(box | {"poll": at + 90}, context)
    try:
        result = None if at >= box.get("until", at + 1) else next_state(box, at)
    except (OSError, http.client.HTTPException):
        return  # bounded retry after the claim
    except (KeyError, TypeError, ValueError, AttributeError):
        result = None
    with database.Sessions.begin() as db:
        profile = ops.guard(db, db.get(Profile, pid))
        row = db.scalar(select(autopilot.Mailbox).filter_by(profile_id=pid).with_for_update())
        if (
            not row
            or row.revision != revision
            or row.encrypted != claim
            or profile.policy_version != policy
        ):
            return
        if not result:
            row.status, row.error = "failed", "oauth"
            row.encrypted = seal({"address": box["address"]}, context)
            ops.task(db, pid, "mailbox")
        else:
            row.encrypted = seal(result, context)


def sasl(box):
    if (
        not settings.microsoft_client_id
        or box["client"] != settings.microsoft_client_id
        or box["imap"] != IMAP
        or box["smtp"] != SMTP
        or box["port"] != 587
        or now() >= box["expires"]
    ):
        raise OSError
    return "user=" + box["address"] + "\x01auth=Bearer " + token(box["access"]) + "\x01\x01"
