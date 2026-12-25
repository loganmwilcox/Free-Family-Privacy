# Family Privacy · controlled replay after PRs 8–10

The [Wave 3 report](wave-3-results.md) adds a disposable packaged
background trial and signed-out changed-address replay. Never use household
credentials or an actual installation for fixture playback.

The [Wave 2 results](wave-2-results.md) add monitored recurrence, a
five-request mixed run, issuer-bound codes and isolated package validation.
The results below are retained as a dated comparison.

**22 December 2026 · Local development only · Live qualification pending**

One controlled IDCrawl-shaped request reached submission and then a distinct
authenticated email confirmation. No independent absence check accompanied
that request. No real person, broker, mail provider or model provider took
part. The [one-adult pilot](operations/one-adult-pilot.md) requires separate
authorization and current evidence. No live removal revision is available.

The working branch is `codex/scoped-fallback-replay`, based on main
`df1bf54439c11cc03c79da6d1050100713be8ab1`. It preserves the static worker,
two supervised commissioning arrivals and the existing session limits.
No migration or new application dependency was needed.

## What the family would see

1. The adult confirms the exact listing and reviews the products, host,
   fields, duration and any separately approved fallback. The shipped
   PeopleConnect action requests a sign-in email. It cannot remove a listing.
2. For an eligible operation, one approval starts the approved work. An
   ordinary automatic check can pass without intervention. A required human
   step appears in **Needs you**. Other eligible work can continue. A changed
   agreement or unrecognized destination holds that case.
3. A submitted request awaiting email shows the deadline. A matching link can
   run once under the same grant. Conflicting mail or a lost acknowledgment
   needs reconciliation. Stop and revoke prevents further effects. It cannot
   recall a delivered request.
4. Track the broker's response, confirmation and independent observations
   separately. Only work covered by current authority can recur.

## What changed and how to reproduce it

* **Implemented and tested** · The sibling-first proposal was reproduced in
  the app against a qualified synthetic rule. Under the original order the
  Intelius target could select US Search alone. Both primary membership and
  containment now apply at preview and dispatch. The release recipe also
  has to pin the reviewed equivalent mail scope. Queue activation needs a
  definite pre-dispatch refusal. Stored plans, reordering, revocation,
  changed recipients, lost response, competing courier claims and one
  primary-only delivery are covered in `tests/test_web_fallback.py`.
* **Implemented and tested** · The courier treats shared, partial and
  wrong-product claims as unresolved. An acknowledgment or a model
  classification cannot upgrade them to removal. Eleven loopback
  recipients received separate requests and returned correlated replies
  out of order. The [research register](brokers/route-evidence.md) records
  the missing evidence per destination. No automatic equivalent is enabled.
* **Implemented but unqualified** · The v2 path validates GET search fields,
  POST payloads, form disclosures and exact positive and negative signals.
  The profile URL is restricted to the reviewed origin and prefix. A
  confirmation can open a link alone or a bounded follow-up form. The latter
  matches the approved listing, controls, submit label and destination.
  It has its own intent and requires an admitted POST. Extra fields, changed
  consent, redirects, generic thanks, an error status or a contradictory
  result cannot create a successful terminal outcome in these replays.
* **Implemented and tested** · An encrypted cookie and local storage from
  the submitting browser were required by a second browser on the same
  grant. A new approval or a failed attempt clears prior state. Two concurrent
  IMAP workers queued one link. The tests also cover conflicting later mail,
  delayed overlap, account changes, UID validity resets, denial after a
  changed profile, expiry, one-use navigation, and loss after a write.
  The receiver must supply trusted authentication results. Real provider
  sanitization has yet to be established. Link history remains bounded to
  64 fingerprints per visit record.
* **Partially implemented** · Confirmations receive deadline priority within
  round-robin scheduling. One adult cannot occupy all four slots. Distinct
  adults may reach the same host in isolated sessions. Arbitration, refusal
  and recovery are tested. Sustained multi-household load and complete
  fairness across all worker types remain unmeasured.
* **Implemented and tested** · The offline v2 tools validate, explain, diff
  and create a draft from a reviewed contract. Replay runs repository tests
  only. A valid release result needs the exact digest, product, step count,
  owner mode, terminal signal and current review interval. A disable marker
  blocks further activity. The only bundled v2 revision still has the
  original login-only digest
  `e01b81ec1b8a09d9efc0d3ecb6c32a78283257cd292046e2cadbf09616b55337`.
* **Partially implemented** · The weekly job now tests eligibility by product
  and checks the fallback boundary. The inventory comparator highlights
  losses and contact or scope changes. The separate health comparator
  consumes normalized public facts from controlled fixtures. New required
  agreements are sensitive. Passive wording is inert. Neither tool can
  install definitions or send messages.

## Denominators and outcomes

| Measure | Controlled or bundled evidence | Real provider | Live broker |
| --- | --- | --- | --- |
| Catalog products | 2,161 catalog IDs, 257 guided product mappings | — | — |
| Guided rows and exact URLs | 246 rows, 179 URLs | — | — |
| Controllers | Unknown. Shared URLs and mailboxes are insufficient | — | — |
| Direct contacts | 977 mailboxes across 1,110 entries, 11 tested substitutes in the inaccessible sample | 0 | 0 tested |
| Browser capability | 14 research, 14 discovery, 7 helper and 7 agent form candidates. Sets overlap | — | 0 qualified removal operations |
| Distinct shipped browser operations tested | One static PeopleFinders inspection revision and one v2 Intelius sign-in revision | 0 | 0 owner-qualified removal revisions |
| IDCrawl-shaped replay | 1 selected, 1 POST, 1 authenticated confirmation, 0 independently observed absences | Simulated only | 0 requests, 0 confirmations, 0 observations |
| FastPeopleSearch and USPhoneBook continuations | 2 synthetic pending starts, 2 follow-up POSTs and 2 matching terminal signals | Simulated only | 0 requests, 0 confirmations, 0 observations |

No denominator above counts a directory row or a new fixture as an integration.
The estimated effort score in the [backlog](brokers/coverage.md#guided-destination-audit)
is for prioritization. The comparison with the starting tree had zero lost
steps. Additional research metadata changed all 257 inventory rows. No
observed result supports a subscription-replacement estimate.

### Same controlled journey mix

Each row is a separate run. Unique dispatch means one removal POST per
target, excluding commissioning and confirmation GETs. The unattended
column divides accepted submissions without owner help by **all** selected
requests. The one authenticated confirmation per run belongs to the only
target configured for that effect. The table makes no assertion of removal
or public absence.

| Run | Expected / actual unique POSTs | Unattended | Assisted | Confirmed | Exceptions | Expired | Duplicates |
| --- | ---: | ---: | ---: | ---: | --- | ---: | ---: |
| 3, built-in | 2 / 2 | 2/3 (66.7%) | 0 | 1 | 1 unresolved check | 0 | 0 |
| 3, scripted local MCP | 2 / 2 | 2/3 (66.7%) | 0 | 1 | 1 unresolved check | 0 | 0 |
| 20, automatic | 20 / 20 | 20/20 (100%) | 0 | 1 | 0 | 0 | 0 |
| 20, mobile check | 20 / 20 | 19/20 (95%) | 1 | 1 | 0 remaining | 0 | 0 |
| 20, interrupted | 18 / 18 | 17/20 (85%) | 1 | 1 | 1 cancellation, 1 conflicting mail hold | 0 | 0 |
| 32, two sessions | 32 / 32 | 32/32 (100%) | 0 | 1 | 0 | 0 | 0 |
| 33, oversized preview | 0 / 0 | 0/33 | 0 | 0 | All outside this rejected grant | 0 | 0 |

The 33-target test rejects the oversized proposal, approves 32 in two
sessions of 16 inside the original 30 minutes and produces a separate
one-target preview. The last selection remains unapproved and unsent.
A delayed confirmation uses separately bounded follow-up authority.
The three 20-target results match the historical controlled outcomes.
The interrupted case finished 17 other submissions before the human check
was resolved. A skipped, held or cancelled item earns no success credit.

One unresolved check per three selections is 33.3 exception prompts per
100 in each three-target replay. Each of the two assisted 20-target runs
had one human check, or 5 per 100. The automatic 20 and 32 had zero.
No check expired in these runs. The IDCrawl scenario separately encountered
one simulated automatic pass. A pre-dispatch fallback test delivered one
equivalent synthetic letter. It does not establish how many real challenges
could be avoided. No real challenge prevalence or completion rate is known.

The built-in three-target replay saw two direct absences per submitted
listing on simulated days 7 and 10, followed by returns on day 31. Broader
verified absences remained zero without a fresh independent check.

### Mobile action benchmark

| Step | Historical six | Current six | Scripted input seconds, six | Current seven |
| --- | ---: | ---: | ---: | ---: |
| Hand over search | 9 | 9 | 0.40 | 9 |
| Confirm listings | 36 | 36 | 4.97 | 42 |
| Supervise two requests | 17 | 17 | 1.99 | 18 |
| Remaining requests | 10 | 10 | 0.98 | 10 |

The six-site run took 178 seconds elapsed and 8.34 seconds of scripted
input calls across those phases. Account setup was separate. The current
default fixture includes ThatsThem. Its extra listing adds six confirmation
actions and one deselection before the first pair. Seven sites took 175
seconds in a separate run. Wall time includes background work. Neither timer
measures human reading or decision time. The operator must measure those
during an authorized trial.

### Labeled test matrices

Rows are expected classes and columns are observed classes. These fixed
fixtures test boundary conditions. They are not population samples.

| Direct page | Visible | Absent | Inconclusive |
| --- | ---: | ---: | ---: |
| Visible | 1 | 0 | 0 |
| Absent | 0 | 1 | 0 |
| Inconclusive | 0 | 0 | 11 |

The 11 inconclusive pages include a mismatched identity, empty and soft-error
content, script shell, consent, challenge, outage, rate limit, hard error,
redirect and conflicting results. See `test_direct_observation_corpus_v1`.

| Letter reply | Acknowledged | Review | Denied | Claim of suppression | No record |
| --- | ---: | ---: | ---: | ---: | ---: |
| Acknowledged | 11 | 0 | 0 | 0 | 0 |
| Review | 0 | 55 | 0 | 0 | 0 |
| Denied | 0 | 0 | 11 | 0 | 0 |
| Claim of suppression | 0 | 0 | 0 | 11 | 0 |
| No record | 0 | 0 | 0 | 0 | 11 |

Nine messages per synthetic route yield 99 classifier checks. The 55 review
cases include portal referrals, partial responses and the wrong product.
Only one reply per route also traversed IMAP. No category establishes deletion.

## Work remaining by workstream

The labels distinguish locally tested behavior, unqualified integrations,
partial delivery and outstanding changes. No fixture is an approved live
operation. The [evidence register](brokers/route-evidence.md) gives each
investigated site's blocker and next test.

| Area | Status | Evidence and remaining dependency |
| --- | --- | --- |
| Fallback, partial claims and duplicate holds | Implemented and tested | Integrated proposal, legacy plan, dispatch and final SMTP checks, one letter under two competing claims, wrong-product and partial replies. No automatic fallback has earned operational equivalence. |
| Alternative mail channels | Implemented but unqualified | 11 isolated synthetic recipients. Obtain independent purpose, acceptance, action and listing evidence for each. Resolve the extra ID and ownership hold first. |
| WS-03 · Browser and drift | Partially implemented | v2 forms, exact GET search fields, ordered writes, positive and negative receipts, expiry, disable marker, direct observations and CLI. Need real controls, independent final evidence and separate tenants before sharing adapters. |
| IDCrawl | Implemented but unqualified | One synthetic two-browser chain. Actual sender, authenticated template, POST, link and terminal result remain unknown. |
| PeopleConnect and PropertyRecs | Partially implemented | Sign-in replay and minimum approved alternative query tests. No post-login suppression, independent brand proofs or verified selection after search. |
| FastPeopleSearch and USPhoneBook | Partially implemented | Synthetic continuation tests cover distinct required fields. Establish the real initial and follow-up order and outcome. |
| PeopleFinders, CyberBackgroundChecks, SmartBackgroundChecks and ClustrMaps | Partially implemented | Inspection, shared browser machinery and negative fixtures only. Obtain the missing product-specific controls and receipts listed in the register. |
| Spokeo and AnyWho | Partially implemented | Discovery retained, sibling completion blocked. No independently qualified submission, multiple concurrent listing grants or per-URL receipts. |
| Unattended authority and reconciliation | Partially implemented | Existing standing grant, two supervised arrivals, 32-target test, session and duplicate holds. Still need a unified search-to-monitor manifest, per-listing reservations across every channel and a general post-effect reconciliation flow. |
| Confirmation provenance | Partially implemented | Exact qualified sender, strict alternatives, authenticated domain and mailbox revision with UID validity. Verify real issuers, mailbox sanitization and scanner behavior. Removal-only email codes remain outstanding. |
| Independent discovery and recurrence | Partially implemented | Controlled direct absence, return and duplicate alerts. Need scheduled fresh independent discovery for approved aliases and stronger evidence for a broad absence. Keep new identities owner-confirmed. |
| Human checks, dashboard and alerts | Partially implemented | Normal pass, isolated assistance, handoff, polling and cancellation regressions. Need more verified provider transitions, whole-household exception coverage, real phone-offline delivery, end-to-end alert links and measured human time. |
| WS-09 · Extension | Partially implemented | Existing simulated Chrome control and cleanup tests passed. Real toolbar permission prompts, stop during prompt, tab closure, full crash/restart and residual access require installed-browser evidence. Firefox and signing remain outstanding. |
| WS-10 · Agent setup | Partially implemented | [Local skill](agents/family-privacy/SKILL.md), pairing wizard, unused-code readiness and revoke, active stop and local forget. Tests cover disclosure mode, stale tickets and cloud separation. No hosted provider, real ChatGPT, Claude or Gemini session, web/mobile compatibility or search-result monitoring was validated. |
| WS-02 · Courier and providers | Partially implemented | Local SMTP/IMAP and scoped reply checks. Outlook.com and Microsoft work-account OAuth, Bridge certificate trust, per-case aliases, credential-free drafts, refresh and disconnect races require separate implementation and provider testing. |
| WS-01 · California DROP | Outstanding | Verify current official source, scope, dates and owner-recorded receipts before encoding a clock. Deduplicate direct requests. |
| WS-00 · Household manager | Outstanding | Current isolation remains. Design explicit expiring delegation and guardian authority with separate evidence, history and mid-run revocation. |
| WS-04 · Installation | Partially implemented | Local Compose setup, migration and encrypted restore only. Need pinned multiarchitecture distribution, invitation checks, diagnostics, upgrade and previous-image rollback qualification and signatures. |
| WS-08 · Evidence | Partially implemented | Per-host field preview, redacted visit result and existing backup exclusions. Still need paired optional evidence, per-case redaction preview and PDF/JSON export manifest, isolation and deletion tests. |
| WS-05 · Escalation | Outstanding | Reference matching and existing reply states do not cover full ticket extraction, reviewed jurisdiction clocks, extensions, sourced reminders or owner-reviewed regulator drafts. |
| WS-06 · Prioritization | Partially implemented | Per-URL planning estimate and product counts. Need country, actual exposure, return-frequency ordering, reviewed translations and unsupported-language tests. |
| WS-07 · Additional protection | Outstanding | Verify provenance and licensing before adding the separate account-deletion directory. No 100-service or 1,589-service claim. Freeze, caller-ID and biometric guidance remain separate work. |
| Public maintenance | Partially implemented | Offline per-product guard and health diff. No external retrieval, live provider monitoring, autonomous PR generation or signature-based catalog delivery. Trust bootstrap, expiry, compatibility, rotation, revocation, atomic offline import, rollback protection and recovery remain outstanding. |
| Planner | Partially implemented | Browser checks cover offline reopen, mobile accessibility, keyboard, clearing, import round trip and cache contents. Direct file access was blocked by managed Chromium. Stale-data and cache replacement need broader browser qualification. |
| Standalone CLI and Docker-free installation | Outstanding | Current offline catalog and recipe commands cover only parts. Need authenticated management, managed private services and clean-machine lifecycle tests, SBOM, checksums and signing for each platform. |
| One-adult pilot | Partially implemented | [Runbook](operations/one-adult-pilot.md) prepared, with controlled backup, restore, stop and uncertain-send drills. The actual trial is outstanding and requires independent review and new authorization. |

## Independent review

A separate review of the whole change found and fixed the following. Each has
a test in `tests/test_review_regressions.py` that failed beforehand. Only
synthetic data and controlled services were used. No recipe was qualified.

| Area | Defect | Correction |
| --- | --- | --- |
| Agreement check | Adjacent blocks without whitespace were joined, so "Email" followed by "I represent…" was accepted | Check the source with block boundaries and the rendered text |
| Fallback | An earlier resolved request suppressed the letter while the case showed an active fallback | Keep the refusal with the owner unless a letter is queued |
| Partial replies | A later question erased the partial claim, and a following "done" settled the request | Keep the dispute until the owner resolves it |
| Cloud packet | It included details that only the emailed follow-up form needs | Export only the fields used by the exported steps |
| Browser outcome | A blocked beacon, frame or failed picture after a valid receipt became a possible send on hold | Hold on main navigations and unexpected writes to approved hosts |
| GET search | A refused search counted as drift, and one result-page asset ended the visit | Treat 401, 403 and 429 as refusal. Allow assets without a query after the one search |
| Absence | Text on an unsearched form could report an absence | Require the approved search first |
| Relisting | The second removal dropped the browser state its confirmation may need | Keep it for that grant until the confirmation |
| Chrome helper | A matching address outweighed a contradictory state, unlike the local browser | Reject contradictory records in both |
| Test isolation | Chromium preconnected to the PeopleConnect address used by an intercepted replay. No request or personal data was involved | Launch offline in the renderer and tests |

Remaining limits: a results page that loads assets with a query string during
the search step still stops. An inline element restyled as a block is covered
only while visible. The Chrome helper runs in the adult's own browser and does
not check form payloads. It enforces hosts, the write address and field order.

## Verification and security review

[Reproduction commands](testing/validation.md#post-merge-route-audit-and-replay)
use fictional people and private fixtures. The rootless Docker environment used
its VFS storage driver. No sandbox flags, UID, network policy or seccomp
configuration were relaxed for the packaged renderer. The local personal-agent
benchmark uses the repository's separate test launch settings. The packaged
bridge reaches the unmodified renderer socket through the executor. The test
dispatcher and SQLite state run on the host, along with the controlled TLS
server and IMAP inbox. Fixture TLS uses a test certificate and local resolution.
Production egress and provider trust remain unverified. A standalone
PostgreSQL journey also tested approval and the courier against test mail.

The received ZIP had SHA-256
`1ae9c6b10c0fca9b83d784fdac40c1d5a000dcc6af9cf7c3d582cd9e1559ceb4`.
The notes, patch and Python audit were reviewed in isolation. The proposed
patch addressed selection alone. It was dry-run against the base file and
the application fix was implemented independently. From the separately
reviewed scratch directory, `python -m unittest -q` passed eight checks and
`python audit_routes.py /workspace/Free-Family-Privacy` found zero changes
to the matrix's scope facts. These checks are separate from repository tests.

The sensitive paths were reviewed for shared-scope expansion, lost responses,
concurrent leases, replay, new disclosures, mismatched identity and stale
mailbox grants. Tests check canaries in intercepted requests, public status,
MCP transcripts, sealed state, backups and restores. No unauthorized send,
duplicate effect, wrong-person request or false removal claim was observed
in the passing cases. This is bounded evidence. A full trace through every
queue, diagnostic, support export and restored platform remains outstanding.
A compromised approved origin can see entered data. A provider that fails
to strip forged headers cannot be trusted for automatic confirmation.

### Local test record

Python 3.12.14, Node 24.22.3 and host Chromium 156.0.8078.79.
The renderer uses the repository-pinned Playwright image. The previous
merged main had 884 pytest passes. Its GitHub results do not apply to this
branch. This record predates the independent review above. See the pull
request for the GitHub Actions results of the reviewed head.

* Python formatting and lint, ShellCheck 0.10.0, TypeScript, Prettier and
  the production web build passed. The existing Starlette TestClient warning
  about `httpx` remains. Track that dependency change separately.
* Local browser scripts passed enrollment, mobile onboarding, private
  handoff, digest and quiet hours, the six- and seven-site agent benchmarks,
  and Autopilot with both SQLite and a temporary PostgreSQL instance.
  The planner passed offline reopen, keyboard, mobile, accessibility,
  clearing and encrypted round trip. Direct file mode was skipped under
  the browser's managed policy.
* A clean Compose setup with no account passed. Both static and headed
  renderer smoke tests passed. An unknown local pairing code was rejected
  by the packaged executor. The shell wizard was additionally tested with
  a simulated Docker command and the server protocol with local visit grants.
  A real client installation was not used.
* `alembic check` found no additional operations. The final manual encrypted
  backup was restored into a fresh Compose project. It reported processing
  stopped, zero active authorized adults and no new migration operations.
  This was an empty-household safety check. Fixture tests cover synthetic
  records and interrupted work. A previous-version image rollback and the
  hosted upgrade jobs have not been repeated on this branch.
* The packaged journey subset passed seven cases. The final renderer also
  passed 53 removal and standing tests. Of a broader 158-test run with
  the renderer bridge enabled, 154 passed initially. Four tests assumed
  an in-process page, test-only observation or local cleanup fields. Both
  clearance checks now inspect the actual dispatcher's state. The raw DOM
  mutation and parser corpus stay local. All four passed on rerun. No
  product permission was added to make the tests pass.

For reproducibility, the initial suite passed 929 tests before the last
additions. The expanded suite was partitioned as follows, using Bash from
the repository root. Use the simpler full-suite command in the validation
guide for a fresh run. The four final pairing checks were added after the
second partition had been collected and run again with all visit-client
tests. Counts from repeats overlap.

```bash
export CHROMIUM_PATH=/usr/bin/chromium
.venv/bin/pytest -q --tb=short tests/test_{advice,agent_browser,auth,autopilot,backup,browser_tasks,cases,commit_boundary,dependents,dependents_browser,discovery,export_discovery,extension,identity,isolation}.py
.venv/bin/pytest -q --tb=short tests/test_{mail,matching,migration,notification_digests,onboarding,operations,planner_import,privacy_operations,registry,removal_replay,rights,route_audit,route_evidence,routes,scheduler,scripts,standing,targets,v3_features,visit_clients,web*}.py
.venv/bin/pytest -q --tb=short tests/test_reviewed*.py tests/test_workflow_browser.py
.venv/bin/pytest -q --tb=short tests/test_visit_clients.py
.venv/bin/pytest --collect-only -q
```

**957 distinct repository tests passed across the expanded runs.** The
first partition passed 384. The second passed 411 plus the four new pairing
cases. The third covered 158. Rootless VFS exhausted local disk when the
migration container was created alongside the complete clean stack. The
host's third partition passed 114 and could not create 44 temporary test
directories. After stopping that synthetic project, all 44 passed using
`pytest -q --lf --lfnf=none --tb=short tests/test_reviewed*.py tests/test_workflow_browser.py`.
The isolated schema and backup checks were repeated with the database
service alone. An earlier interrupted development run was also replaced
after space recovery. No interrupted run is counted as a pass. The shipped
schema, catalog and worker isolation settings were unchanged.
