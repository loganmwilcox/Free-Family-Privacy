"""Same-origin application server. It has no internet route. The courier delivers mail."""

import base64
import json
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from fastapi import Depends, FastAPI, Form, HTTPException, Request, Response, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.orm.exc import StaleDataError
from starlette.formparsers import MultiPartParser
from starlette.staticfiles import StaticFiles

from app import (
    ai,
    assistant,
    auth,
    autopilot,
    browser_tasks,
    dependents,
    discovery,
    drop,
    identity,
    invites,
    jurisdictions,
    mail,
    mandates,
    migration,
    notify,
    qualification,
    reporting,
    rights,
    scheduler,
    sending,
    targets,
    visit_clients,
    visits,
)
from app import db as database
from app import operations as ops
from app.auth import User, current_user
from app.config import settings
from app.db import Audit, audit, get_db, now
from app.models import Task

STATIC = Path(__file__).resolve().parents[1] / "web" / "dist"
LIMIT = 5 * 1024**2
MultiPartParser.spool_max_size = LIMIT + 1


@asynccontextmanager
async def lifecycle(_):
    settings.validate()
    with database.Sessions.begin() as db:
        ops.installation(db)
    yield


app = FastAPI(
    title="Family Privacy",
    version="0.5.0",
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
    lifespan=lifecycle,
)


def error(status, detail):
    return JSONResponse({"detail": detail}, status_code=status)


class Boundary:
    """Bound actual bytes even for chunked uploads. Avoid raw exception or URL logging."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        request = Request(scope, receive)
        started = False

        async def protected(message):
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
                message["headers"].extend(
                    [
                        (b"cache-control", b"no-store"),
                        (b"x-content-type-options", b"nosniff"),
                        (b"x-frame-options", b"DENY"),
                        (b"referrer-policy", b"no-referrer"),
                        (b"permissions-policy", b"camera=(), microphone=(), geolocation=()"),
                        (b"cross-origin-resource-policy", b"same-origin"),
                        (
                            b"content-security-policy",
                            b"default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; font-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'",
                        ),
                    ]
                )
                if settings.secure_cookie:
                    message["headers"].append((b"strict-transport-security", b"max-age=31536000"))
            await send(message)

        async def reject(status, detail):
            return await error(status, detail)(scope, receive, protected)

        if request.headers.getlist("host") != [urlsplit(settings.origin).netloc]:
            return await reject(400, "Unexpected host")
        if request.method not in ("GET", "HEAD"):
            if request.headers.getlist("origin") != [settings.origin]:
                return await reject(403, "Unexpected origin")
            if request.method != "POST":
                return await reject(405, "Unsupported method")
            data = bytearray()
            async for chunk in request.stream():
                if len(data) + len(chunk) > LIMIT:
                    return await reject(413, "Request too large")
                data.extend(chunk)

            async def replay():
                nonlocal data
                if data is None:
                    return await receive()
                payload, data = bytes(data), None
                return {"type": "http.request", "body": payload, "more_body": False}

            source = replay
        else:
            source = receive
        try:
            await self.app(scope, source, protected)
        except Exception:
            print('{"event":"request.failed"}', flush=True)
            if not started:
                return await reject(500, "Unable to complete request")


app.add_middleware(Boundary)


@app.exception_handler(RequestValidationError)
async def invalid(_, exc):
    return error(422, "Check required fields and input format")


@app.exception_handler(IntegrityError)
@app.exception_handler(StaleDataError)
async def conflict(_, exc):
    return error(409, "State changed. Refresh before retrying.")


for module in (
    ai,
    assistant,
    auth,
    autopilot,
    browser_tasks,
    dependents,
    discovery,
    drop,
    identity,
    invites,
    mandates,
    sending,
    notify,
    qualification,
    rights,
    migration,
    targets,
    visit_clients,
    visits,
):
    app.include_router(module.router)


@app.get("/healthz")
def health(db: Session = Depends(get_db, scope="function")):
    system = ops.installation(db)
    return {"ready": True, "worker": bool(system.last_seen and now() - system.last_seen < 120)}


@app.get("/api/session")
def session(request: Request, db: Session = Depends(get_db, scope="function")):
    try:
        user = auth.session_state(request, current_user(request, db))
    except HTTPException as exc:
        if exc.status_code != 401:
            raise
        user = None
    return {"user": user, "demo": settings.demo}


@app.post("/api/demo")
def demo(request: Request, response: Response, db: Session = Depends(get_db, scope="function")):
    if not settings.demo:
        raise HTTPException(404, "Demo unavailable")
    user = db.scalar(select(User).filter_by(username="demo"))
    return auth.demo_login(request, response, db, user)


def case_counts(db, user, profiles):
    # Delegations allow case counts only. Never combine targets, mail, tasks or reports.
    household = []
    if len(profiles) > 1:
        from app.workflows.store import Case, File, dimensions

        for item in profiles:
            visible = identity.access(db, user, item["id"])
            stats = ops.metrics(
                [
                    dimensions(File.load(c).case)
                    for c in db.scalars(select(Case).filter_by(profile_id=visible.id))
                ]
            )
            household.append(
                {
                    "id": visible.id,
                    "active": stats["active"],
                    "verified": stats["verified"],
                    "reappeared": stats["reappeared"],
                }
            )
    return household


@app.get("/api/household")
def household_summary(
    user: User = Depends(current_user), db: Session = Depends(get_db, scope="function")
):
    profiles = identity.visible_profiles(db, user)
    owner = identity.access(db, user, profiles[0]["id"], owner_only=True)
    return {
        "profiles": profiles,
        "household": case_counts(db, user, profiles),
        "mandates": mandates.permissions(db, owner),
    }


@app.get("/api/state")
def state(
    request: Request,
    profile_id: str | None = None,
    vault: bool = False,
    user: User = Depends(current_user),
    db: Session = Depends(get_db, scope="function"),
):
    from app import cases

    profiles = identity.visible_profiles(db, user)
    profile = identity.access(db, user, profile_id or profiles[0]["id"])
    pid = profile.id
    owner = profile.owner_id == user.id
    system = ops.installation(db)
    rows = cases.case_states(db, profile, redacted=not owner)
    household = case_counts(db, user, profiles) if owner else []
    summary = identity.profile_state(db, user, profile)
    summary["vault_loaded"] = owner and (vault or settings.demo)
    if not summary["vault_loaded"]:
        summary["identifiers"] = []
    elif vault:
        audit(db, user.id, pid, "vault.viewed")
    activity = []
    if owner:
        activity = [
            {"at": a.at, "event": a.event, "target": a.target}
            for a in db.scalars(
                select(Audit).where(Audit.profile_id == pid).order_by(Audit.at.desc()).limit(80)
            )
        ]
    return {
        "user": auth.session_state(request, user),
        "demo": settings.demo,
        "profiles": profiles,
        "mandates": mandates.permissions(db, profile) if owner else None,
        "household": household,
        "profile": summary,
        "cases": rows,
        "brokers": ops.inventory()[1],
        "activity": activity,
        "overview": {"history": ops.trend(rows), **ops.metrics(rows)},
        "jurisdictions": jurisdictions.catalog() if owner else [],
        "targets": targets.target_state(db, profile) if owner else [],
        "imports": migration.import_state(db, profile, rows) if owner else {},
        "rights": rights.rights_state(db, profile) if owner else {},
        "jobs": ops.jobs(db, pid) if owner else [],
        "reports": ops.reports(db, pid) if owner else [],
        "messages": mail.messages(db, pid) if owner else [],
        "tasks": ops.tasks(db, pid) if owner else [],
        "autopilot": autopilot.overview(db, profile) if owner else None,
        "stopped": system.stopped,
        "paused_brokers": json.loads(system.paused),
        "controls": settings.controls,
        "assistant_available": owner and settings.mcp and not settings.demo,
        "worker": {
            "last_seen": system.last_seen,
            "healthy": bool(system.last_seen and now() - system.last_seen < 120),
        },
    }


@app.get("/api/planner")
def planner_catalog(
    profile_id: str,
    user: User = Depends(current_user),
    db: Session = Depends(get_db, scope="function"),
):
    from app.planner import projection

    identity.access(db, user, profile_id, owner_only=True)
    return projection()


@app.get("/api/brokers/{bid}")
def broker(bid: str, user: User = Depends(current_user)):
    from app.workflows.assisted import describe

    row = ops.broker(bid)
    return {**row, "adapter": describe(row)}


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)


class Subject(Strict):
    profile_id: str = Field(max_length=36)


class Scan(Subject):
    broker_id: str | None = Field(None, max_length=128)


class CaseAction(Subject):
    options: dict = Field(default_factory=dict, max_length=10)


class Observation(Subject):
    broker_id: str = Field(max_length=128)
    observation: dict = Field(max_length=12)


class AddTask(Subject):
    broker_id: str = Field(max_length=128)
    kind: Literal["research", "manual_discovery", "false_negative", "access", "deletion", "appeal"]


class MailDraft(Subject):
    case_id: str = Field(max_length=36)


class Stop(Strict):
    stopped: bool


class Pause(Strict):
    paused: bool


def owner(db, user, body, bid=None):
    return ops.guard(db, identity.access(db, user, body.profile_id, owner_only=True), bid)


@app.post("/api/scan")
def scan(
    body: Scan, user: User = Depends(current_user), db: Session = Depends(get_db, scope="function")
):
    from app import cases

    if body.broker_id:
        ops.broker(body.broker_id)
    profile = owner(db, user, body, body.broker_id)
    simulated = {b["id"] for b in cases.demo_brokers()} if settings.demo else set()
    results = []
    if not simulated or body.broker_id and body.broker_id not in simulated:
        task = ops.task(db, profile.id, "manual_discovery", body.broker_id)
        audit(db, user.id, profile.id, "manual_discovery.queued", task.id)
        return {"scanned": 0, "task_id": task.id}
    paused = set(json.loads(ops.installation(db).paused))
    for bid in sorted(simulated if not body.broker_id else [body.broker_id]):
        if not paused.intersection(cases.scope(bid)):
            results.append(cases.scan(db, profile, bid, now()).id)
    audit(db, user.id, profile.id, "discovery.completed")
    return {"scanned": len(results), "cases": results}


@app.post("/api/observations")
def observe(
    body: Observation,
    user: User = Depends(current_user),
    db: Session = Depends(get_db, scope="function"),
):
    from app import cases

    ops.broker(body.broker_id)
    profile = owner(db, user, body, body.broker_id)
    row = cases.record(db, profile, body.broker_id, body.observation, now())
    audit(db, user.id, profile.id, "observation.recorded", row.id)
    return {"case_id": row.id}


@app.post("/api/cases/{case_id}/{action}")
def action(
    case_id: str,
    action: str,
    body: CaseAction,
    user: User = Depends(current_user),
    db: Session = Depends(get_db, scope="function"),
):
    from app import cases
    from app.workflows.store import find

    profile = identity.access(db, user, body.profile_id, owner_only=True)
    row = find(db, profile.id, case_id)
    if action == "guidance":
        from app.advice import guidance

        ops.guard(db, profile, row.broker_id, lock=False)
        audit(db, user.id, profile.id, "case.guidance", case_id)
        return guidance(row)
    if action != "revoke":
        profile = ops.guard(db, profile, row.broker_id)
    result = cases.advance(db, profile, case_id, action, body.options, now())
    audit(db, user.id, profile.id, "case.action", case_id)
    return result


@app.post("/api/stop")
def stop(
    body: Stop, user: User = Depends(current_user), db: Session = Depends(get_db, scope="function")
):
    if not body.stopped and (not user.admin or not (settings.demo or user.mfa_enabled)):
        raise HTTPException(403, "Only an administrator may resume")
    ops.installation(db, lock=True).stopped = body.stopped
    if body.stopped:
        browser_tasks.stop(db)
        visits.stop(db)
    audit(db, user.id, None, "system.stopped" if body.stopped else "system.resumed")
    return {"stopped": body.stopped}


@app.post("/api/brokers/{bid}/pause")
def pause(
    bid: str,
    body: Pause,
    user: User = Depends(current_user),
    db: Session = Depends(get_db, scope="function"),
):
    if not user.admin:
        raise HTTPException(403, "Administrator required")
    ops.broker(bid)
    system = ops.installation(db, lock=True)
    paused = set(json.loads(system.paused))
    if body.paused:
        paused.add(bid)
        browser_tasks.stop(db, bid)
        visits.stop(db, bid)
    else:
        paused.discard(bid)
    system.paused = json.dumps(sorted(paused))
    audit(db, user.id, None, "broker.paused" if body.paused else "broker.resumed", bid)
    return {"paused": body.paused}


@app.post("/api/jobs/{jid}/retry")
def retry(
    jid: str,
    body: Subject,
    user: User = Depends(current_user),
    db: Session = Depends(get_db, scope="function"),
):
    profile = owner(db, user, body)
    scheduler.retry(db, profile, jid)
    audit(db, user.id, profile.id, "job.retry", jid)
    return {"ok": True}


@app.post("/api/tasks")
def add_task(
    body: AddTask,
    user: User = Depends(current_user),
    db: Session = Depends(get_db, scope="function"),
):
    ops.broker(body.broker_id)
    profile = owner(db, user, body, body.broker_id)
    entry = ops.task(db, profile.id, body.kind, body.broker_id)
    audit(db, user.id, profile.id, "task.created", entry.id)
    return {"id": entry.id}


@app.post("/api/tasks/{tid}/complete")
def complete(
    tid: str,
    body: Subject,
    user: User = Depends(current_user),
    db: Session = Depends(get_db, scope="function"),
):
    profile = identity.access(db, user, body.profile_id, owner_only=True)
    ops.lock_work(db)
    entry = db.scalar(select(Task).filter_by(profile_id=profile.id, id=tid))
    if not entry:
        raise HTTPException(404, "Task unavailable")
    if entry.kind in ("guardian_review", "web_visit") or browser_tasks.managed(db, entry):
        raise HTTPException(409, "Complete this review in its protected workflow.")
    entry.completed_at = now()
    entry.active_key = None
    audit(db, user.id, profile.id, "task.completed", entry.id)
    return {"ok": True}


class Period(Subject):
    days: Literal[30, 90] = 30


@app.post("/api/report/summary")
def report_summary(
    body: Period,
    user: User = Depends(current_user),
    db: Session = Depends(get_db, scope="function"),
):
    from app.cases import case_states

    profile = owner(db, user, body)
    counts = reporting.summary(db, profile, case_states(db, profile, redacted=True), body.days)
    audit(db, user.id, profile.id, "report.prepared")
    return {"summary": counts, "pdf": base64.b64encode(reporting.pdf(counts)).decode("ascii")}


@app.post("/api/report")
def report(
    body: Period,
    user: User = Depends(current_user),
    db: Session = Depends(get_db, scope="function"),
):
    profile = owner(db, user, body)
    audit(db, user.id, profile.id, "report.created")
    return ops.report(db, profile, body.days)


@app.post("/api/mail/preview")
def preview(
    body: MailDraft,
    user: User = Depends(current_user),
    db: Session = Depends(get_db, scope="function"),
):
    from app.workflows.store import find

    profile = owner(db, user, body)
    row = find(db, profile.id, body.case_id)
    ops.guard(db, profile, row.broker_id)
    audit(db, user.id, profile.id, "mail.preview", row.id)
    return mail.draft(row)


@app.post("/api/mail/ingest")
def ingest(
    profile_id: str = Form(),
    case_id: str = Form(),
    file: UploadFile = ...,
    user: User = Depends(current_user),
    db: Session = Depends(get_db, scope="function"),
):
    from app.workflows.store import find

    profile = identity.access(db, user, profile_id, owner_only=True)
    row = find(db, profile.id, case_id)
    data = file.file.read(mail.MAX_MAIL + 1)
    return mail.ingest(db, profile, row, data)


@app.get("/invite")
@app.get("/")
def front():
    if not (STATIC / "index.html").is_file():
        return error(503, "Build the web application first")
    return FileResponse(STATIC / "index.html")


app.mount("/", StaticFiles(directory=STATIC, check_dir=False), name="web")
