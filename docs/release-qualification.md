# Family Privacy 0.5.0 release qualification

**Decision — hold for independent engineering and security review.** This is a candidate for review. Do not merge, publish a release, commission a real broker workflow or use household data for testing. Check CI on the proposed commit and repeat the [validation procedure](testing/validation.md) after any material change.

Tests used fictional profiles, locally generated credentials, loopback TLS mail, intercepted pages and mock transports. Platform documentation was consulted separately. No broker submission, external search, hosted agent connection, real mailbox, paid service or household was used. See the [implementation ledger](implementation-ledger.md), [threat model](security/threat-model.md) and [coverage matrix](brokers/coverage.md). The previous qualification record is available in the 0.4.0 source tree.

## What a household can automate

An adult can save a profile, schedule checks and approve one initial email to each of one to three selected filed contacts. Expanding authorization is a separate decision. The existing recurring courier can handle larger approved groups, sort replies, pace sends, remind and repeat. The scheduler prepares due reviews, watches for reported returns and preserves uncertainty. Local import analysis can surface a lead from an authorized file. Real searches, web submissions, challenges and independent confirmation still require people or separately qualified facilities. Optional alerts summarize due work.

## Measured exercises

| Controlled run | Observed result | Interpretation |
| --- | --- | --- |
| Mobile first setup, 390 × 844 | From sign-in to local monitoring in 17 controls and 12.2 seconds. Through a one-recipient pilot in 28 controls and 26.8 seconds total, including a deliberate pause and reload | Scripted typing at 35 ms per character. One local letter, no unselected location details. Excludes installation, external account creation and human reading or decision time. The 15-minute human target is unproven |
| Bounded local removal batch over a real stdio process | 1.12 seconds from the start of client initialization and fixture work. Two of three fictional requests submitted. One hostile page held for a human. Four necessary field releases, zero to the hostile page | No human intervention during the run. One unresolved exception. The fixture browser had all requests intercepted. Includes no real waiting, provider or human latency |
| Mobile pairing through Compose | Two public-route tasks on PostgreSQL, one form change and one completed review. The operator answered once per task, then revoked | Tests the reference reviewer, owner UI and stdio transport. No website or model was accessed |
| Supervised confirmation and lost replies | Approval was necessary before the simulated submission. A new grant authorized confirmation. A lost admission stayed uncertain after restore | Neither the client report nor the confirmation established verified public absence |

These are test samples, not population estimates. A control is a button, form field, checkbox, expansion or choice counted by the journey. Browser startup and setup of the fictional forms are outside the batch timing. A human could spend considerable time reviewing recipient policies, authenticating or reconciling outcomes.

## Local evidence

| Area | Result |
| --- | --- |
| Regression suite | 601 passed. One Starlette test-client deprecation warning about HTTPX. Ruff checks and formatting, ShellCheck, TypeScript, Prettier, production Vite build and offline registry check passed |
| API security | Cross-owner and delegated access, MFA, CSRF, stops, stale policy, field and destination tampering, replay, racing claims, revocation, lost pipe, expired lease, admission loss, evidence separation and backup invalidation passed |
| Clean Compose demo | PostgreSQL 17, migration head `f502e6a12bd3`, no Alembic drift. Seven browser suites passed including manual and operational agent queues. Built and restored a new encrypted archive with the emergency stop active |
| Upgrade and rollback | Migrated 0.4.0 at `df3240b` from `e8b2f6a9c4d3`. Preserved 2 accounts, 32 cases and 2 tasks. Restored the pre-upgrade archive in separate fresh projects under both images. No live downgrade |
| Household and mail | Two separately authenticated adults over private HTTPS on a clean PostgreSQL database. Enrollment, isolation, read-only MCP, revocation, report and stop passed. Local TLS mail journey passed on SQLite and PostgreSQL. Count-only digests, quiet hours, stale address and revocation passed |
| Recovery and routing | Restarted PostgreSQL while a scheduled report had an abandoned lease. Exactly one new report was recorded. Inspected API and worker route tables and internal Docker networks. Neither had a default route. Did not probe an external destination |
| Accessibility | Chromium automated WCAG 2.1 A/AA checks passed across 24 views. Additional mobile setup, digest, guardian, discovery, evidence and queue checks passed. The browser queue test monitors page errors, console warnings, console errors and nonlocal requests. No manual screen-reader or physical device study |
| Extension | Five tests passed with in-memory forms and a stubbed toolbar API. URL drift, form action changes, GET forms, password prompts, expiry, field minimization and no automatic submission covered |

During integration, broad browser selectors confused two consent controls and assumed the first alert was always a case. The checks now identify the correct consent and case explicitly. Regression tests also caught a legacy pilot cycle, a shared phone and address counting as sufficient, and an extension path that could fill a GET form. Those checks passed after the changes.

## Coverage and unresolved risks

- The unchanged catalog contains 2,161 entries. Local analysis accepts a fixed CSV or JSON-LD structure for 16 products. There are 12 public research routes and seven eligible single-brand helper destinations. These sets overlap. Zero real sites have qualified agent removal, live automated discovery, independent verification or end-to-end operational validation. A filed address or archived page does not validate delivery. Native export compatibility and legal eligibility remain untested.
- Real browser agents are limited to public instructions. Local fictional forms demonstrate progressive identity disclosure, bounded execution, confirmation and human handoff. The named ChatGPT, Claude and Gemini products have no tested integration here. See [platform evidence and the fallback](operations/browser-tasks.md#platform-compatibility). The external operator must isolate a client, control its network and prevent logging. The gateway cannot recall earlier disclosures, clipboard data or an in-flight request.
- The browser queue extends shared tasks and cases. Native scheduler and mail records retain their own lease and intent semantics. The application coordinates holds across them. There is no new continuously running browser service. There is no automatic solution for CAPTCHAs, provider authentication or identity proof.
- The courier's destinations remain constrained by application checks. There is no independent destination firewall. Review that trust boundary, existing best-effort cloud redaction and host key access before a supervised trial. Neither long-duration operation nor delivery to a real provider has been measured.
- Guardian declarations verify account control only. Local concerns never authorize external dependent operations. No jurisdiction or provider has qualified legal authority, identity proof or age transitions. Logical archives exclude these records. Older backups cannot contain later deliveries. Follow the [recovery procedure](operations/recovery.md#upgrading-to-050).
- A broker statement, an owner's observation and an agent report are separate evidence. Only successful independent checks of the original and fresh discovery can support verified public absence. Paid, private and internal holdings remain unknown. No comparison with a paid removal service has been established.

## Review before merge

An independent engineer should reproduce migration, restore, mailbox and browser recovery, confirm no repeat after admission loss and exercise the exception queue with two adults. An independent security reviewer should trace authority from owner approval through each field release, mail handoff, broker stop and result, inspect guardian isolation and evaluate the courier and client network boundaries. Record review outcomes before any release decision.
