# Free Family Privacy development report

22 December 2026 · Branch `codex/reviewed-removal-plans` · **Integration-tested, pending external qualification**

The app can take an approved listing through a script-free browser form, a
correlated email link and dated observations on controlled services. All
identities were fictional. No live broker, provider, model or household took
part. No deployment or application release occurred. There is no real-world success
rate. At the PR #6 merge the browser was disabled and its release workflow index was empty. See the [subsequent packaging and inspection work](operations/reviewed-removals.md) for the current state.

- [Run the demonstration, recover interrupted work and plan a later authorized pilot](operations/reviewed-removals.md)
- [Use or rebuild the offline planner](operations/planner.md)
- [Reproduce the test environment](testing/validation.md)
- [Read the trust boundaries](security/threat-model.md) and [agent disclosure](privacy/agent-disclosure.md)

## What the adult sees

**Handle my removals** appears in the Action Center when the built-in path
is configured. Review the listing, destination and fields. Select any offered
confirmation and monitoring separately. The first two arrivals still need
supervision. Subsequent approved lists can run without a model. The other
choices remain available. Removal history separates submission, confirmation
and dated checks. A challenge leaves an exception and other work continues.

The built-in path currently needs an operator-supplied private worker. The
test harness drives the production dispatcher and browser, supplies test rules,
redirects name resolution to local servers and controls the clock for later
observations. It permits the test HTTPS certificate and runs the controlled
browser without Chromium sandboxing. The separate sandboxed Docker exercise
covers the existing personal-agent path. It does not qualify a packaged
built-in worker.

## Controlled integration results

All figures exclude the two commissioning arrivals. An accepted request
requires the exact form receipt. Completion also requires the applicable
confirmation. Each selected listing stays in the denominator.

| Measure | Local three-task run | Scripted MCP run | Local 20-target run |
| --- | ---: | ---: | ---: |
| Selected | 3 | 3 | 20 |
| Form POSTs / accepted | 2 / 2 | 2 / 2 | 18 / 18 |
| Required links completed | 1 / 1 | 1 / 1 | 1 / 1 |
| Completed without per-site help within the approved lists | 2 / 3 | 2 / 3 | 17 / 20 |
| Assisted completions | 0 | 0 | 1 |
| Open challenges | 1 | 1 | 0 |
| Cancelled / held for overlapping mail | 0 / 0 | 0 / 0 | 1 / 1 |
| Uncertain deliveries / duplicate POSTs / email fallbacks | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 |
| Listings with two separated direct absences / later returns | 2 / 2 monitored, both returned | Not exercised | Not exercised |

### One approval across two sessions

The original 20-target test required two approvals and an explicit resume.
The updated test signs the complete ordered list once. Sessions cover 16
and four sites, with 32 and eight attempt slots respectively in this run.
The same approval, original deadline, revocation and profile apply throughout.

| Controlled scenario | Accepted / selected | Completed without help | Assisted | Later owner actions in the app |
| --- | ---: | ---: | ---: | --- |
| Clear forms | 20/20 | 20/20 | 0 | None |
| 390 px mobile review with private check | 20/20 | 19/20 | 1 | Open the check |
| Interrupted worker, challenge, cancellation and mail conflict | 18/20 | 17/20 | 1 | Cancel one target and open the check |

Each run completed its one required delayed confirmation, with zero duplicate
POSTs, uncertain deliveries or email fallbacks. There were no unresolved human
checks. In the interruption test an abandoned pre-disclosure claim was recovered
only after expiry and its stale proof failed. The held and cancelled targets
remained in the denominator. No observations were scheduled to run during
these short benchmarks.

The mobile run used one password and authenticator review, two private worker
processes, a user-opened test tab and a simulated successful check at the
controlled site. After closing the dashboard, the worker matched the result,
reopened the exact form and obtained fresh admission. No browser answered
a challenge. The interrupted run also exercised a pending status before
success. The tests cover mismatched references, form drift, stale proofs,
expiry, revoked consent, broker pause, a redirect, exhausted polling, workflow
change and global stop between offline fill and admission.

Post-approval app interventions per ten selections were 0, 0.5 and 1.
Counting the simulated private verification as one further intervention gives
0, 1 and 1.5. Actual challenge gestures, duration and median active owner time
remain unmeasured. A generic challenge without a separate reviewed verification
and status contract still needs explicit reconciliation.

The MCP client could only advance the queue and see status. A field request
and a caller-supplied URL failed. Responses excluded the identity canaries,
listing, receipt reference, pairing secret and link token. The independently
authorized local worker handled the confirmation. No AI model was involved.

### Three-task network record

All hosts below were local TLS stand-ins. Query values, listing identifiers
and submitted values are omitted. The fixture checked both POST bodies for
exactly the approved listing and email. The worker closed before two copies
of one message reached the TLS inbox. A new browser used one confirmed link.
There were zero submission or confirmation retries.

| Order | Logical host and observed request | Result |
| --- | --- | --- |
| 1–2 | `www.fastpeoplesearch.com` GET `/removal`, POST `/suppress` | Receipt, awaiting email |
| 3 | `www.peoplefinders.com` GET `/opt-out` | Challenge, no POST |
| 4–5 | `www.usphonebook.com` GET `/removal`, POST `/suppress` | Receipt |
| 6 | `www.fastpeoplesearch.com` GET `/confirm?token=[redacted]` | Matching receipt reference, confirmation completed |
| 7–8 | `usphonebook.com` then `fastpeoplesearch.com` GET `/listing/[redacted]` | Day 7, absent once |
| 9–10 | Same two GETs | Day 10, repeated absence |
| 11–12 | Same two GETs | Day 31, found again |

The approved offsets were days 7, 9 and 30. The last two worker ticks ran
late in simulated time. Direct checks concern one URL. Fresh independent
discovery remains necessary for verified public absence. **Zero deletions
were verified.**

### Observation accuracy on invented pages

The direct listing corpus v1 has one template and 13 labeled pages.
Rows are expected states and columns are actual states.

| Expected | Visible | Absent | Unknown |
| --- | ---: | ---: | ---: |
| Visible | 1 | 0 | 0 |
| Absent | 0 | 1 | 0 |
| Unknown | 0 | 0 | 11 |

Recall was 1/1 for each definitive label. Wrong records, conflicting markers,
dead pages, soft 404s, redirects, scripts, consent walls, challenges and outages
stayed unknown. This narrow corpus cannot estimate person matching accuracy,
shared controller behavior or real-world recall.

### Other regression evidence

The six-site mobile personal-agent journey still took 9 actions to start
discovery, 36 to confirm six listings, 17 for two supervised requests and 10
for the remaining four. All four counts match the supplied baseline. Account
setup took seven additional actions. The second pass took 164 seconds after a first run of
155 seconds. These timings
are not an estimate of human effort.

## Tests and reproduction

### Second pass checks

| Scope | Passed | Failed | Skipped |
| --- | ---: | ---: | ---: |
| Full local pytest at the initial PR revision | 736 | 0 | 0 |
| Planner import, isolation, route book, registry and export tests | 81 | 0 | 0 |
| Final reviewed executor tests in two complementary selections | 7 + 35 | 0 | 0 |

The full run took 766 seconds. The focused checks cover the subsequent
changes and overlap the full run. The final tree collects 739 tests. One
Starlette httpx deprecation warning remains. The initial catalog integration
run exposed a product ID longer than the form-control limit. Reusing the
application’s product ID type fixed it. All affected cases passed on rerun.
Python lint and format, TypeScript, Prettier and the production web build
passed. The public planner files and backlog reproduced unchanged.

```sh
.venv/bin/python -m pytest -q
.venv/bin/python -m pytest -q tests/test_planner_import.py tests/test_isolation.py tests/test_routes.py tests/test_registry.py tests/test_export_discovery.py
.venv/bin/python -m pytest -q -s tests/test_reviewed.py -k 'manifest or twenty or parent or mobile or broaden'
.venv/bin/python -m pytest -q tests/test_reviewed.py -k 'not (manifest or twenty or parent or mobile or broaden)'
```

The clean-install and upgrade, recovery and rollback jobs on the first PR
revision passed in GitHub Actions. The later changes add planner import and
use the production destination resolver in the 20-target tests. The tests
supply controlled rules for four existing form routes and 16 additional
products at exact guided catalog addresses. Browser requests still terminate
at local servers. Changing an endpoint or adding a sibling invalidates the
additional route. The helper and personal-agent route counts are unchanged.

The offline planner produced a real encrypted draft. The full app rejected a
tampered copy, then decrypted the original locally, rebuilt the same voluntary
letter from the public projection, and opened the selected broker record.
The 390 px preview passed automated axe checks. The test inspected outbound
requests for canaries and confirmed no data mutation or transfer of approvals.
The six-site agent benchmark repeated its prior action counts. Managed Chromium
still blocked file navigation. The offline loopback check passed.

### First pass regression evidence

Use the pinned dependencies, separate database and synthetic keys in
[validation](testing/validation.md). For a checkout restricted by `umask 077`,
the Docker users needed read or execute access to the public files
`deploy/roles.sh`, `deploy/database.sh` and `deploy/nginx.conf`. The build used
the documented CA secret. Keep private files restricted.

| Check | Result |
| --- | --- |
| Clean merged base | 660 passed, 0 failed, 1 skipped while web assets were unavailable. The skipped dependent browser journey passed separately after installation |
| Branch full pytest | 699 passed, 0 failed, 0 skipped in 433.48 s. One Starlette warning about the deprecated httpx test client |
| Final removal tests after test-only additions | 27 passed, 0 failed, 0 skipped. Includes the new corpus and advisory change after fill |
| Final revocation matrix | 42 passed, 0 failed, 0 skipped, 51 deselected. Seven stop conditions across removal POST and both discovery methods, before and after a challenge handoff |
| Python lint and format, TypeScript, Prettier and Vite build | Passed |
| Enrollment, onboarding, notification digests and mail | 4 passed, plus the local TLS Autopilot journey repeated successfully on PostgreSQL 17 |
| Clean Compose demo | 7 browser scripts passed, including 24 accessibility views without automated WCAG 2.1 A/AA violations, backup and a separate recovery drill |
| Recovery | Interrupted report worker and restarted PostgreSQL. Exactly one recovered report |
| Private synthetic installation | Passed private TLS, two MFA accounts, owner isolation, Docker browser, MCP, revocation, reports, stop and readiness |
| Offline planner | Loopback load, offline reopen, stale warning, cache inspection, keyboard, mobile and desktop axe, clipboard, generic calendar and encrypted round trip passed. Managed Chromium blocked direct file navigation. One file-mode check skipped |
| Action Center | Review at 390 px passed automated axe checks. No manual screen reader assessment |

The first pass collected 722 cases. The full run and the two focused reruns
cover those cases with overlap. The 23 new tests came after the full run.
The Docker demo used an intermediate build. After the final application
changes the image was rebuilt and the isolated two-account test passed
again. The temporary services were shut down. A release image remains outstanding. The static planner
was tested over loopback. Browser installation prompts and cross-platform
installers were not qualified.

After the clean environment and full-stack commands, reproduce the focused
checks and local artifacts from the root.

```sh
.venv/bin/python -m pytest -q -s tests/test_reviewed.py
.venv/bin/python -m pytest -q tests/test_agent_browser.py -k revocation_between_fill
.venv/bin/python web/tests/agent_journey.py
.venv/bin/python web/tests/planner.py
.venv/bin/python -m tools.build_planner
.venv/bin/python -m app.registry --backlog > backlog.json
```

To repeat mail on PostgreSQL, supply `FP_TEST_DATABASE_URL` through the
environment for an isolated empty database and run
`.venv/bin/python web/tests/autopilot.py`. Keep the connection string private.

### Schema and rollback

Migration `f503c0de0001` follows `f502e6a12bd3` and adds the browser
follow-up table. On PostgreSQL 17 the actual merged base was migrated,
commissioned and backed up before upgrading. The new schema passed
`alembic check`, downgrade and re-upgrade. Restoring that archive separately
into the previous and current schema produced two profiles, 22 cases and
two tasks each. Both copies started stopped. Never roll back an active
installation by simply dropping history. Use the matching old archive and
reconcile later actions. Usable email handles are excluded from backups.

## Catalog and remaining engineering

The bundled release contains 2,161 entries. 1,345 have a route. The 977
distinct mail contacts cover 1,110 entries. All 246 guided rows appear
under 179 exact URL strings covering 257 products. The channels overlap.
The weekly read-only workflow tests the bundled data without fetching sites.
The generated JSON includes candidate mail IDs, step coverage, gaps and next
tests. Missing dates and test evidence are left unknown. No candidate is
preapproved for fallback.

| Primary gap | Product rows |
| --- | ---: |
| Missing adapter | 233 |
| Shared scope unresolved | 15 |
| Missing receipt workflow | 6 |
| Missing record selection | 2 |
| Unapproved fields | 1 |

Historical challenges no longer remove TruePeopleSearch or FamilyTreeNow
from search. A current challenge stops that step. This brings the controlled
research and discovery inventory from 12 to 14, with seven helpers and six
personal-agent forms unchanged. Sixteen products have local discovery tests.
These figures do not establish live capability. Neither affected household
counts nor time savings by integration are available. The actionable next
group is the six existing form implementations, where field entry already
has controlled coverage. Shared product authority still needs independent
evidence, including Spokeo and its sibling. The real stale-route rate is
unknown.

### Release holds

1. Independently review authorization, provider-added mail headers and the
   browser boundary. The private launcher proof rejects a client that merely
   claims confinement. A trusted launcher and host remain assumptions. Package
   and isolate the new worker, then repeat the entire journey in that image.
   The built-in path needs separately reviewed, revision-specific rules.
2. Extend parent approvals to mixed operations and other execution modes.
   Add more reviewed handoff contracts, a cross-channel exception inbox and
   explicitly equivalent, authorized fallback before dispatch. Preserve
   the hold after ambiguous delivery.
   Actual completion at an external verification service, hosted MCP and
   real models remain untested.
3. Expand per-listing and controller scope, multi-step forms, independent fresh
   discovery, correlated rechecks and labeled matching corpora. Extend stop,
   race, restored-state, canary and failure tests across all entry points.
   The current tests cover selected boundaries. They do not prove every
   interleaving or all disclosure surfaces.
4. Implement signed independent catalog updates, rollback and revocation.
   Complete provider-specific Outlook OAuth and Proton Bridge work. The
   offline audit establishes no live site health or provider compatibility.
5. Finish the native CLI and installers, complaint
   evidence packages, reviewed jurisdiction and localization coverage and
   the separate account deletion directory. No legal deadline is inferred
   by the planner.
6. Obtain explicit authorization for any later pilot. Apply the
   [pilot procedure](operations/reviewed-removals.md) only after independent
   review. No production success claim or subscription recommendation follows
   from these tests.

## PR review follow-up

[CI at c57f8ff](https://github.com/loganmwilcox/Free-Family-Privacy/actions/runs/51073780166) passed 739 tests, clean installation, upgrade, recovery and rollback.
Further regression cases cover passive automation notices mentioning terms, a real agreement in the same paragraph, conflicting confirmation links and revocation during a visit. See the current PR checks for the updated total. These tests use controlled services only.

### Second review of the branch

The review ran new cases against `e242162` before changing it. These defects
were reproduced, fixed and covered in `tests/test_reviewed_recovery.py`.

- Most passive notices still stopped a form. Any use of "terms" or "behalf"
  outside one fixed sentence did, as did a notice on a receipt page. Conversely
  an attestation such as "you confirm you are not a bot" and a new disclosure to
  third parties did not stop it.
- One supervised form held the dispatcher for up to five minutes. Other adults'
  approved lists and email links waited behind it and could expire.
- A site outage, or a worker lost after filling and before admission, ended the
  task instead of using its approved second attempt.
- Mail sent before the receipt was recorded was refused, or passed over if the
  courier had already read that far.
- A mailbox failure or reconnection also cancelled the separate listing checks.
  A changed policy ended a pending confirmation without telling the adult. A
  final check that still showed the listing left no task.

The full local run passed 802 cases, 59 of them new. The first CI push failed one
older test that searched random record IDs for the letters `abcd`. It now checks
the whole synthetic password and the groups that cannot be hexadecimal.

**What the 20-target figures count.** Twenty different logical hosts answered
with an exact receipt from one local server. Four use existing form routes. The
other 16 use catalog addresses with rules, controls and pages invented by the
test. All 20 forms share one template. Only one of the 20 needs an email link.
Two earlier supervised arrivals are excluded. The clock is advanced and the
human check is a page swap. The runs show dispatch, budgets, fencing and
recovery. They show no broker compatibility, matching or deletion.

**At the PR #6 merge.** The standalone planner, its preview in the
app and the backlog report. The built-in browser cannot run. Its rule index is
empty, no Compose service starts it, and the image omits `tools/` and Chromium,
so `app.executor` does not import there. The coordinated mode would start that
browser inside the `api` container, which has no internet route by design. The
reviewed browser also accepts only pages without scripts, styles or links to
stylesheets, which few public forms meet.

## Source history

Branch point and verified main ancestor
`0199f59fe2565bff04eed3962a37e7cb886b726e` (merged PR #5).

| Local commit | Change |
| --- | --- |
| `5367707` | Record browser and continuation boundaries before implementation |
| `5dd0833` | Reviewed forms, dispatcher, courier integration, UI, migration and MCP |
| `f7fc786` | Guided inventory and offline weekly workflow |
| `858c87f` | Document planner boundaries |
| `90268da` | Standalone planner, builder, browser tests and CI |
| `828234d` | Observation labels, notice changes and post-handoff stop tests |
| `fadf09c` | Operating, recovery, installation and privacy guides |
| `ec6d480` | First pass development report |
| `e2e6ff0` | Record child session and human check boundaries |
| `62e4e9a` | Signed parent manifests and separate session budgets |
| `8593fe1` | Reviewed human checks, automatic resumption and mobile workflow |
| `100d7eb` | Benchmarks and CI upgrade from merged 0.5.0 |
| `52c249d` | Local planner import boundaries |
| `65d02cd` | Share bundled projection and preview imports in the app |
| `8d8bb31` | Document rules for resolving additional products |
| `0352ecd` | Resolve the approved destination from the pinned catalog and reuse the app’s product ID validation |

Run
`git log --oneline 0199f59f..HEAD` for the exact tip and
`git diff --stat 0199f59f HEAD` for the file summary.

### Changed files

```text
.github/workflows/catalog-audit.yml
.github/workflows/ci.yml
README.md
app/agent.py
app/autopilot.py
app/backlog.py
app/backup.py
app/browser_tasks.py
app/config.py
app/courier.py
app/executor.py
app/followups.py
app/main.py
app/models.py
app/planner.py
app/registry.py
app/routes.py
app/workflows/reviewed.py
compose.yaml
docs/brokers/coverage.md
docs/deployment/install.md
docs/implementation-ledger.md
docs/operations/browser-tasks.md
docs/operations/planner.md
docs/operations/reviewed-removals.md
docs/post-05-report.md
docs/privacy/agent-disclosure.md
docs/release-qualification.md
docs/security/threat-model.md
docs/testing/validation.md
migrations/versions/f503c0de0001_browser_followups.py
planner/index.html
planner/manifest.webmanifest
planner/planner.js
planner/styles.css
planner/sw.js
tests/reviewed_pipe.py
tests/test_agent_browser.py
tests/test_export_discovery.py
tests/test_isolation.py
tests/test_planner_import.py
tests/test_reviewed.py
tools/browser_client.py
tools/build_planner.py
tools/privacy_browser.py
tools/reviewed_browser.py
web/src/Brokers.tsx
web/src/BrowserTasks.tsx
web/src/PlannerImport.tsx
web/tests/household_stack.py
web/tests/planner.py
```
