"""Local-only installation, diagnostics and backup commands. No secrets in arguments."""

import argparse
import getpass
import json
import sys
import time
from pathlib import Path

from sqlalchemy import delete, func, select

from app import auth, backup, demo, registry
from app import db as database
from app import operations as ops
from app.config import settings
from app.db import now
from app.models import Job


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="cmd", required=True)
    user = subs.add_parser("create-user")
    user.add_argument("handle")
    user.add_argument("--admin", action="store_true")
    subs.add_parser("doctor", help="Check local configuration, database, worker and backups")
    subs.add_parser("reset-access").add_argument("handle")
    for command in ("commission", "check", "support", "worker-health", "stop", "has-users"):
        subs.add_parser(command)
    for command in ("backup", "restore", "backup-loop"):
        subs.add_parser(command).add_argument("path", type=Path)
    args = parser.parse_args()
    if args.cmd == "doctor":
        from app import doctor

        sys.exit(doctor.run())
    settings.validate()
    if args.cmd == "backup-loop":
        while True:
            backup.scheduled(args.path)
            print('{"event":"backup.completed"}', flush=True)
            time.sleep(86400)
    with database.Sessions.begin() as db:
        if args.cmd == "restore":
            backup.restore(db, args.path)
            print("Restored with emergency stop active. Review every profile and job.")
            return
        if args.cmd == "backup":
            backup.snapshot(db, args.path)
            print("Created encrypted archive.")
            return
        system = ops.installation(db, create=args.cmd == "commission")
        if args.cmd == "stop":
            ops.installation(db, lock=True).stopped = True
            from app import browser_tasks

            browser_tasks.stop(db)
            database.audit(db, None, None, "operator.stopped")
            print("Emergency stop active. Only an authenticated administrator can resume.")
            return
        if args.cmd == "has-users":
            if not db.scalar(select(auth.User.id).limit(1)):
                sys.exit(1)
            return
        if args.cmd == "worker-health":
            if not system.last_seen or now() - system.last_seen >= 120:
                sys.exit(1)
            return
        if args.cmd in ("create-user", "reset-access"):
            if settings.demo and args.handle.lower() == "demo":
                raise ValueError("Reserved handle")
            if not sys.stdin.isatty():
                raise ValueError("Use an interactive terminal")
            pwd = getpass.getpass("Passphrase (12–256 characters): ")
            if pwd != getpass.getpass("Repeat passphrase: "):
                print("The two passphrases did not match. Try again.", file=sys.stderr)
                sys.exit(2)
            if args.cmd == "reset-access":
                if not system.stopped:
                    raise ValueError("Stop processing before resetting credentials")
                account = db.scalar(
                    select(auth.User).filter_by(username=args.handle).with_for_update()
                )
                if not account:
                    raise ValueError("Unknown account")
                account.password_hash = auth._hash(pwd)
                account.totp = None
                account.last_step = -1
                account.blocked_until = account.failures = 0
                db.execute(delete(auth.WebSession).filter_by(user_id=account.id))
                from app import sending
                from app.identity import Profile
                from app.models import HouseholdInvite, HouseholdMandate

                pid = select(Profile.id).filter_by(owner_id=account.id)
                ops.lock_work(db)
                sending.withdraw(db, db.scalar(pid), account.id)
                db.execute(delete(HouseholdInvite).filter_by(issuer_id=account.id))
                db.execute(
                    delete(HouseholdMandate).where(
                        HouseholdMandate.profile_id.in_(pid)
                        | HouseholdMandate.manager_profile_id.in_(pid)
                    )
                )
                database.audit(db, None, None, "operator.access_reset", account.id)
                print("Sessions revoked. Require fresh MFA enrollment before resuming.")
                return
            try:
                auth.create_user(db, args.handle, pwd, args.admin)
            except ValueError as exc:
                # These messages describe the rule that was missed, never the input.
                print(exc, file=sys.stderr)
                sys.exit(2)
            print("Account created. Sign in to set up your authenticator app.")
            return
        if args.cmd == "commission":
            from app.workflows.store import upgrade_references

            upgrade_references(db, now())
            if settings.demo:
                demo.household(db)
        if args.cmd == "support":
            print(
                json.dumps(
                    dict(
                        version="0.5.0",
                        demo=settings.demo,
                        engine=db.get_bind().dialect.name,
                        controls=settings.controls,
                        stopped=system.stopped,
                        worker_healthy=bool(system.last_seen and now() - system.last_seen < 120),
                        jobs=dict(
                            db.execute(select(Job.status, func.count()).group_by(Job.status)).all()
                        ),
                    )
                )
            )
            return
        users = list(db.scalars(select(auth.User)))
        from app.identity import Profile

        owners = list(db.scalars(select(Profile)))
        active = sum(
            p.authorized and not p.suspended and p.synthetic == settings.demo for p in owners
        )
        healthy = bool(system.last_seen and now() - system.last_seen < 120)
        enrolled = bool(users) and all(u.mfa_enabled for u in users)
        has_admin = any(u.admin for u in users)
        print(
            json.dumps(
                {
                    "database": "ok",
                    "key": "ok",
                    "catalog": registry.coverage(registry.load_catalog())["capabilities"],
                    "demo": settings.demo,
                    "stopped": system.stopped,
                    "controls": settings.controls,
                    "has_administrator": has_admin,
                    "all_adults_mfa": enrolled,
                    "worker_healthy": healthy,
                    "authorized_and_active": active,
                    "household_local_checks_pass": bool(
                        not settings.demo
                        and enrolled
                        and has_admin
                        and healthy
                        and active == len(users)
                        and not system.stopped
                    ),
                    "external_dispatch": "autopilot email" if settings.email else "off",
                },
                indent=2,
            )
        )


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(
            f"Command failed ({type(exc).__name__}). Check settings, permissions, inputs and database readiness.",
            file=sys.stderr,
        )
        sys.exit(1)
