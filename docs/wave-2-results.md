# Wave 2 · measured removal and recovery results

23 December 2026. Base `e97c44a47fead6a9a9ec17d768a2218f6ea19234`
on main after PR 12. Source, dependencies and public observations are pinned
in the [register](brokers/wave-2-sources.md) and [product matrix](brokers/wave-2.md).
No deployment, real submission, real account or commercial comparison.

## Measurement

The acceptance run uses a disposable adult, three browser products, two
separate SMTP destinations, TLS, IMAP and a networkless Chromium renderer.
The runner installs **synthetic** qualification and authentication for a
single test plan. It calls the same dispatcher, visit recovery, courier and
grant paths as workers, with no dashboard or external agent. Time advances
in the test process. These are accelerated observations, not a longitudinal
household trial. The mobile UI and authentication have separate tests.

| Measure | Five selected requests | Separate recurrence test |
| --- | ---: | ---: |
| Selected | 5 | 1 |
| Listings newly discovered and correlated | 1 | 1, then the same record returned |
| Initial writes with fixture acceptance | 4 (two mail, two browser) | 1 |
| Authenticated mail continuation completed | 1 | 1 |
| Listing-specific secondary forms submitted | 1 | 1 |
| Later correspondence | 1 acknowledgment with ticket, 1 broker suppression claim | 0 |
| Independently verified absent | 1 | 1 before the return |
| Automatically resolved transient failures | 0 | 1 HTTP 429 rechecked |
| Additional removal episodes | 0 | 1 accepted, pending new confirmation |
| Unattended verified completions / selected | **1/5 (20%)** | **1/1** for the initial episode |
| Assisted verified completions | 0 | 0 |
| Owner interventions | 1 scripted action (20 per 100) | 0 |
| Open exceptions | 1 changed form | 0 |
| Other initial requests without independent proof | 3 | 0 |
| Unsupported selections, cancellations | 0, 0 | 0, 0 |
| Observed duplicate sends, mistaken matches, wrong disclosures | 0, 0, 0 | 0, 0, 0 |

The scheduled second form is a confirmation, never another selected request.
The distinct mail suppression claim has no independent check. The human
challenge case reached submission only. The changed form stayed blocked as
the mail and other browser work progressed. Active time for an actual owner
was **not measured**. The simulated input call took 0.0422 seconds locally
and 0.0132 and 0.0358 seconds in the two recorded package runs.
These timings exclude time a person spends reading or deciding. No request
was dropped from the denominator. The prior 20- and 32-target tests measure
different workloads. See [coverage](brokers/coverage.md) for counts outside
these fixtures. All live outcome counts are zero.

## Reproduction

Use a disposable Linux checkout with Python 3.12, Node 24, Docker Compose,
Chromium on PATH, ShellCheck and no personal data. Commands assume the
repository root. Test scripts create local keys, listeners and accounts.

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install --require-hashes -r requirements-dev.txt
(cd web && npm ci --ignore-scripts && npm run check && npm run build)
export CHROMIUM_PATH="$(command -v chromium)"
ruff check .
ruff format --check .
shellcheck setup.sh update.sh tools/*.sh
python -m app.registry --backlog > /tmp/fp-wave2-inventory.json
pytest -qs tests/test_wave_two.py tests/test_recurring_listing.py
pytest -q tests/test_request_pilots.py tests/test_route_audit.py
pytest -q
for suite in enrollment household_sharing onboarding planner visit_handoff notification_digests agent_journey autopilot
do
  python "web/tests/$suite.py" || exit 1
done
```

For the actual packaged renderer, use a new `fp-test-` Compose project
with the default reviewed services, outside any real installation. No
browser needs to remain open. The TLS test dispatcher talks to the real
executor/renderer socket via a test bridge. The bridge substitutes local
TLS origins for public egress. The real relay is tested separately.

```sh
export COMPOSE_PROJECT_NAME=fp-test-wave2
./setup.sh --no-account
docker compose ps
docker compose run --rm -T --no-deps migrate alembic check
docker compose exec -T executor python - < tests/renderer_smoke.py
docker compose exec -T executor python - < tests/live_renderer_smoke.py
FP_TEST_PACKAGED_RENDERER=1 pytest -qs tests/test_recurring_listing.py tests/test_wave_two.py tests/test_removal_replay.py
./tools/backup.sh
```

For a rollback drill, keep a separate checkout and tag of the base runtime
and its pre-upgrade encrypted archive. Stop only the disposable project.
In each checkout select a new, unused project name and its corresponding
runtime tag, mount that installation's archives and original keys, then run
`./tools/restore.sh ARCHIVE.fpb` with the actual basename printed by backup.
Check the emergency stop, no authority, absence of live tokens and
`docker compose run --rm -T --no-deps migrate alembic check`.
The [recovery procedure](operations/recovery.md) explains reconciliation
before resuming. A stopped restore correctly shows inactive workers.

## Boundaries and regression evidence

* **A, C, D, F** · `test_wave_two.py` and `test_recurring_listing.py`.
  Match a unique full name, city and state before deriving a permitted
  listing URL. Freeze it for this grant. After confirmation, wait seven
  days. Read the original URL and independently repeat the primary and
  approved alias searches in fresh contexts. Require explicit complete
  empty signals twice, separated by at least 48 hours. Recheck at the
  approved interval. A healthy positive on both the original and primary
  search following verified absence permits another episode. Re-match
  before writing. Negative HTTP results and page ambiguity are inconclusive.
* **B** · `test_request_pilots.py` exercises both exact outbound bodies,
  extra controls, destination changes and wrong listings. Anonymous
  [inspection and commissioning](operations/one-adult-pilot.md) are
  separate. A dispatch, login email or privately reported receipt can
  never establish live removal.
* **E, G** · `test_removal_replay.py`, `test_standing.py`,
  `test_web_fallback.py`, `test_wave_two.py` and `test_reviewed_recovery.py`.
  Exercise competing workers, expiring authority, abandoned claims,
  interrupted admission and confirmation, stale proofs, mailbox reconnect,
  ambiguous and replayed mail, new terms, wrong destinations and sibling
  products. Restore removes one-use state, stops authority and preserves
  holds. These include simulated lease loss and dropped responses, not
  physical power failure during every possible transaction.
* **MCP** · Python MCP SDK 1.30.0 negotiated protocol 2025-11-25 over
  stdio with the actual server and a disposable paired grant. It listed
  pending, advance, adapt, respond and stop. Pending returned paired,
  advance queued the visit, pending returned queued and stop revoked it.
  This smoke exercised no model or vendor account. Local CLI support
  does not establish hosted web or mobile client compatibility.

To repeat the SDK check, leave the project's `.venv` intact. Run
`uv run --no-project --with mcp==1.30.0 python tests/mcp_stdio_check.py`
from the repository root. The optional client runs in a separate Python
environment. The server creates a temporary database with fictional details
and a single-use pairing code. No broker is contacted.

## Installed services and security review

On Linux x86-64, set up the base checkout on an empty PostgreSQL volume,
recorded an encrypted archive, upgraded the same project from source
and created a second archive. Restored the matching old archive with the
old runtime and the upgraded archive with its runtime in separate fresh
projects. Both reported the emergency stop and no Alembic drift. These
were empty installations. The separate populated migration and encrypted
episode tests exercised preservation of existing data.

Built the final runtime and renderer and started all nine services on a
fresh database. Both offline renderer smoke programs and Alembic check
passed. The first packaged replay ran 56 tests. The final package passed
12 additional checks covering monitoring, the mixed plan, removal codes,
worker competition and restored visits. All six public captures
also matched the packaged inspection path with the network response
replaced by the archived HTML. The one actual PeopleFinders public GET
through the relay returned `unreachable`. No live request was sent.

The original suite launched on main passed 1,023 tests. Some development
overlapped that run, so use the separate branch checks for changed paths.
All **1,054 distinct branch test IDs** passed across split runs and retries.
The groups covered 131 agent, 169 reviewed workflow, 204 mail, 430 general,
120 browser and isolation, and four additional restore cases. Four isolation
tests overlapped. Matched these groups against collection. A single rerun
of the 52 affected IDs passed after correcting the extension eligibility
test, aligning the worker clock and reclaiming disposable Docker build
cache. The initial final-image launch had exhausted disk and interrupted
49 fixture setups. A separate sandboxed check could not use loopback.
The same registry, routing and fallback checks passed with loopback access.
All eight web journeys above passed with local SQLite, including mobile
return to an exact task and axe checks. PostgreSQL was used for Compose.
Ruff, formatting, ShellCheck, TypeScript, Prettier, Vite and npm audit
passed. Vite warned about a bundle over 500 kB. No dependency was added.

* The development lock still reports Pillow 13.0.0, CVE-2026-137940 with
  no fix listed. The application image excludes it. The offline converter
  accepts PNG and does not call ImageMath. See [prior
  review](release-qualification.md). Recheck when a fixed version ships.
* Bandit reported no high finding in changed files. Existing warnings
  include the courier heartbeat under the isolated tmpfs and mode 0666
  on a worker socket inside a private volume. Preserve client isolation
  and peer checks. Reassess if volume or container topology changes.
* Reviewed sealed visit and ticket storage, current authority at every
  dispatcher step, provider and product correlation, stale proofs and
  hold preservation. Retained Chrome's existing hosts and digest boundary.
  Pilot URL and site tokens cannot be released to a model or extension.
  No broker assets, private archives or household data are in this change.

## Exceptions and remaining work

Each product's attempted sources, actual access failures and missing steps
are in the [qualification matrix](brokers/wave-2.md). Start with the
[read-only commands](operations/one-adult-pilot.md). Do not repeat a possible
send. Use the matching task in Action Center for the smallest private action.

| Blocker and affected capability | What ran and what remains | Needed |
| --- | --- | --- |
| No live removal qualification | The first-write pilots were replayed locally. The public relay could not reach PeopleFinders. Obtain accessible inspection and one specific consenting adult's approval per product. Validate the first write, issuer, continuation and terminal result. Review a new removal revision before any recurring use. | Access, owner authorization, external evidence, engineering |
| No verified listing-equivalent fallback | Compared role contacts and superseding directory advice. Existing fallback requires a reviewed same-action scope and definite non-dispatch. Obtain product-specific confirmation of equivalence before adding a mapping. | External evidence |
| Discovery and recurrence limited to controlled contracts | Demonstrated primary search, one alias and the same URL, one active visit per adult/product. Need real search, pagination and healthy negative specimens. Multiple simultaneous listings, new-URL returns and multiple aliases need independent binding, reservations and evidence. | Access, engineering |
| Additional broker demands | Deterministic tickets, conflicting replies and partial requests are intercepted. Existing routine reminders remain scoped. No general reply can introduce an alternate recipient, progressively disclose extra data or authorize a new attestation. Qualify each additional channel and minimum field set. | External evidence, engineering, new consent if scope changes |
| Residual human exceptions | A live challenge resumed without reapproval. A missed deadline or changed form cannot reuse lost browser state. The authenticated link is available inside the private queue. Push remains generic. A private receipt closes a reminder but keeps its hold. Further reconciliation needs reliable broker or provider evidence. | External evidence, engineering |
| Monitoring and fleet maintenance | Current dispatch and contact diffs, dated recipes and explicit public probes catch selected changes. No continuous live drift feed or provider integration for automatically reconciling ambiguous sends. Add reviewed low-rate observations and provider-specific status evidence. | Access, engineering |
| External agents and deployment | Real local SDK pairing and controlled Chrome contracts ran. Hosted clients, a real mail provider, public challenge behavior and a physical ARM64 install were not exercised. Use approved clients, a test mailbox and a separate ARM64 runner. | Access, external evidence |
| Measurement | One mixed test and accelerated time. No real human time series, independent cross-service comparison or commercial parity evidence. Measure active time and every selected request in a consented longitudinal trial. | Owner authorization and observations |
