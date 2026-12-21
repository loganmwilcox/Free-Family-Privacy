#!/bin/sh
# Exercise only a disposable Compose demo. One real database restart, no data destruction.
set -eu
: "${COMPOSE_PROJECT_NAME:?Select a disposable fp-test-* project}"
case "$COMPOSE_PROJECT_NAME" in
  fp-test-*|fp-phase1-check) ;;
  *) echo "Use a disposable fp-test-* project" >&2; exit 2 ;;
esac
export COMPOSE_FILE=compose.yaml:compose.demo.yaml
docker compose exec -T api python - <<'PY'
from app import db, operations
from app.config import settings
settings.validate()
if not settings.demo: raise RuntimeError("Demo only")
with db.Sessions() as s:
    if operations.installation(s).stopped: raise RuntimeError("Stopped")
PY
docker compose stop worker
trap 'docker compose start worker >/dev/null' EXIT
before=$(docker compose exec -T api python - <<'PY'
from sqlalchemy import select, func
from app import db, scheduler, auth
from app.config import settings
from app.models import Report, Job, Domain
from app.identity import Profile
settings.validate()
with db.Sessions.begin() as s:
    t=db.now()
    p=s.scalar(select(Profile).join(auth.User).filter(auth.User.username=="demo"))
    assert p.synthetic and p.authorized
    job=s.scalar(select(Job).filter_by(profile_id=p.id,kind="report"))
    job.due_at=t-1000
    ticket=scheduler.claim(s,t)
    assert ticket[0]==job.id
    # The claiming process exits between a durable lease and the first work step.
    # Accelerate only the test lease clock. Do not act on the claim.
    job.lease_until=t-1
    s.get(Domain,scheduler._domain(job)).available=t-1
    print(s.scalar(select(func.count()).select_from(Report).filter_by(profile_id=p.id)))
PY
)
docker compose restart db
docker compose up --wait -d --no-build db
docker compose start worker
docker compose exec -T api python - "$before" <<'PY'
import sys,time
from sqlalchemy import select, func
from app import db, auth
from app.models import Report, Job
from app.identity import Profile
for _ in range(40):
    with db.Sessions() as s:
        p=s.scalar(select(Profile).join(auth.User).filter(auth.User.username=="demo"))
        job=s.scalar(select(Job).filter_by(profile_id=p.id,kind="report"))
        if job.status=="pending" and job.last_run and not job.lease:
            assert s.scalar(select(db.Audit.id).filter_by(event="job.recovered",target=job.id))
            count=s.scalar(select(func.count()).select_from(Report).filter_by(profile_id=p.id))
            assert count==int(sys.argv[1])+1
            print("PASS · PostgreSQL restart, expired lease recovery, exactly one new report")
            break
    time.sleep(1)
else:
    raise RuntimeError("Job did not recover")
PY
trap - EXIT
