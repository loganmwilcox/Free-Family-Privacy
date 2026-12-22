"""Opt-in local MCP over stdio. No listener, client-selected profile, model or transport."""

import hashlib
import json
import os
import re
import secrets
import sys

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import auth, cases, reporting
from app import db as database
from app import operations as ops
from app.config import settings
from app.crypto import seal, unseal
from app.db import audit, get_db, now
from app.identity import Input, Profile, access
from app.models import AssistantGrant
from app.workflows.assisted import ADAPTERS

router = APIRouter(prefix="/api/assistant")
TOOLS = {
    "privacy_status": "Current aggregate exposure counts for the authorizing adult.",
    "broker_coverage": "Catalog, supported local guides and live qualification counts.",
    "outstanding_tasks": "Counts of open and due tasks for this adult.",
    "next_actions": "Generic review recommendations. No action is executed.",
    "verification_status": "Independent verification and restricted checks.",
    "privacy_progress": "Changes within the last 30 days of retained evidence.",
    "prepare_draft": "Return a generic voluntary inquiry without names or recipients.",
    "case_summaries": "Up to 50 owner case status summaries with temporary references.",
}
VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
LIMIT = 16384


class Revoke(Input):
    profile_id: str = Field(max_length=36)


class Issue(auth.Credentials):
    profile_id: str = Field(max_length=36)
    cases: bool = False


def _context(grant):
    return f"assistant:{grant.profile_id}:{grant.session_id}:{grant.digest}:{grant.expires}"


def _digest(token):
    return hashlib.sha256(token.encode("ascii")).hexdigest()


@router.post("/issue")
def issue(
    body: Issue,
    request: Request,
    user: auth.User = Depends(auth.current_user),
    db: Session = Depends(get_db, scope="function"),
):
    if not settings.mcp or settings.demo or not user.mfa_enabled:
        raise HTTPException(409, "Local assistant access unavailable")
    profile = ops.guard(db, access(db, user, body.profile_id, owner_only=True))
    auth.reauthenticate(db, user, body)
    session = request.state.session
    token = secrets.token_urlsafe(32)
    row = db.get(AssistantGrant, profile.id, with_for_update=True)
    if not row:
        row = AssistantGrant(profile_id=profile.id)
        db.add(row)
    row.session_id = session.id
    row.digest = _digest(token)
    row.expires = min(session.expires, now() + 900)
    row.encrypted = seal(
        {"policy": profile.policy_version, "cases": body.cases, "owner": user.id}, _context(row)
    )
    audit(db, user.id, profile.id, "assistant.issued_cases" if body.cases else "assistant.issued")
    return {"token": token, "expires": row.expires}


@router.post("/revoke")
def revoke(
    body: Revoke,
    user: auth.User = Depends(auth.current_user),
    db: Session = Depends(get_db, scope="function"),
):
    profile = access(db, user, body.profile_id, owner_only=True)
    ops.installation(db, lock=True)
    if row := db.get(AssistantGrant, profile.id, with_for_update=True):
        db.delete(row)
    audit(db, user.id, profile.id, "assistant.revoked")
    return {"revoked": True}


def _authorize(db, token):
    if not settings.mcp or settings.demo or not re.fullmatch(r"[a-zA-Z0-9_-]{43}", token):
        raise PermissionError
    ops.installation(db, lock=True)
    at = now()
    entry = db.execute(
        select(AssistantGrant, Profile, auth.User)
        .join(Profile, Profile.id == AssistantGrant.profile_id)
        .join(auth.WebSession, auth.WebSession.id == AssistantGrant.session_id)
        .join(auth.User, auth.User.id == Profile.owner_id)
        .where(
            AssistantGrant.digest == _digest(token),
            AssistantGrant.expires > at,
            auth.WebSession.expires > at,
            auth.WebSession.touched > at - auth.IDLE,
            auth.WebSession.user_id == Profile.owner_id,
            auth.User.totp.is_not(None),
            auth.User.blocked_until <= at,
        )
    ).one_or_none()
    if not entry:
        raise PermissionError
    grant, profile, user = entry
    try:
        profile = ops.guard(db, profile)
    except HTTPException:
        raise PermissionError from None
    scope = unseal(grant.encrypted, _context(grant))
    if (
        grant.expires <= now()
        or scope["owner"] != user.id
        or scope["policy"] != profile.policy_version
    ):
        raise PermissionError
    return profile, scope


def _tool(db, profile, name, token):
    if name == "prepare_draft":
        return {
            "draft": "Please explain the free process for removing my public listing, the minimum information you require, and how you confirm the outcome.",
            "sent": False,
        }
    if name == "broker_coverage":
        catalog = [b for b in ops.inventory()[1] if b["tier"] != "Synthetic"]
        return {
            "catalog": len(catalog),
            "local_guides": len(ADAPTERS),
            "live_tested": sum(bool(b["tested"]) for b in catalog),
        }
    rows = cases.case_states(db, profile, redacted=True)
    if name == "case_summaries":
        stopped = set(json.loads(ops.installation(db).paused))
        return {
            "cases": [
                {
                    "ref": hashlib.sha256((token + c["id"]).encode()).hexdigest()[:16],
                    **{
                        k: c[k]
                        for k in ("exposure", "progress", "response", "verification", "health")
                    },
                }
                for c in rows
                if c["broker_id"] not in stopped
            ][:50]
        }
    if name == "privacy_status":
        return ops.metrics(rows)
    counts = reporting.summary(db, profile, rows, 30)
    if name == "next_actions":
        hints = []
        for key, hint in (
            ("overdue", "Review due tasks"),
            ("high_risk", "Review exposed listings"),
            ("mail_attention", "Check your mailbox"),
            ("check_issues", "Review inaccessible checks"),
        ):
            if counts[key]:
                hints.append(hint)
        return {"actions": hints or ["Review monitoring preferences"]}
    keys = {
        "outstanding_tasks": ("tasks", "upcoming", "overdue"),
        "verification_status": ("verified", "limited", "recent_verified", "check_issues"),
        "privacy_progress": ("days", "first_seen", "returns", "absence_events"),
    }
    return {k: counts[k] for k in keys[name]}


def _error(id, code=-32600):
    return {"jsonrpc": "2.0", "id": id, "error": {"code": code, "message": "Request unavailable"}}


def handle(db, token, request, ready):
    if (
        not isinstance(request, dict)
        or request.get("jsonrpc") != "2.0"
        or set(request) - {"jsonrpc", "id", "method", "params"}
    ):
        return _error(None)
    rid = request.get("id")
    if rid is not None and (type(rid) not in (str, int) or len(str(rid)) > 128):
        return _error(None)
    try:
        profile, grant = _authorize(db, token)
    except PermissionError:
        audit(db, None, None, "assistant.denied")
        return _error(rid, -32001)
    method = request.get("method")
    params = request.get("params", {})
    if not isinstance(params, dict) or not isinstance(method, str):
        return _error(rid)
    names = [n for n in TOOLS if n != "case_summaries" or grant["cases"]]
    if rid is None:
        if method == "notifications/initialized" and ready.get("initialized"):
            ready["active"] = True
        return None
    if method == "initialize":
        requested = params.get("protocolVersion")
        ready.update(initialized=True, active=False)
        result = {
            "protocolVersion": requested if requested in VERSIONS else VERSIONS[0],
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "family-privacy", "version": "1.0.0"},
        }
        audit(db, profile.owner_id, profile.id, "assistant.connected")
    elif method == "ping":
        result = {}
    elif method == "tools/list" and ready.get("active"):
        result = {
            "tools": [
                {
                    "name": n,
                    "description": TOOLS[n],
                    "inputSchema": {
                        "type": "object",
                        "properties": {},
                        "additionalProperties": False,
                    },
                    "annotations": {"readOnlyHint": True, "openWorldHint": False},
                }
                for n in names
            ]
        }
    elif method == "tools/call" and ready.get("active"):
        name = params.get("name")
        if (
            name not in names
            or params.get("arguments", {}) != {}
            or set(params) - {"name", "arguments", "_meta"}
        ):
            audit(db, profile.owner_id, profile.id, "assistant.blocked")
            return _error(rid, -32602)
        result = {
            "content": [
                {
                    "type": "text",
                    "text": json.dumps(_tool(db, profile, name, token), allow_nan=False),
                }
            ]
        }
        audit(db, profile.owner_id, profile.id, "assistant." + name)
    else:
        audit(db, profile.owner_id, profile.id, "assistant.blocked")
        return _error(rid, -32601)
    return {"jsonrpc": "2.0", "id": rid, "result": result}


def serve(stream, out, token):
    ready = {}
    for _ in range(256):
        raw = stream.readline(LIMIT + 1)
        if not raw or len(raw) > LIMIT or not raw.endswith(b"\n"):
            return
        try:
            request = json.loads(raw.decode("utf-8"))
            with database.Sessions.begin() as db:
                reply = handle(db, token, request, ready)
        except (ValueError, RecursionError):
            reply = _error(None, -32700)
        except Exception:
            reply = _error(None, -32603)
        if reply:
            print(json.dumps(reply, allow_nan=False), file=out, flush=True)
            if reply.get("error", {}).get("code") in {-32001, -32603}:
                return


def main():
    token = os.environ.pop("FP_MCP_TOKEN", "")
    if not settings.mcp or settings.demo or not token:
        raise SystemExit("Local assistant unavailable")
    settings.validate()
    serve(sys.stdin.buffer, sys.stdout, token)


if __name__ == "__main__":
    main()
