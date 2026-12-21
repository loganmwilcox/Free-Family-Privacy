# Family Privacy · Phase 1 engineering report

> **Historical.** This report covers 0.1.0. Version 0.2.0 added outbound email through [Autopilot](operations/autopilot.md). Statements below that nothing can be sent no longer apply. See the [change log](../CHANGELOG.md).

## Release decision

**Suitable for local evaluation with synthetic data. Keep the existing privacy subscription.** The household can organize findings and requests, control access, track deadlines and preserve evidence. Automatic discovery, suppression and independent checks against real brokers remain unavailable.

| Release record | Value |
| --- | --- |
| Repository | [loganmwilcox/Free-Family-Privacy](https://github.com/loganmwilcox/Free-Family-Privacy) |
| Branch and version | `main` · 0.1.0 · 21 December 2026 |
| Tested application revision | `9306cad3b1aca0955ca8ebe579f4d536fc0ad154` |
| Shipment revision | Use `git rev-parse HEAD` from the delivered checkout. The accompanying PDF records the exact SHA. |
| Environment | Private Linux test host, PostgreSQL 17, Python 3.12, Node 24 build, Chromium, isolated synthetic identities |
| Operational boundary | No production deployment, broker contact, personal exports, purchases, external accounts or real submissions |

### What changed

The original research plan and 951-row inventory were reviewed and reconciled. The uploads were removed from the history reachable from the published branch and excluded from the application and release archive. The repository retains aggregate findings and separately licensed public catalog facts. Prior downloads, copies and GitHub-retained objects cannot be ruled out.

The functioning release has nine connected application areas. A self-hosted household can run it without paid software, an AI service or an Optery account. The demonstrator exercises a complete removal cycle against local fixtures. Household mode starts empty, requires individual MFA and consent, and has no live dispatcher.

### What the numbers mean

The **2,141** entries measure catalog breadth. **40** have individual human review guidance. **0** have validated live workflows. In a separate demonstration, **10** fictional sites across **9** controllers support simulated submission. The implementation passed **315** Python tests, a two-account HTTPS drill, desktop and mobile browser scenarios, and encrypted restore checks. See the [requirements ledger](implementation-ledger.md) for the remaining work.

## Architecture and reuse

We selected an original modular monolith. FastAPI serves a React and TypeScript application. SQLAlchemy and Alembic manage PostgreSQL, with SQLite for development. A separate worker leases persistent jobs. A loopback Nginx gateway and two internal networks separate ingress and database traffic. A backup process is optional. [System and data model](architecture/system.md)

### Upstream evidence

| Candidate | Decision |
| --- | --- |
| OpenOptOut | Strongest complete application. Its privileged roles, broad mail generation and single-result verification would require changes across multiple execution paths. |
| OpenOptOut broker specifications and marketplace | Compared 80 matching specifications. No independent site validation. Executable updates and unreviewed destinations remain excluded. |
| Delistd | Reused selected directory data. Studied mailbox triage, journaling, preview and approval. |
| OptOut | Examined declarative browser handoffs. No copied selectors or forms. |
| RightOut | Studied scoped authorization, durable work, redaction and delayed rechecks. |
| Optery directory | Reused a reduced snapshot with separate provenance, tier reconstruction and historical changes. |
| Data Takedown | Excluded broad mail and model-driven browser execution. |

The review also covered Eraser, Gary23w's broker tool, Scrubbr, PrivacyBot, DSRHub and the historical Unbroker workflow. [Exact revisions, implementation paths, forks, issues and limitations](research/upstream-project-assessment.md) and [overlap analysis](research/capability-comparison.md) document the static assessment. We did not benchmark third-party stacks on real sites.

### Ownership and licensing

The authorization model, evidence engine, API, worker, importer, templates, UI and tests are original. No upstream removal application, plugin runtime or selector set was copied. Keep applicable Optery adaptations under **CC BY-NC-SA 4.0** with credit, change notes and share-alike terms. Keep the Delistd **MIT** notice. Preserve dependency and font notices and applicable LGPL obligations when redistributing binaries. [License inventory](research/license-inventory.md) and [third-party notices](../THIRD_PARTY_NOTICES.md)

## Catalog and operational reach

The reconciled reconstruction includes **648 standard** candidates and **303 custom** candidates. All 951 supplied rows matched distinct catalog IDs with zero working-tier mismatches. This proves reconciliation against the supplied list. Subscription membership still needs an authenticated export.

| Inventory | Count | Explanation |
| --- | ---: | --- |
| Core | 162 | Excludes Expanded Reach |
| Extended | 179 | Additional |
| Ultimate | 80 | Additional |
| Expanded Reach | 227 | Counted once |
| Custom | 303 | Separate research queue |
| Additional | 1,189 | Net new leads after deduplication |
| Historical only | 1 | Retained for comparison |
| **Total** | **2,141** | Candidates, including related brands |

The current public directory has 942 IDs. Nine additional brands and a documented Weekday tier adjustment reconcile the baseline. We integrated 1,455 Delistd rows and merged 266 cross-source pairs. A California registry comparison found 767 candidate host overlaps across 602 of 625 filings. Neither ownership nor common suppression scope follows from a hostname alone.

### Capability counts

| Capability | Real catalog | Isolated demonstration |
| --- | ---: | --- |
| Individually researched | 40 | 16 fictional sites |
| Validated live contacts, operationally tested or retired | 0 each | No live destinations |
| Discoverable | 0 | 13 accessible fixtures, including negative and uncertain results |
| Supported removal, automated removal, independently verifiable | 0 each | 10 sites, nine form recipes and one email recipe |
| Assisted removal or confirmation-only integration | 0 each | Human checkpoints and restrictions exercised |
| Unsupported live integrations | 2,141 | Six fixtures cannot submit |

All 13 priority and ten additional named brands have guidance, plus another 17. Of the 40, 34 fall within the 648. All real recipients remain quarantined. Run `python -m app.registry --matrix` for individual records. [Source discrepancies](research/broker-source-assessment.md) · [Coverage rules](brokers/coverage.md)

## Household workflows and evidence

### Independent adults

Each adult owns an encrypted profile. Owners choose identifiers, periods of use, discovery flags, broker-specific disclosure permissions, monitoring frequency and retention. Completeness suggestions explain which signals could help. A household administrator cannot read the other adult's vault. Delegation grants only a revocable, redacted case view. [Household walkthrough](privacy/onboarding.md)

### Findings and requests

A strong match requires an exact full name plus at least two matching signal types, including a contact. Historical periods matter. Conflicts veto the match. A name and shared address alone cannot authorize action. Owners can record findings, flag mistakes, track missed listings, create private URL targets and record what happened outside the app.

The rights tracker defaults to voluntary requests. Tennessee mode requires explicit eligibility review. It prepares drafts, corrections, access or deletion requests, opt-outs, response estimates, appeals and a regulatory checklist. The initial Tennessee estimate is 45 days after receipt, with one conditional 45-day extension and a separate 60-day appeal response estimate. These are prompts for review. The software does not establish legal entitlement or provide legal advice. [Rules and citations](privacy/tennessee.md)

### What counts as evidence

Exposure, removal progress, broker response, verification and integration health stay separate. Each case retains timestamped events, signals, sources, method and previous observations. Manual or imported claims never prove disappearance. Owners may distinguish public, free-account, portal, subscriber, internal, sale or sharing, and search-cache observations.

Only the simulator performs automatic paired checks. Both the original URLs and a fresh search must be clear on two occasions following an established exposure and confirmation. A failed parser, expired session, payment barrier, challenge or error page cannot advance verification. A new URL reopens the case and invalidates the previous absence result. A new simulated submission requires an applicable grant and unchanged scope. The one-second test gap must never become a production interval. [Evidence policy](architecture/cases.md)

## Security and operational review

### Boundaries exercised

* Passwords use Argon2id. Household login requires authenticator enrollment and rejects replayed codes. Sessions use opaque cookies, secure flags, server-side digests, origin checks, independent CSRF tokens and expiry.
* The application encrypts vault data, evidence, claims and sensitive case state with context-bound AES-GCM using established libraries. The backup has distinct authenticated encryption. Runtime database credentials cannot create schema objects.
* Browser tests block unexpected navigation. Email attachments, markup and instructions cannot authorize disclosures. Only predefined topics enter optional loopback model guidance. Failure produces deterministic advice.
* The system supports a household stop, individual and broker pauses, profile erasure, retention, limited audit records and local diagnostics. Remote execution and unreviewed definition updates are unavailable.

### Findings corrected

Separate project reviewers identified transaction commits occurring too late, stale authorization across paired observations, revocation during suspension, idle-session polling, mailbox lock duration, forwarded content and expiry behavior. Follow-up work protects incomplete key sets, detects retained database volumes before migrations, separates image tags and refuses disabled test assertions. Each boundary has documented checks. [Security review](security/independent-review.md) · [Account review](security/auth-review.md)

### Residual risks

This was an internal engineering review. No independent penetration test, production load study, browser sandbox certification or legal opinion was obtained. Operators controlling the host and keys can recover plaintext. Metadata such as IDs, counts, timestamps and workflow status remains visible. Older backups can contain erased records. Key rotation and export custody require operator procedures.

The worker handles local effects transactionally. Controller admission, expiring leases, delayed retries, quarantine and manual retry limit repeated effects. A real service may accept a request before a crash without returning a receipt. A future integration must resolve that uncertainty before retry. The controlled browser harness has no authority to browse real websites. [Threat model](security/threat-model.md) · [Privacy impact](privacy/impact.md)

## Acceptance and test results

All acceptance exercises used generated accounts, reserved domains and local fixtures. They demonstrate product behavior under controlled conditions.

| Checks | Result |
| --- | --- |
| 1–5 · Build and initialization | Fresh source archives, hashed Python packages, npm lock, clean image build, Compose stack, PostgreSQL migrations, two profiles and reconciled inventory. Alembic found no pending schema changes. |
| 6–8 · Discovery and approval | A scan covered 16 fictional sites. Atlas matched on full name, contact and additional signals. The owner reviewed the exact two fields and authorized recurrence. |
| 9–11 · Submission to absence | Simulated submission and confirmation left verification open. First paired check remained provisional. Second separated original-plus-fresh check established public absence in the lab. |
| 12–14 · Reappearance and recovery | A changed URL produced one authorized repeat submission. An interrupted worker claim, expired test lease and actual PostgreSQL restart produced exactly one new report. |
| 15–16 · Safety | Same-name conflict, shared address, stale approval, delegated write and cross-adult vault reads blocked. Revocation took effect on the existing session. Two-account HTTPS stack passed local readiness. |
| 17 · Backup and restore | Restored two profiles, 32 cases, 87 evidence events and nine simulated submission receipts. Zero sessions or grants. Both profiles suspended and consent invalidated. Global stop active. A retained volume was refused. |
| 18 · Browser and accessibility | Chromium at 1536 × 1024 and 390 × 844. Nine destinations plus two dialogs in each theme and layout combination. Zero automated WCAG 2.1 A/AA findings in 22 tested views. Other widths included 320, 768, 1080 and 1280 pixels. |
| 19–20 · Quality review | 315 Python tests passed. One Starlette TestClient deprecation warning. Ruff, TypeScript, Prettier, web build, browser smoke tests and high-severity Bandit checks passed. Locked dependencies had no known pip-audit or npm audit findings at review. |

No wrong-person submissions, duplicate recovery effects, unauthorized cross-profile access or false verifications caused by failures were observed in these tests. No real requests were sent. Python and stack checks ran on `29ea70009413d661e76f672aeea6bcf238bc0fe7`. Final UI wording and screenshot changes were rebuilt and retested separately. [Reproduction instructions](testing/validation.md)

## Installation and commissioning

### Isolated demonstration

Use a non-root Linux operator with Docker Compose v2 and Python 3.12. Plan for four virtual CPUs, 8 GB memory and 40 GB available encrypted storage. A cold build requires registry access. From the checkout run

```sh
./tools/demo.sh
```

Visit **http://127.0.0.1:3101** on that host. The lab automatically signs visitors into the same fictional household. Never enter personal information. Select **Run scan**, search **Exposures** for Atlas Search, review the disclosure, enable recurrence, approve, simulate submission, confirm and check twice at least one second apart. Then simulate reappearance. Use a fresh demonstration database for a new acceptance run.

### Household evaluation

1. Use a separate project and private storage. Copy `.env.example` to an ignored `.env`. Provision separate keys and passwords with `python3 -m app.bootstrap`. Protect the files and keep both keys offline separately from backups.
2. Configure operator UID and GID, exact private HTTPS origin and a trusted local TLS proxy. Keep the gateway on loopback, network access restricted and external flags disabled.
3. Validate Compose, build the API image, run migrations and start the worker. Use the optional backup profile or arrange regular encrypted snapshots. Create the administrator and second adult using the interactive CLI.
4. Each adult privately enrolls an authenticator and chooses consent and retention. Verify isolation, revocation, the emergency stop, worker health and restoration. The local readiness check cannot authorize external requests.

[Installation guide](deployment/install.md) · [Operations, troubleshooting and rollback](operations/recovery.md)

### External dependencies

No commercial AI, hosted automation, paid broker account or live mailbox is required for local use. An optional read-only TLS IMAP client needs provider-specific review, scoped credentials and deliberate egress. The default isolated network blocks this access. Optional Ollama guidance requires a loopback model. Neither a real provider nor a real model was used in the evidence run.

## Migration and remaining work

### Ready for a minimized sample

Reports accepts mapped CSV, TSV and flat JSON, separately for each adult. The owner previews schema and example values, maps columns, reviews reconciliation and duplicate counts, commits an encrypted batch or rolls it back. Comparison separates imported claims, local observations, missing brands and conflicting results. No automated Optery login or continuing account connection is required.

PDF support is limited to delimited text through an isolated converter. Screenshot evidence requires manual redaction and conversion to an inert image format. Scanned reports, OCR and arbitrary proprietary report formats remain unsupported. No authenticated export was available. The actual schema and completeness remain unverified. [Migration guide](migration/optery.md)

### Gaps to paid coverage

**All 648 reconstructed standard candidates still lack a demonstrated live integration.** The catalog helps an adult research a case. It cannot yet discover the person's listing, send a removal, monitor paid products or independently establish a real-world result. Shared controllers require evidence of actual product scope. A deletion statement may leave subscriber, sale or internal processing status unknown.

Priority work includes permission and route review for each pilot, isolated network workers, uncertainty handling for live delivery, provider authentication and durable inbox cursors. The current IMAP client inspects a limited recent batch. There is no SMTP, OAuth, autonomous link activation, automated personal-document redaction or unattended service enrollment. Additional work includes large archive support beyond the approximate 100 MiB logical limit, assisted account workflows, screen-reader testing, cross-browser checks and long-duration reliability measurements.

### Replacement decision

Maintain the current subscription. Validate each adult's actual inventory and high-risk exposures, compare missed detections and reappearances, measure independent evidence quality and manual effort, and observe at least two monthly cycles before reassessing. No subscription savings or real removal rate is demonstrated. [Roadmap and requirement status](implementation-ledger.md)

### Screenshots

The accompanying report includes full application captures from the synthetic environment. To reproduce them on a fresh instance, run the removal browser test with its `--out` option as described in the [test guide](testing/validation.md). Keep captures out of public source control.
