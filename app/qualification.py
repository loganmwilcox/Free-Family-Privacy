"""Owner-local, restartable route checks. The executor alone owns network sockets."""

import hashlib
import json
import time
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import auth, identity, qualify, visits
from app import db as database
from app import operations as ops
from app.config import settings
from app.crypto import seal, unseal
from app.db import get_db, now, uid
from app.models import InspectionRun, WebVisit
from app.workflows.public_forms import contract

router = APIRouter(prefix="/api/qualification")
PACE = 20
DRIFT = (qualify.FORM_SIGNALS - {"form_observed"}) | {
    "missing",
    "review_expired",
    "redirect_outside_scope",
    "redirect",
}


def manifest():
    rows = [
        (site, url, contract(site), rule.digest if (rule := visits.PROGRAMS.get(site)) else None)
        for site, url in qualify.destinations().items()
    ]
    return hashlib.sha256(json.dumps(rows).encode()).hexdigest()


def load(row):
    return unseal(row.encrypted, row.context) if row else {}


def save(row, data):
    row.encrypted = seal(data, row.context)


def cancel(row):
    data = load(row)
    data.update(stopped=True, weekly=False, pending=[], lease=None)
    row.due = None
    save(row, data)


def valid(p, data):
    return (
        not settings.demo
        and p
        and not p.synthetic
        and p.authorized
        and not p.suspended
        and data.get("owner") == p.owner_id
        and data["policy"] == p.policy_version
        and not data["stopped"]
        and now() < data["expires"]
        and data["manifest"] == manifest()
    )


def eligible(p, data, site):
    observed = data.get("results", {}).get(site, {})
    rule = visits.PROGRAMS.get(site)
    return bool(
        valid(p, data)
        and rule
        and rule.active()
        and rule.goal == "request"
        and observed.get("signal") == "form_observed"
        and 0 <= now() - observed["at"] < ops.DAY
        and site not in data["pending"]
    )


def check_route(db, p, rule, data):
    """An inspection can veto a write but can never authorize one."""
    run = load(db.get(InspectionRun, p.id, populate_existing=True))
    if run.get("manifest") == manifest():
        visits.require(rule.site not in run["quarantine"])
    if data.get("inspection"):
        visits.require(run.get("id") == data["inspection"] and eligible(p, run, rule.site))


class Schedule(identity.Input):
    profile_id: str
    action: Literal["inspect", "stop"]
    manifest: str = ""
    weekly: bool = False


@router.post("")
def schedule(
    body: Schedule,
    user: auth.User = Depends(auth.current_user),
    db: Session = Depends(get_db, scope="function"),
):
    ops.lock_work(db)
    p = identity.access(db, user, body.profile_id, owner_only=True)
    row = db.get(InspectionRun, p.id)
    if body.action == "stop":
        if row:
            cancel(row)
            for visit in db.scalars(
                select(WebVisit).where(
                    WebVisit.profile_id == p.id, WebVisit.state.in_((*visits.BUSY, "queued"))
                )
            ):
                if visits.read(visit).get("inspection"):
                    visits.halt(db, visit)
        return {"state": "stopped"}
    ops.guard(db, p)
    visits.require(not settings.demo and body.manifest == manifest())
    prior = load(row)
    visits.require(not prior or not prior["pending"] or not valid(p, prior))
    visits.require(not prior or now() >= prior["began"] + 900)
    if not row:
        row = InspectionRun(profile_id=p.id, started=0)
        db.add(row)
    row.due = now()
    same = prior.get("manifest") == body.manifest
    save(
        row,
        dict(
            id=uid(),
            owner=p.owner_id,
            policy=p.policy_version,
            manifest=body.manifest,
            stopped=False,
            weekly=body.weekly,
            began=now(),
            expires=now() + 365 * ops.DAY,
            pending=list(qualify.destinations()),
            lease=None,
            results=prior["results"] if same else {},
            quarantine=prior["quarantine"] if same else [],
        ),
    )
    return {"state": "scheduled"}


def acquire(db):
    """Reserve one GET across the installation. A crash can repeat only a public read."""
    system = ops.lock_work(db)
    at = now()
    if system.stopped or (db.scalar(select(func.max(InspectionRun.started))) or 0) > at - PACE:
        return
    row = db.scalar(
        select(InspectionRun)
        .where(InspectionRun.due <= at)
        .order_by(InspectionRun.due, InspectionRun.profile_id)
        .limit(1)
    )
    if not row:
        return
    d = load(row)
    if not valid(db.get(identity.Profile, row.profile_id), d):
        cancel(row)
        return
    if not d["pending"]:
        if not d["weekly"]:
            return
        d["pending"] = list(qualify.destinations())
    site = d["pending"][0]
    d["lease"] = uid()
    row.due = at + 300
    row.started = at
    save(row, d)
    return row.profile_id, d["lease"], site


def permitted(db, job, site):
    pid, lease, expected = job
    row = db.get(InspectionRun, pid)
    data = load(row)
    return bool(
        row
        and row.due
        and row.due > now()
        and data["lease"] == lease
        and valid(db.get(identity.Profile, pid), data)
        and data["pending"][:1] == [site]
        and site == expected
    )


def tick():
    with database.Sessions.begin() as db:
        job = acquire(db)
    if not job:
        return
    pid, lease, site = job
    try:
        signal = qualify.inspect(site, job)
    except HTTPException:
        signal = "paused"
    except Exception:
        signal = "unavailable"
    if signal not in qualify.SIGNALS:
        signal = "unavailable"
    with database.Sessions.begin() as db:
        system = ops.lock_work(db)
        row = db.get(InspectionRun, pid)
        d = load(row)
        if not row or d["lease"] != lease or not row.due or row.due <= now():
            return
        if system.stopped or not valid(db.get(identity.Profile, pid), d):
            cancel(row)
            return
        if not visits.group(qualify.product(site)).isdisjoint(json.loads(system.paused)):
            signal = "paused"
        d["pending"].pop(0)
        last = d["results"].get(site, {})
        result = dict(signal=signal, at=now(), previous=last.get("signal"))
        good = signal == ("page_reached" if site in qualify.ENTRY else "form_observed")
        result["last_good"] = now() if good else last.get("last_good")
        if signal in DRIFT and site not in d["quarantine"]:
            d["quarantine"].append(site)
        if good and site in d["quarantine"]:
            d["quarantine"].remove(site)
        d["results"][site] = result
        d["lease"] = None
        row.due = now() + PACE if d["pending"] else now() + 7 * ops.DAY if d["weekly"] else None
        save(row, d)


def inspection_loop():
    while True:
        try:
            tick()
        except Exception:
            print('{"event":"inspection.unavailable"}', flush=True)
        time.sleep(5)


@router.get("")
def status(
    profile_id: str,
    user: auth.User = Depends(auth.current_user),
    db: Session = Depends(get_db, scope="function"),
):
    p = identity.access(db, user, profile_id, owner_only=True)
    run = db.get(InspectionRun, p.id)
    d = load(run)
    active = bool(valid(p, d))
    observations = []
    candidates = []
    for site in qualify.destinations():
        r = d.get("results", {}).get(site, {})
        signal = r.get("signal")
        previous = r.get("previous")
        observations.append(
            dict(
                site=site,
                signal=signal if signal in qualify.SIGNALS else "unchecked",
                previous=previous if previous in qualify.SIGNALS else None,
                review=site in d.get("quarantine", []),
                prior_match=bool(r.get("last_good")),
                proposal="compare_contract" if site in d.get("quarantine", []) else None,
            )
        )
        if eligible(p, d, site):
            candidates.append(site)
    attempts = []
    for row in db.scalars(select(WebVisit).where(WebVisit.profile_id == p.id)):
        details = visits.read(row)
        if details.get("inspection"):
            attempts.append(visits.report(row, details))
    return dict(
        manifest=manifest(),
        destinations=qualify.destinations(),
        resources={
            site: list(rule.scripts)
            for site, rule in visits.PROGRAMS.items()
            if rule.goal == "request" and site in qualify.destinations()
        },
        candidates=candidates,
        pending=d["pending"] if active else [],
        weekly=active and d["weekly"],
        due=run.due if active else None,
        retry_after=max(0, d.get("began", 0) + 900 - now()),
        session=d.get("id") if active else None,
        evidence=dict(manifest=d.get("manifest"), observations=observations, attempts=attempts),
    )


class Listing(identity.Input):
    site: identity.BrokerId
    digest: str
    details: dict[str, str] = Field(max_length=6, repr=False)
    mine: Literal[True]


class Commission(identity.Input):
    profile_id: str
    session: str
    verification: auth.Credentials
    listings: list[Listing] = Field(min_length=1, max_length=4)


@router.post("/commission")
def commission(
    body: Commission,
    user: auth.User = Depends(auth.current_user),
    db: Session = Depends(get_db, scope="function"),
):
    ops.lock_work(db)
    p = identity.access(db, user, body.profile_id, owner_only=True)
    d = load(db.get(InspectionRun, p.id))
    visits.require(user.mfa_enabled and d.get("id") == body.session)
    auth.reauthenticate(db, user, body.verification)
    for item in body.listings:
        visits.require(eligible(p, d, item.site))
        rule = visits.PROGRAMS[item.site]
        visits.require(rule.digest == item.digest)
        row = visits.approve(db, p, rule, item.details, separate=True)
        data = visits.read(row)
        data["inspection"] = body.session
        visits.check(db, row, data)
        visits.save(row, data)
        row.state = "queued"
        db.flush()
    return {"queued": len(body.listings)}
