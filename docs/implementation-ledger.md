# Implementation ledger and roadmap

## Household privacy operations · unreleased

The table below describes the current implementation. Older version entries preserve the release history. See [operations](operations/privacy-operations.md), [provider maturity](brokers/assisted-coverage.md) and [validation](testing/validation.md).

| Milestone | Delivered and exercised locally | Remaining boundary |
| --- | --- | --- |
| Catalog and handoffs | 2,161 stable entries including Happierleads and MaxPreps. 20 public-source handoffs, with two restricted and one held. 1,345 entries have a mail or guided route. | No real broker has been live-qualified. Catalog inclusion never grants permission to act. |
| Discovery and evidence | Consent-filtered variants, historical periods, known URLs, separate contact choices, multi-signal matching, per-listing changes, claims and paired checks. Redacted grayscale evidence is encrypted and expires. | Real web access remains owner-led. Only the synthetic collector can establish independent public absence. |
| Scheduling and delivery | Case schedules, catalog changes, review queues and return detection. Mail fingerprints, shared holds, opt-in future recipients, reconciliation and repeated SMTP checks. | Prior mail plans require reapproval. Only the isolated simulation repeats a removal in response to discovery. |
| Search and private cases | Four engine guides, separate source and index histories, controller and eligibility records, voluntary drafts and escalation tracking. | Direct action and confirmation stay with the adult. Check legal deadlines independently. |
| Reporting and prevention | Overview, delegated case counts, 30- and 90-day snapshots, count-only PDF and JSON, prevention tips, imagery, preferences and breach-alert guides. | History reflects retention. No automatic enrollment with external services. |
| Local assistant | Eight read-only MCP tools over stdio including optional case statuses. Owner MFA, session expiry, revocation, minimized results and auditing. | Disabled by default. Requires a trusted operator and confidential local bridge. No network or approval tools. |
| Upgrade and review | Alembic `d47014d4c1ab`, authenticated reference conversion, backup restore, synthetic PostgreSQL and HTTPS checks. Regressions cover older URL lists and grants, changing identifiers, stale retries, stops and uncertain delivery. | Complete independent maintainer review before merge. Obtain separate owner authorization before any live acceptance. |

## Version 0.4.0

| Area | Status | Evidence and limits |
| --- | --- | --- |
| Review of 0.3.0 | Implemented and tested locally | Regression tests in `tests/test_v3_features.py` cover redaction, unmatched mail, model overrides, forged senders, spam, deadlines, links, alerts, warm-up and approvals. No independent human security review. |
| Everyday email alerts | Implemented but partially validated | Counts only, to a saved address. Tested against the local TLS mail server. |
| Browser helper | Implemented but partially validated | `extension/`. Filling and the popup are tested on synthetic pages in Chromium. The real toolbar click, Firefox and live sites are not. |
| AI and alert services | Implemented but partially validated | Request formats follow public documentation. No live provider was called. |
| Law citations | Research only | Checked against public sources on 2026-12-22. No legal review. New Jersey, Virginia, Colorado and Connecticut are cited by act. |
| Reply tuning on real mail | Blocked by external dependency | Needs real replies, reviewed privately by a household. |
| Checking that listings are gone | Deferred with justification | Needs live people-search traffic, which development excludes. The app reminds you to check again. |
| Portal adapters and per-broker email aliases | Deferred with justification | Portal forms differ per broker and often need a CAPTCHA. Needs supervised live testing. |
| Requests for children or parents | Deferred with justification | Needs a decision on proof of authority and what brokers accept. |

## Version 0.3.0

| Deliverable | Status | Evidence and limits |
| --- | --- | --- |
| Multi-jurisdiction letters & escalation drafts | Implemented, tested locally | 20 US state laws, EU/UK GDPR, and Canada PIPEDA with citations, statutory reminder windows (30/45/90 days), and 1-click follow-up/appeal drafts. Defaults to voluntary; adult must explicitly choose a law. Not legal advice. |
| Domain-fallback reply matching & spam scanning | Implemented, tested locally | Matches stripped-subject ticketing replies uniquely by verified broker domain + privacy subject, scans server-advertised Spam/Junk folders read-only, extracts plain-text summaries, portal URLs, and expiration timers. Tested on local TLS server; not yet measured on live brokers at scale. |
| Sender warm-up & retry controls | Implemented, tested locally | New mailboxes ramp 10/day → 20/day → configured cap over 4 days (opt-out available). Bounced/skipped requests can be manually retried. |
| Opt-in AI reply assistant (Ollama, Gemini, OpenAI, Claude) | Implemented, tested with mocks | Off by default. Cloud providers require explicit acknowledgment and local PII redaction. Output strictly validated JSON with deterministic rule fallback. Outbound calls run only inside `courier`. Tested with injected mock providers; live provider accuracy unmeasured. |
| Zero-PII push notifications | Implemented, tested with mocks | Supports ntfy, Pushover, Discord, Slack, and custom HTTPS webhooks. Sends aggregate counts and generic prompts only. Dispatched exclusively by `courier`. |
| Quick-copy web-form helper & official opt-out hub | Implemented, tested locally | 1-click owner-vault copy bar and 6-month tracked checklist for CA DROP, Google Results About You, OptOutPrescreen, LexisNexis, Acxiom, National Do Not Call, and DMAchoice. Web-form sites remain user-assisted (no CAPTCHA bypass). |
| Unified household Overview metrics | Implemented, verified in UI build | Overview displays real Autopilot progress once approved instead of empty case counts. |
| Live web-form / DSAR portal browser automation | Planned (next phase) | Requires isolated one-assignment browser worker, egress confinement, and human CAPTCHA handoff. |

## Version 0.2.0

| Deliverable | Status | Evidence and limits |
| --- | --- | --- |
| Outbound requests by email | Implemented, tested locally | Real SMTP and IMAP exchanges over TLS with a local server, on SQLite and PostgreSQL. No live provider or broker. |
| Route evidence | Implemented | Filed contacts were transcribed from the published registry on 2026-12-21. All 480 filings that overlap the pinned crosswalk agree on host and number. 255 mailboxes match a directory independently. Mailboxes are not tested. |
| Directory routes | Implemented, on by default except Europe | The corroborated and extended groups rest on role mailboxes at the broker's own domain. The owner approved this on 2026-12-21 and AGENTS.md records the rule. Expect more dead addresses here than among filed contacts. |
| Reply sorting | Implemented, tested locally | Pattern based, with English test phrases written for the suite. No measured accuracy on real replies. |
| Web-form sites | Assisted | Links and reminders. No automated submission or scanning. |
| Clean install | Automated in CI | The development sandbox could not pull container images. The CI install job is the evidence. |
| Independent security review | Not done | The courier holds the vault key and has general egress. Review that boundary first. |

The sections below record 0.1.0. Where they say that no message can be sent, the table above replaces them.

Reviewed 2026-12-21 for the Phase 1 engineering release. Each number refers to the corresponding section of the commission. A demonstrated result applies only to the scope in its row. Laboratory results use fictional subjects and reserved domains. No row asserts real broker efficacy.

## Mission, sources and engineering decisions

| Section and deliverable | Status | Evidence and limits |
| --- | --- | --- |
| 1 · Local operation without paid services | Complete and demonstrated | Fresh Docker build and private stack with no AI, cloud runtime dependency or subscription. Hardware, storage, administration, electricity and mailbox expenses remain possible. |
| 1 · Replace Ultimate with Expanded Reach | Not implemented | No validated live integrations. Keep the subscription during comparison. |
| 2 · Review and reconcile provided research | Complete and demonstrated | Full plan and 951 rows × 22 fields reviewed. All 951 matched distinct IDs without working-tier discrepancies. Original uploads excluded from reachable branch history and distribution. [Source report](research/broker-source-assessment.md) |
| 2 · Authenticated baseline | Blocked by external dependency | Account export pending. The supplied list is a reconstruction. |
| 3 · Eight named projects, additional projects and official sources | Complete and demonstrated | [Assessment with SHAs, forks, open work and code findings](research/upstream-project-assessment.md), [government registries](research/broker-source-assessment.md). Static review. One fork comparison unavailable. |
| 3 · Live effectiveness and exhaustive dependency assurance of third-party stacks | Research only | Source and test inspection cannot establish availability, benchmark accuracy, absence of vulnerabilities or delivery. No live benchmark run. |
| 4 · Adoption decision and licensing | Complete and demonstrated | [Original core decision](research/reuse-decisions.md), [licenses](research/license-inventory.md), separately attributed snapshots, byte digests and change notes. Review redistribution terms again before bundling binaries. |
| 5 · Modular application, worker, migrations and operating controls | Complete and demonstrated | [System](architecture/system.md), clean PostgreSQL migration and schema comparison, transactional worker, stopped restore and browser journeys. |
| 5 · Continuous operation at target home capacity | Implemented but partially validated | Restart policies, resource limits, retries, health, locked packages and digests. No long-duration home capacity, disk exhaustion or multi-host test. |

## Privacy and authority

| Section and deliverable | Status | Evidence and limits |
| --- | --- | --- |
| 6 · Threat model, data minimization and privacy review | Complete and demonstrated | [Threat model](security/threat-model.md), [impact assessment](privacy/impact.md), [independent review](security/independent-review.md) and [account review](security/auth-review.md). Project-internal review only. |
| 6 · Local login, MFA, owner isolation, private sessions and delegation | Complete and demonstrated | Argon2id, required household TOTP, step replay checks, CSRF and Host/Origin enforcement, session revocation, tests with two HTTPS accounts. Administrator has no automatic cross-profile access. |
| 6 · Sensitive records, evidence, key storage and archives | Implemented but partially validated | Context-bound AES-GCM, separate backup encryption and local provisioning checks. Metadata remains visible. Operators with keys and database can read data. No automated key rotation or hardware root of trust. |
| 6 · Audit, retention, stop, suspension and erasure | Implemented but partially validated | Bounded event codes and owner actions, profile and broker pauses, global stop, retention jobs and profile deletion tests. Database deletion cannot erase existing backups, copies, device traces or previously seen material. |
| 6 · Untrusted inputs, browser isolation and destinations | Partially implemented | Restricted schemas, inert URLs, scoped IMAP, offline document conversion, browser contract and blocked navigation. No general internet-facing browser worker, credential vault for remote accounts or production egress gateway. |
| 6 · Live transport, remote plugins and executable definitions | Deferred with justification | No reviewed live route. Extending worker privileges without an independent egress and side-effect review would risk unintended disclosure. |
| 7 · Independent profiles, histories and preferences | Complete and demonstrated | Encrypted name variants, address and contact periods, birth information, city/state, work, references and other identifiers. Completeness advice, discovery opt-in and per-broker allowlists. Shared values remain separate entries. |
| 7 · Management by another adult | Partially implemented | Owner can grant and revoke redacted, read-only case access. Delegated editing, legal representation and approval remain unavailable. |
| 7 · Per-action automation | Partially implemented | Reviewed exact grants and recurring revocation work for controlled recipes. No real auto-execution. |

## Registry, matching, workflows and law

| Section and deliverable | Status | Evidence and limits |
| --- | --- | --- |
| 8 · Normalization, overlay, source conflicts and coverage | Complete and demonstrated | [Matrix and import](brokers/coverage.md). Reproducible snapshots, versioned facts, exact reconciliation and quarantined contacts. 2,161 IDs, 40 secondary reviews, zero commissioned. |
| 8 · Rich broker metadata, controller and relationship graph | Partially implemented | Selected parent, alias, related product, route, contact, geography, provenance, history and workflow facts. Many access, fee, time, jurisdiction, supplier, health and validation facts are unknown. No transitive authorizations. |
| 8 · Shared controller suppression | Implemented but partially validated | One laboratory controller covers two separately verified brands. Real relationships remain research leads. |
| 9 · Household-only discovery and identity matching | Implemented but partially validated | Local findings, historical claims, alias and approximate matching, multiple signals, temporal conflicts, false-positive and missed-finding feedback. Synthetic directories exercise duplicate URLs, several listings and wrong identities. Scores have no calibrated population accuracy. |
| 9 · Live public search, search engines, account and portal adapters | Owner-assisted | Private search plans, index and source checks, manual findings and review tasks. No bypass of access restrictions or credentials for live websites. |
| 10 · Declarative removal lifecycle | Complete and demonstrated | [Controlled recipes](architecture/cases.md), exact preview, approval, optional recurrence, version and listing checks, scope binding, cooldown, confirmation and review on change. All effects stay inside the simulator transaction. |
| 10 · Voluntary, rights and custom requests | Partially implemented | Owner drafts, deadlines, appeals, private URL targets, follow-ups and manual outcome recording. No external dispatch, account actions, automatic terms acceptance or payments. |
| 10 · Safe retry of irreversible real requests | Deferred with justification | Requires provider-specific receipts, uncertainty handling, recovery and independent pre-dispatch authorization. Local idempotency cannot establish real-world delivery safety. |
| 11 · Tennessee rules | Implemented but partially validated | [Acts, exclusions, applicability and deadlines](privacy/tennessee.md). Owner attestations, voluntary default, rights drafts, receipt dates, one conditional extension, denials, appeals and escalation preparation. No legal review, automatic filing or independent eligibility determination. |
| 11 · Other jurisdictions | Deferred with justification | Separate legal research and verified eligibility are needed for every new ruleset. |
| 12 · Restricted visibility | Complete and demonstrated | Seven separate owner-reported surfaces including subscriber, authenticated, portal, public, internal, restrictions and search cache. Unknown or paid results cannot prove suppression. |
| 12 · Free channels and scope per real broker | Research only | Forty individual guides plus public directory and registry leads. No direct contact, free-account testing, subscriber check or independent validation. |

## Mail, evidence and recurring operation

| Section and deliverable | Status | Evidence and limits |
| --- | --- | --- |
| 13 · Local correspondence | Implemented but partially validated | Drafts, case references, bounded .eml review, sender and alias checks, deduplication, reply classes, expiration estimates and quarantine. Tests include spoofed, nested and malicious mail. Header agreement cannot establish sender authenticity. |
| 13 · Provider integration | Partially implemented | [Read-only IMAP over TLS](operations/mail.md) with aliases, header preflight, limited batch, active-case checks and retries. Test doubles only. Default network prevents provider access. No persistent mailbox cursor, OAuth, SMTP, DKIM validation or auto-click. |
| 14 · Evidence and status integrity | Complete and demonstrated | Five independent state dimensions, encrypted chronological events, signals, URLs, times, revision and method, paired checks on two occasions. Errors retain the previous observation and cannot verify removal. Applies to synthetic execution. |
| 14 · Screenshots and claims | Partially implemented | Offline fixture masks and redacted import format. Users redact their own evidence before conversion. No automatic live screenshots, tamper-proof external log or proof of internal deletion. |
| 15 · Durable scheduler and recovery | Complete and demonstrated | Database leases, token checks, controller serialization, spacing, retry backoff, quarantine, dead jobs, explicit retry, heartbeat, PostgreSQL restart and worker recovery. |
| 15 · Recurring monitoring and remediation | Partially implemented | Scheduled synthetic scans, reappearance and repeat authorization. Household cadence creates review work. Daily reminders and retention, monthly reports and catalog review, quarterly private review, optional mail poll and separate daily backups. No automatic live refresh, sending or definition updates. |
| 16 · Local inference | Implemented but partially validated | Optional loopback Ollama selection from fixed cautions, output validation and deterministic fallback. Tested with doubles and outages. No running model required. |
| 16 · Content-heavy AI assistance and repair | Deferred with justification | Mail, policy, screenshots and identifier prompts introduce privacy and injection risks. No proposed model changes can be installed or acted on. |
| 17 · Staged import and comparison | Complete and demonstrated | [Guide](migration/optery.md). Generic CSV, TSV and JSON, explicit subject and column mapping, preview, reconciliation, change checks, duplicate handling, encrypted claims, comparisons, history and rollback. |
| 17 · Documents and screenshots | Partially implemented | Isolated synthetic PDF and PNG conversion. Delimited text only, no arbitrary PDF extraction, OCR or automatic redaction. |
| 17 · Customer export compatibility | Blocked by external dependency | Await a minimized, locally inspected sample to verify real schema, dates, tier and field semantics. No account login needed. |

## User experience and delivery

| Section and deliverable | Status | Evidence and limits |
| --- | --- | --- |
| 18 · Overview, Family, Exposures, Brokers | Complete and demonstrated | Profile-scoped metrics and trends, account controls, identifier editing, searchable cases, evidence and catalog detail with capability boundaries. Separate demo. |
| 18 · Removals, Action Center, Monitoring, Reports, Settings | Implemented but partially validated | Local actions, drafts and approvals, job status, comparisons, aggregate export, access and retention controls. Infrastructure settings remain operator-managed. No outbound notifications, live browser takeover or completed remote request history. |
| 18 · Visual quality and accessibility | Implemented but partially validated | Desktop and mobile Chromium, light and dark themes, responsive width checks, 22 automated accessibility views. Manual screen-reader, other engines and physical devices remain open. |
| 19 · Priority and additional brands | Research only | All 13 priority and 10 additional names have individual guidance. Seventeen more reviewed. Corporate overlaps require scope verification. No selectors inferred. |
| 19 · Representative pilot and expanded catalog | Complete and demonstrated | Sixteen fictional sites, ten submission-capable sites, nine submission controllers. Scenarios cover forms, email, written replies, manual restrictions, duplicate and shared products, paired absence and relisting. Private requests are local drafts. |
| 20 · Regression and acceptance suite | Complete and demonstrated | [Validation guide](testing/validation.md) and [results](engineering-report.md). Zero observed wrong-person submissions, duplicate recovery effects, failed-check promotions or unauthorized reads in the controlled tests. These are finite checks. |
| 20 · Production validation | Blocked by external dependency | Live traffic, account credentials, submissions and household data excluded from development. No independent penetration test or long-term reliability record. |
| 21 · Deployment and recovery | Complete and demonstrated | [Compose and commissioning](deployment/install.md), separate demonstration, migrations, local admin, encrypted archives, support bundle, [recovery, updates and rollback](operations/recovery.md). TLS termination and encrypted storage are operator responsibilities. |
| 21 · Enabling external actions | Not implemented | Seven distinct controls. Uncommissioned settings fail closed. No configuration can create a live removal route. |
| 22 · Governance | Complete and demonstrated | Engineering rules, notices, security policy, architecture and data model, privacy and deployment guides, changelog, ledger and roadmap. |
| 23 · Parallel engineering and review | Complete and demonstrated | Separate research, security, registry, workflows, migration and UI tracks with integrated application, verification and cross-review. Corrective tests cover commit timing, revocation, verification pairing, retention, mail locks and access. |
| 24 · Clean local acceptance and handoff | Complete and demonstrated | [Engineering report](engineering-report.md). Release evidence includes browser captures of the actual synthetic installation. Production parity is outside the demonstrated scope. |

## Roadmap and acceptance gates

1. Reconcile one minimized report per adult locally. Compare every missing or ambiguous brand and conflicting claim. Preserve source dates and the distinction between reported and observed facts.
2. Independently review the 13 priority routes for authority, cost, field necessity, rights, confirmation, processing limits and product scope. Record current evidence per brand. Start with assisted steps after explicit authorization. Do not promote a guide directly into a dispatcher.
3. Add an isolated one-assignment browser service and an egress gateway. Test DNS rebinding, private destinations, redirects, new fields, expired sessions, resource exhaustion and reauthorization. Establish durable intent and uncertain-delivery recovery before permitting irreversible effects.
4. Validate scoped mail with a controlled provider, durable cursors and positive sender evidence. Review any outbound transport separately. Extend confirmation support only for verified case relationships.
5. Commission integrations individually. Recheck original and fresh URLs on separated dates. Publish maturity, limitations and observed error rates per route. Expand only after controlled recovery, no unauthorized disclosures and independent review.
6. Measure operational burden, resource usage and detection quality during at least two monthly side-by-side cycles. Compare each tier and individual, including high-risk sites, false positives, reappearances, manual effort, verification freshness and private visibility gaps. Keep the current service until the household accepts the evidence and residual gaps.
