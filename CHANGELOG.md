# Change log

## 0.3.0 · 2026-12-22 · Smarter Autopilot, Opt-In AI & Multi-State Rights

### Added

* **Multi-jurisdiction privacy letters.** Adults can optionally cite their state or regional law (20 US state privacy laws including CCPA/CPRA, VCDPA, CPA, CTDPA, TDPSA, OCPA, NJDPA, TIPA, plus EU/UK GDPR and Canada PIPEDA) with statutory reminder windows (30 or 45 days) and 1-click follow-up/appeal drafts with regulator links.
* **Optional AI reply assistant (off by default).** Plug in a local Ollama model or bring your own API key for Google Gemini, OpenAI (ChatGPT), or Anthropic Claude. Cloud providers require explicit acknowledgment and automatically scrub household PII locally before sending; deterministic rules remain the fallback.
* **Zero-PII push notifications.** Optional alerts via ntfy, Pushover, Discord, Slack, or custom HTTPS webhooks when a broker reply needs attention (including urgent expiring confirmations) or a mailbox needs reconnecting—never transmitting names, addresses, or broker names.
* **Stronger Autopilot reply & delivery engine.** Domain-correlated fallback matching for ticketing systems that strip `[FP-...]` subjects, read-only Spam/Junk folder scanning, encrypted plain-text reply summaries, portal URL & expiry detection, automatic mailbox warm-up (10/day → 20/day → target), and manual retry for bounced/skipped requests.
* **Easier web-form holdouts & official opt-out hub.** Added a 1-click quick-copy details bar for people-search web forms and a tracked checklist for free official tools (California DROP, Google Results About You, OptOutPrescreen, LexisNexis, Acxiom, National Do Not Call, DMAchoice).
* **Unified household dashboard.** Overview metrics now display real Autopilot progress (brokers contacted, settled, needing action, quick opt-outs done) once Autopilot is active.
* **Multi-arch Docker release workflow.** Added `.github/workflows/docker.yml` to publish `linux/amd64` and `linux/arm64` images to GHCR on tagged releases.

### Upgrading

Run `./tools/backup.sh`, then `./update.sh`. One Alembic migration (`b4c9d2e8f1a3`) adds `ai_configs` and `notification_configs`. AI and push notifications ship disabled by default.

## 0.2.0 · 2026-12-21 · Autopilot

### Added

* **Autopilot.** One approval, then email requests, reply sorting, a reminder, repeat rounds and a monthly summary. See [the guide](docs/operations/autopilot.md).
* 977 broker contacts covering 1,110 brokers, 493 of them filed with the California regulator. 19 registered brokers new to the catalog.
* A ranked checklist of web-form opt-outs with direct links, and a pointer to California DROP.
* [PolyForm Noncommercial license](LICENSE.md). Anyone may use, change and share the project, but not sell it.
* `./setup.sh` and `./update.sh`. A household can run on one computer without a TLS proxy.
* QR code for authenticator setup. Continuous integration, including a clean install.

### Fixed

* A household needed two adults to pass the readiness check. One is enough.
* **Run scan** in household mode scanned nothing. It now opens Autopilot.
* Account creation hid the reason for a rejected username or mismatched passphrase.

### Upgrading

Run `./tools/backup.sh`, then `./setup.sh`. One migration adds four tables. Autopilot stays off until you follow [these steps](docs/operations/autopilot.md#turn-it-on). Archives from 0.1.0 can only be restored with 0.1.0.

## 0.1.0 · 2026-12-21 · Phase 1 engineering release

### Added

* Private FastAPI and React application with independent adult login, enforced household MFA, encrypted vaults and revocable read-only case access.
* A reproducible, attributed 2,141-candidate catalog, including all 951 reconciled baseline entries. Individual guidance for 40 candidates. No commissioned third-party broker adapters.
* Owner-scoped findings, conservative matching, manual outcome tracking, seven visibility surfaces, voluntary and Tennessee request drafts, deadline reminders and private URL targets.
* Separate synthetic demonstration with 16 reserved sites, 10 simulated submission workflows, human approvals, paired verification, relisting and recurring remediation.
* Local claim staging, comparison and rollback, optional offline document conversion, review-only mail processing, optional local guidance, reports and minimized exports.
* PostgreSQL migrations, durable worker, loopback deployment gateway, encrypted snapshots, recovery and diagnostic tools. Synthetic desktop, mobile, accessibility and two-adult HTTPS regression exercises.

### Safety and compatibility

First application schema. Keep the data licenses with any applicable derivatives. External discovery, privacy requests, outbound mail, automatic confirmation and remote definition updates are unavailable. Configuration cannot commission them. The existing subscription remains necessary while coverage and operational efficacy are unproven.

See [release evidence](docs/engineering-report.md), [known limitations](docs/implementation-ledger.md) and [upgrade and recovery procedures](docs/operations/recovery.md).
