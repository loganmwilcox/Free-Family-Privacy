# Change log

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
