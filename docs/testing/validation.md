# Testing and local development

All demonstrations use dedicated synthetic data. Use a separate checkout, Docker project and private storage. Never reuse a household database, account, document or key. No real domain is an authorized test destination. Keep debugging traces, logs and captures outside the repository.

## Clean environment

Use Linux, Python 3.12, Node 24, npm, a current Chromium and Docker Compose v2. Run commands from the repository root as a non-root user. The browser scripts use `CHROMIUM_PATH`, the system Chromium or the browser installed with Playwright. For a missing browser, install it with `.venv/bin/python -m playwright install chromium`. Package installation and advisory checks require network access to development services.

```sh
umask 077
python3.12 -m venv .venv
.venv/bin/python -m pip install --require-hashes -r requirements-dev.txt
(cd web && npm ci --ignore-scripts && npm run check && npm run build)
.venv/bin/ruff check app tests tools migrations web/tests
.venv/bin/ruff format --check app tests tools migrations web/tests
.venv/bin/pytest -q
.venv/bin/python web/tests/enrollment.py
.venv/bin/python web/tests/onboarding.py
.venv/bin/python web/tests/notification_digests.py
.venv/bin/pytest -q -s tests/test_browser_tasks.py -k reference_client_batch
.venv/bin/python web/tests/autopilot.py
.venv/bin/python -m app.registry
```

`tests/test_isolation.py` tries every API route as another adult. Add each new route there or the suite fails. CI also runs a clean Compose install, an in-place upgrade from merged 0.5.0 with synthetic data, the browser journeys on the upgraded installation, worker recovery, and restores of the old archive with both versions.

An alternative tested installer is `uv venv --python 3.12` followed by `uv pip sync --require-hashes requirements-dev.txt`. The two requirements locks include all transitive versions for the supported environment. Review regenerated locks, upstream notices and image digests before accepting upgrades.

The Python tests include SQLite migrations, replay and rollback, API authorization and transaction failures, consent and account isolation, matching, multiple listings, consent changes, reappearance, controller-level deduplication, mail and AI failures, scheduler recovery, encrypted backup, document handling and an intercepted browser fixture. The browser fixture forbids real navigation, scripts and service workers. The separate enrollment test starts ephemeral local HTTPS in household mode with generated credentials. It checks the MFA barrier, protected cookies, fresh TOTP, minimized state, explicit vault reads and leaving the vault.

## Full stack regression

Use a new checkout with a new demo key directory and **new** `fp-test-*` project for each run. Reusing an old volume may invalidate the expected initial states. Both override files and environment variables must remain in scope in this shell. A successful command against production data would violate the test boundary.

```sh
umask 077
export COMPOSE_FILE=compose.yaml:compose.demo.yaml
export COMPOSE_PROJECT_NAME=fp-test-$(date -u +%Y%m%d%H%M%S)
export FP_PORT=3102 FP_TAG=check FP_DEMO_TAG=check FP_DEMO_AGENTS=true
export FP_UID="$(id -u)" FP_GID="$(id -g)"
python3 -m app.bootstrap --directory .private/demo
mkdir -p backups/demo .private/captures
docker compose config --quiet
docker compose build --no-cache api
docker compose --profile backup up -d --wait --no-build
docker compose --profile backup ps -a
docker compose run --rm -T --no-deps migrate alembic check
docker compose exec -T api python -m app.cli check
base="http://127.0.0.1:$FP_PORT"
.venv/bin/python web/tests/accessibility.py "$base"
.venv/bin/python web/tests/removal.py "$base" --out .private/captures
.venv/bin/python web/tests/browser_flows.py "$base"
.venv/bin/python web/tests/privacy_operations.py "$base"
.venv/bin/python web/tests/listing_import.py "$base"
.venv/bin/python web/tests/browser_tasks.py "$base"
.venv/bin/python web/tests/agent_stack.py "$base"
./tools/backup.sh
./tools/support.sh
./tools/demo-recovery.sh
.venv/bin/python web/tests/household_stack.py
```

If an enterprise CA is needed for builds, substitute the Docker build described in [installation](../deployment/install.md) with the same tag as `FP_TAG`. The last test requires the image, Postgres and Nginx already in the default local Docker engine. It creates its own random project, ephemeral keys and private TLS endpoint, mounts PostgreSQL storage in RAM and removes the test containers on exit. It uses household settings with two generated test accounts. No household configuration or demo cookies are carried in.

The demo intentionally fails the **household** readiness check. Confirm a live worker, a matching catalog and the absence of a dispatcher. The separate household test requires a positive local readiness check with two individually enrolled and consenting adults.

| Exercise | Required evidence |
| --- | --- |
| Browser removal | Strong synthetic match, exact disclosure preview, owner approval, a receipt, confirmation without proof, two separated original-plus-fresh checks, a replacement URL and one repeat submission |
| Browser flows | Real UI interaction with review guidance, minimized export, report preview, duplicate detection, rollback, delegation and voluntary drafting |
| Accessibility | Nine destinations and two dialogs in light desktop and dark mobile, plus responsive width checks and no automated WCAG 2.1 A/AA violations |
| Worker recovery | The script stops only a selected test worker, claims a report with a process that exits, expires the lease, restarts PostgreSQL and asserts one recovery event and one new report. Use after a fresh run. |
| Restore | Follow [recovery](../operations/recovery.md) with a different project, the same image, keys, mode and a new empty database. Verify the stop, suspended subjects, dropped sessions, revoked grants and expected record counts. |

Stop the demo with `docker compose --profile backup down`. Stop the separate restored database with its explicit project name. Keep encrypted archives and retained Docker volumes under the test storage policy. Do not start both copies as active households.

## Fast development loop

For a disposable single-worker SQLite development session, first build the frontend above. Use an empty directory and keep the following settings in the process environment only.

```sh
umask 077
export FP_DEMO=true FP_RECURRING=true FP_SECURE_COOKIE=false FP_CONCURRENCY=1
export FP_ORIGIN=http://127.0.0.1:3100
export FP_DATABASE_URL=sqlite:///.private/dev/demo.sqlite3
export FP_KEY_FILE=.private/dev/vault.key FP_BACKUP_KEY_FILE=.private/dev/backup.key
python3 -m app.bootstrap --directory .private/dev
.venv/bin/alembic upgrade head
.venv/bin/python -m app.cli commission
.venv/bin/python -m app.scheduler &
worker=$!
trap 'kill "$worker" 2>/dev/null || true' EXIT
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 3100 --no-access-log --no-proxy-headers
```

Run `npm run watch` in `web` for incremental front-end work. Refresh the loopback application after a build. Exit the development shell to terminate the worker. Never use this shared HTTP configuration for real information.

## Agent checks

```sh
.venv/bin/python -m pytest -q tests/test_agent_browser.py tests/test_browser_tasks.py
.venv/bin/python web/tests/agent_journey.py
```

The first holds the adversarial cases: hostile pages, stolen and replayed codes, probing, crashes and forged results. The second hands a list to a scripted agent on a phone-sized screen and counts every human action. Pinned hostnames resolve to a local TLS server. A failure here must never be debugged against a real site.

To connect a real client safely, start a [demo installation](#full-stack-regression) with `FP_DEMO_AGENTS=true` and add `--project` with the demo's Compose project name to `tools/agent.sh serve`.

## Household operations checks

On the isolated demonstration installation, run the following after the existing browser flows. This modifies synthetic data and blocks off-origin browser requests.

```sh
.venv/bin/python web/tests/privacy_operations.py http://127.0.0.1:3100
.venv/bin/python -m pytest -q tests/test_discovery.py tests/test_privacy_operations.py tests/test_autopilot.py tests/test_backup.py tests/test_scheduler.py
```

The browser check covers keyboard controls, restricted results, schedule changes, screenshot storage and deletion, four engine guides, index checks, quarterly PDF download and five additional axe views. The household stack drill enables MCP and agent forms for isolated accounts, calls the read-only server, then runs the confined browser over the real Docker pipe against a local TLS site. It revokes access and checks owner-only reports through HTTPS. It expects the prebuilt image, cached database and gateway images, and a local Docker context. Keep real email and other provider settings disabled.

For upgrade tests, start the prior release on an isolated PostgreSQL volume with synthetic input, save a logical archive, stop the old workers, then run the new migration and commission service. Verify `alembic check`, current revision, profile stops, evidence expiry, pending deadlines and a healthy worker. Rehearse a separate clean restore with the same private test keys. Use the [owner acceptance procedure](../operations/privacy-operations.md#separate-owner-acceptance) for anything beyond fixture qualification.

## Security review

Review [the threat model](../security/threat-model.md), [independent review](../security/independent-review.md) and [account review](../security/auth-review.md). In a trusted development environment use current advisory data and inspect the final artifact.

```sh
(cd web && npm audit --audit-level=moderate)
uvx pip-audit --disable-pip --no-deps -r requirements-dev.txt -s pypi
uvx bandit -q -r app tools -lll
git diff --check
git status --short
```

The Python advisory command reads the fully resolved lock. The static scan selects high-severity findings. Neither evaluates OS packages, application logic, upstream service behavior or browser accessibility for every user. Record failures and warnings with exact dependency versions and synthetic reproduction steps.

## Post-0.5 additions

Run the full suite on a stable working tree. Use a separate checkout of
`0199f59fe2565bff04eed3962a37e7cb886b726e` for the previous release.
After the frontend build also run the following local checks.

```sh
.venv/bin/python -m pytest -q -s tests/test_reviewed.py tests/test_reviewed_recovery.py tests/test_reviewed_stack.py
.venv/bin/python web/tests/planner.py
.venv/bin/python -m tools.build_planner
.venv/bin/python -m app.registry --backlog
```

For the PostgreSQL upgrade use a clean synthetic database and independent
temporary keys. Run `alembic upgrade head`, `python -m app.cli commission`
and `python -m app.cli backup OLD.fpb` on the prior checkout. Stop old
processes. Run the first two commands and `alembic check` on the new checkout
and compare counts. In two additional empty databases migrate to each
checkout's head and run `python -m app.cli restore OLD.fpb` using that version
and the original temporary keys. Confirm stopped state in each. Use only a
disposable copy to test `alembic downgrade f502e6a12bd3`.

For one-approval coverage build the web client first and run the focused
regression below. The mobile test requires the pinned axe package and uses
an intercepted local test tab. Keep the browser test switch isolated.

```sh
.venv/bin/pytest -q -s tests/test_reviewed.py -k 'twenty or manifest or mobile or check or parent'
```

Also [verify the packaged renderer](../operations/reviewed-removals.md#verify-the-packaged-renderer)
on a clean synthetic installation. The test must exercise the production
sandbox, dispatcher and renderer sockets. The dispatcher supplies the
synthetic page directly. No real host or personal data is needed. Check
that the renderer sees only loopback and has no credentials. Removing the
renderer must cause a refusal without a local browser launch. Test both the
default setup and the optional profile before changing a database. In either
case setup stops any running reviewed services before migration.

## Post-merge route audit and replay

Use only the synthetic checkout described above. The
[results](../route-replay.md) distinguish fixture milestones from provider
and live evidence. Keep the received evidence archive outside the checkout.
Read its README, route notes, suggested patch and scripts before use. Never
run retrieved code as part of the application or the weekly job.

### Offline workflow review

Use a private temporary directory. The author command forks a recipe to
standard output, increments the revision and removes previous review dates
and mail equivalence. Never place drafts in the release directory. The
replay command accepts only named repository suites. It cannot run a
supplied JSON program or make its result eligible for release.

```sh
umask 077
scratch=$(mktemp -d)
file=app/catalog/web/intelius.recipe.json
.venv/bin/python -m tools.web_recipe schema > "$scratch/schema.json"
.venv/bin/python -m tools.web_recipe validate "$file"
.venv/bin/python -m tools.web_recipe explain "$file"
.venv/bin/python -m tools.web_recipe author "$file" > "$scratch/draft.json"
.venv/bin/python -m tools.web_recipe diff "$file" "$scratch/draft.json"
.venv/bin/python -m tools.web_recipe replay login
.venv/bin/python -m tools.web_recipe replay removal
.venv/bin/python -m tools.web_recipe replay standing
.venv/bin/pytest -q tests/test_route_evidence.py tests/test_route_audit.py tests/test_web_recipe.py
.venv/bin/python -m app.registry --backlog > "$scratch/current.json"
```

For each change retain a previous public inventory privately and run
`python -m tools.route_audit PREVIOUS.json CURRENT.json`. Review every
changed product, including new scope metadata on the first comparison.
The command fails on a lost step or qualification. A weekly test also
checks each previously eligible product and capability individually.
The release data and all operations remain unchanged by the comparison.

The separate `python -m tools.health_diff EARLIER.json LATER.json` accepts
offline snapshots of public facts, with a nonempty `rows` array. See
`tools/health_diff.py` for the strict schema. Supply one unique site per
snapshot, an ISO date, state and SHA-256 source fingerprint. Available
records also require the reviewed destination fingerprint. Compare optional
normalized hashes of redirects, contact, MX, required controls, binding
agreements and receipt separately from advisory wording. Provider outages,
access failures, missing records and stale observations are inconclusive.
A changed public fact is a review item only. The comparator has no network
access path, credentials, PR writer or installer. CI exercises simulated
observations. Production retrieval and trust infrastructure remain pending.

### Packaged renderer with controlled services

Use a dedicated, empty project. If a development network requires a build
CA, set `FP_BUILD_CA` to the trusted PEM bundle according to setup instructions.
Leave certificate validation enabled. The test bridge requires an explicit
test project name. The renderer connects only to its production Unix socket.
The dispatcher, test TLS origins and mailbox are on the test host. The
controlled relay resolves fixture addresses locally. Logical broker names
in tests are never network destinations.

```sh
export CHROMIUM_PATH=/usr/bin/chromium
export COMPOSE_PROJECT_NAME=fp-test-scoped
./setup.sh --no-account
docker compose run --rm --no-deps -T migrate alembic check
docker compose exec -T renderer python -c 'import os,socket; assert os.getuid()==11001 and socket.if_nameindex()==[(1,"lo")] and not any(k.startswith("FP_") for k in os.environ)'
docker compose exec -T executor python - < tests/renderer_smoke.py
docker compose exec -T executor python - < tests/live_renderer_smoke.py
FP_TEST_PACKAGED_RENDERER=1 .venv/bin/pytest -q -s tests/test_reviewed.py -k '32_target or test_journey or mcp_and_handoff or twenty or reviewed_mobile_plan'
FP_TEST_PACKAGED_RENDERER=1 .venv/bin/pytest -q tests/test_removal_replay.py tests/test_standing.py
./tools/backup.sh
docker compose down
```

In a second, fresh project use
`COMPOSE_PROJECT_NAME=fp-test-recovery ./tools/restore.sh ARCHIVE_BASENAME.fpb`
with the encrypted synthetic archive. Confirm processing remains stopped,
check the restored schema, then stop the recovery project. Never reuse a
household project name. Run the mobile comparisons with
`python web/tests/agent_journey.py --six-sites` followed by
`python web/tests/agent_journey.py`. The six-site test excludes ThatsThem
only to hold the workload constant. Neither changes runtime eligibility.
The timers cover Playwright input operations, excluding separately counted
terminal handoffs, worker waits, verification waits and the time a person
would spend reading or deciding.
