# System design

## Background qualification

The signed-in adult previews a release manifest in Action Center. The API
saves one sealed inspection row per adult. A separate loop in the executor
leases one site, rechecks the owner, policy, expiry, stops and broker pauses,
then makes bounded anonymous GETs through the HTTPS relay. The networkless
renderer parses forms with scripting off. Matching pilots also check listed
resources without executing them. Export is a fixed projection. This path
cannot approve a write.

A second, MFA-protected transaction binds the session, exact listing decisions,
recipe and identity. Additional records receive separate database keys and
duplicate holds. A current recipe and authority are required again on each
action. A changed definition cannot resume an old approval. An admitted
write with a lost response stays held. The browser renderer and relay own
separate group-restricted Unix sockets, mounted read-only in the executor.

The courier alone handles optional Outlook device authorization, renewal,
SMTP and IMAP. A consent check precedes optional model use and withdrawn
model output is discarded. The recurring engine supports authenticated links,
codes and separately reviewed secondary forms. Only controlled recipes
currently demonstrate that full lifecycle. No runtime process retrieves
executable broker definitions from a directory.

## Trust boundaries

Family Privacy is an original modular monolith. The HTTP server, local management commands, scheduler and optional backup process use one domain model. It uses established libraries for transport, cryptography and storage, and separately licensed directory facts.

```mermaid
flowchart LR
  Adult[Private browser] --> TLS[Operator TLS proxy or loopback demo]
  TLS --> Gate[Loopback Nginx gateway]
  subgraph Frontend network
    Gate --> API[FastAPI + local React files]
  end
  subgraph Internal database network
    API --> DB[(PostgreSQL)]
    Worker[Scheduler process] --> DB
    Migrate[One-shot Alembic and bootstrap] --> DB
    Archive[Optional backup process] --> DB
  end
  Courier[Autopilot mail process] --> DB
  Courier -->|TLS 465, 587, 993| Mail[Your mail provider]
  Archive --> Store[Encrypted files on operator storage]
  API --> Lab[In-process synthetic directory only]
  Converter[Optional offline document container] --> File[Owner-reviewed inert package]
  File --> Adult
```

The gateway alone publishes a port, on loopback. It has no database network, credentials, access logs or application assets. The API, migration, scheduler and backup containers lack ordinary public egress. The courier has egress, and its code dials only the mail hosts each adult configured. It runs only under the `autopilot` Compose profile. Runtime services drop capabilities and use read-only roots. PostgreSQL has no published port. The DB bootstrap uses distinct superuser, schema-owner and runtime passwords. The schema owner runs migrations. Runtime credentials have table DML and sequence access, no schema creation or database superuser rights. A compromised API or scheduler can still decrypt household data. This is a trusted application boundary, not protection against a hostile operator.

The Playwright contract test intercepts every request in an offline context with only the approved synthetic assignment. It runs in development, separately from the service. No household browser worker ships in Compose. The optional [agent browser](../operations/browser-tasks.md) runs on the adult's computer with no database or Docker access of its own beyond the private pipe. A future server-side browser must have its own process and credential-free network, no vault imports, no Docker socket, a single assignment and enforced egress at connection time. Do not place a real web adapter in the API or scheduler.

## Stored data

| Table family | Authority and invariants |
| --- | --- |
| `users`, `web_sessions` | One local opaque handle per adult. Argon2id hash, encrypted TOTP seed, replay step, throttling and server-side session digests. Cookie token never persisted directly. |
| `profiles`, `delegations` | Unique owner, encrypted identity fields and discovery/disclosure choices, policy version, pause, consent, frequency and retention. Grants permit read-only case summaries. |
| Registry files | Checksummed immutable data projection plus optional local CSV overlay. Stable IDs, independent source claims and conflicts. No live capabilities inferred. |
| `cases`, `case_evidence` | Unique subject/brand case, immutable sequence of encrypted observations and an optimistic revision. A single case may represent several listings. Separate exposure, workflow, response, verification and health columns. |
| `case_submissions`, `fixture_listings` | A unique subject/controller/generation receipt and separately queried simulated site state. These are synthetic effects in the same database transaction. |
| `custom_targets`, `rights_records` | Encrypted private references, manual outcomes, jurisdiction basis, existing request dates, reminders and appeals. |
| `mailboxes`, `autopilot_grants`, `outreach`, `guided_checks` | Sealed mail credential, digest-bound approval, one row per adult, contact and cycle, and the web-form checklist. Request state is separate from cases and never counts as verified absence. |
| `messages`, `import_batches` | Deduplicated encrypted review summaries and staged or mapped historical claims. An imported assertion has no authority to update case observations. |
| `jobs`, `domain_limits`, `tasks` | Recurring work with due times and lease tokens, controller admission limits and human tasks with unique open keys. Job arguments contain opaque keys. |
| `browser_grants`, `browser_work` | An expiring owner-session grant and a one-to-one extension of the shared task. Only the gateway sees the private pipe secret. A browser lease and outcome survive a crash. |
| `browser_tasks`, `agent` | Owner-approved browser sessions, scoped leases and the private pipe. `tools/privacy_browser.py` runs outside the application and keeps values from the agent. |
| `dependents` | Encrypted local guardian reviews bound to one adult account and profile. No mail, delegation, agent or external action. |
| `installation`, `reports`, `audit` | Authenticated mode sentinel, stops and heartbeat. Encrypted aggregates. Minimal event codes and opaque IDs in the audit trail. |

Database IDs, counts, broker relationships, timestamps, account handles and status metadata remain visible. A key plus compromised database is a privacy incident. AES-GCM envelopes use random nonces and context-specific keys via HKDF, including row and subject scope. A distinct Fernet key protects the logical backup. See the [excluded records](../operations/recovery.md#upgrading-to-050). Never store both keys beside an archive. Loss of either can make recovery impossible.

## Authorization and processing

```mermaid
sequenceDiagram
  participant A as Adult
  participant S as API
  participant D as Database
  participant F as Synthetic directory
  A->>S: Request a check
  S->>D: Check account, ownership, consent and stops
  S->>F: Read synthetic results
  S->>D: Persist observed evidence and current proposal
  A->>S: Approve exact token and optional recurrence
  S->>D: Bind identity version, route, scope and generation
  A->>S: Submit simulation
  S->>F: Recheck identity, listing and expected form
  S->>D: Record one receipt per controller generation
  A->>S: Process simulated confirmation
  S->>D: Change fixture visibility, keep evidence unverified
  loop Two separate observations
    S->>F: Read original URLs and fresh search
    S->>D: Record paired results and timestamps
  end
```

Server dependencies use function-scoped transactions. A commit failure prevents a successful HTTP acknowledgement. Approval tokens are checked with authenticated state, never as a substitute for account authorization. Worker claims use short transactions, row locks and compare-and-set leases. A stale token cannot publish after interruption. Local effects and completion commit together. Database disconnects cause a reconnect and new claim after lease expiry. Automatic retry is safe here only because no irreversible real-world submission occurs.

The scheduler refreshes jobs every 30 seconds. Standard monitoring follows the adult's weekly, monthly or quarterly setting. With monthly monitoring, confirmed or reappeared cases receive a weekly check. For real records this is a private review task. A quarterly private-broker check, monthly catalog review and aggregate report, and daily deadlines, verification and retention jobs remain separate. Optional configured mail is checked every 15 minutes. Global stop pauses housekeeping too. Profile suspension leaves local retention available. The backup loop has a separate daily schedule and continues protecting data during stops.

A claim expires after 180 seconds. Controller work is serialized and separated by at least five seconds. Errors back off by one and two minutes, then the third failure quarantines the controller and creates a dead job. Tasks remain available for human review. Any future irreversible external submission needs a separate intent, receipt and uncertainty protocol. Never retry an uncertain external effect under these scheduler semantics.

## Optional local advice

`app/advice.py` ranks predefined cautions for case guidance. The rules produce a useful response when the model is disabled, unavailable or invalid. The only allowed address is the API process's loopback Ollama endpoint on port 11434. The payload contains fixed caution descriptions selected from state codes. No external text, real names, IDs, broker names, screenshots or messages enter the model. The response must choose one eligible enum value. The displayed sentence is a constant. There are no tools, commands, approvals or write permissions. Stock Compose includes no model. An operator choosing a local model must provide it in an isolated loopback context. The same-scope status codes may reveal that review is needed. Model tests use a test double.

## Operational limits

The design targets a small household. The API returns profile-scoped histories and a catalog summary, with a separate detailed broker lookup. Full imports and long evidence histories can increase memory and latency. Database-level tenant partitioning, independent log notarization, hosted account recovery, live browser egress and incident notification delivery are outside this release. Do not infer production hardening or broker success from the simulator.
