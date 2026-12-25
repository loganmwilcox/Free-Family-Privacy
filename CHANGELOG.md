# Change log

## Unreleased · Wave 3 technical preview

* Start one dry run in Browser tasks and optionally repeat checks weekly.
  View changed routes, save a redacted report and review eligible requests
  together. Two experimental first writes remain unqualified for removal.
* Keep independent holds for distinct records. Check approved prior names
  and changed listing addresses in supported controlled monitors.
* Diagnose mail connection failures and try optional Outlook.com device
  sign-in. New Autopilot snapshots omit provider credentials. Reconnect after
  restore. Review the [migration and recovery instructions](docs/operations/recovery.md).
* Restrict script loading, token changes, socket access, cross-recipient mail,
  ambiguous reports, stale model results and failed reminders.
  [Release gates and remaining work](docs/wave-3-results.md).

## Unreleased · household setup and delegation

* Invite adults from Settings, share a guided checklist, or let a named adult
  accept one exact sending plan. Each permission has its own stop code. See
  [household operations](docs/operations/household.md).
* Record a California DROP filing, get 45 and 90 day reminders and leave
  registered brokers out of recurring mail.
* Build matching installers and images for Intel and Arm. Version tags publish
  signed images and a release installer that needs only Docker.
* Redact an agent's name before a model reads a reply, address replies to a
  shared inbox alias and refuse image archives in a source checkout.

## Unreleased · scoped fallbacks and controlled replay

* Require the primary product and approved group at selection and delivery.
  Hold partial and ambiguous product claims for review.
* Preview fields per recipient, validate exact search and form payloads,
  constrain emailed continuations to one grant and recheck mailbox identity.
* Add offline workflow review tools, per-product drift checks and controlled
  TLS and mailbox replays. No new live removal definition ships.
  See the [test results and limitations](docs/route-replay.md).
* Add a guided local MCP pairing check, unused-code revocation and
  [client instructions](docs/agents/family-privacy/SKILL.md).
* Correct defects found in an [independent review](docs/route-replay.md#independent-review)
  of disclosure checks, suppressed fallback letters, disputed replies,
  cloud packets, blocked page traffic and relisted removals.

## 0.5.0 · Release candidate for independent review

### Household operations

- Guided enrollment, resumable private choices, local monitoring and a supervised, one-round pilot for one to three reviewed recipients.
- **Bring your own AI agent.** A connected agent can search people-search sites, fill approved opt-out forms and send them through a private browser on your computer. It never sees your details. Off by default and tested only on fictional sites. See [browser tasks](docs/operations/browser-tasks.md).
- **Lists you can do yourself.** The same tasks work by hand, with an optional form helper that types one approved email.
- **This is me.** Confirm a listing by ticking which saved details it shows. No retyping.
- Local analysis of authorized CSV and JSON-LD evidence for 16 public listing products, stronger matching of historical identifiers and grouped rechecks.
- Separate, expiring local guardian reviews. No dependent discovery or disclosure to brokers, agents or mail.
- Action Center exceptions, count-only agent reporting, daily or weekly digests, quiet hours and optional urgent alerts.

### Upgrade and review

Back up before upgrading. Migrations add encrypted guardian and browser work records. Reapprove mail and reselect and test everyday email alert destinations. Restores invalidate grants and exclude guardian records. See [recovery](docs/operations/recovery.md) and [qualification](docs/release-qualification.md). The optional agent browser installs its own pinned packages in `.private`. No catalog input changed and no real site was contacted. Browser helper packages from earlier builds no longer load.

### Corrected during qualification

- Agents could only read public instructions in a household. The form workflow existed only in the demo.
- The one-time pairing code failed with ordinary MCP clients, which start a server more than once.
- Released values went to whichever program held the pipe. They now stay in the private browser.
- Failed agent calls did not count toward the rate limit.
- Adult mail and browser requests could run on a profile whose birth details show a minor.
- A request nobody answered could not be tried again, and emailed confirmation links had no reminder.
- An older browser helper package could offer every saved detail on any page of a site.
- The review screen did not show the exact values to be shared.

## 0.4.0 · 2026-12-22 · Household privacy operations and review fixes

### Added

* **Discovery and rechecks.** Private search checklists, two-round checks, listing history, return alerts and redacted screenshots. The adult does the searching.
* **Search engines and custom websites.** Separate cases for the source page and each search index, with drafts, deadlines and appeals.
* **Reports** for 30 or 90 days as PDF or JSON, with counts only.
* **Local assistant connection.** Eight read-only tools over MCP. Off by default, with no way to approve or send.
* Reviewed instructions for 20 sites, marked once they are six months old.
* **Alerts to your everyday email.** A count of replies that need you, sent through the connected mailbox to an address you already saved.
* **[Browser helper](extension/README.md).** An optional extension that fills web-form opt-outs with details you choose. You solve any challenge and submit.
* **Not settled.** Reopen a request when a reply was sorted wrongly.
* Indiana, Kentucky and Rhode Island. The list now has the 20 states that 0.3.0 announced. It had 17.

### Fixed

* **Returning listings.** A listing that came back after two clean checks was shown as an ordinary sighting. It is now reported as a return, however long it took.
* **Broker says done, listing still there.** The case opens again after seven days.
* **Relatives.** A listing with a birth year your details cannot check is confirmed only by an email match.
* **"Maybe sent".** Mail refused before any content was sent is no longer held for you to check.
* **Backups** from earlier versions can be restored again.
* **Updates** stop the services that write or send before changing the database.
* **Redaction before cloud AI.** A saved middle name, a short surname, a reformatted address, a birth date or a link could reach the provider. Redaction is now broader and described as best effort.
* **AI only sees matched replies.** It used to see mail that matched no request. It can no longer supply links or mark a question or refusal as settled. Any fault falls back to local rules.
* **AI providers.** Retired models and settings that current models reject are gone. Type any model name. The default Ollama address now works from the container.
* **Matching without a reference** trusted a forgeable sender. It now needs a DMARC or DKIM pass recorded by your mail provider.
* **Spam** was read again every 15 minutes, which repeated its effects. Each message is read once and matched by reference only.
* **Links and deadlines.** Links appear only for the broker's own site or a known privacy portal, with the host shown. "We will respond within 45 days" is no longer shown as your deadline.
* **Alerts** lost during an outage or quiet period are sent later. A mailbox that stops working while reading now alerts you too.
* **Citations** for Minnesota and Maryland pointed to the wrong sections.
* Editing a plan no longer restarts the warm-up. Retry no longer triggers an immediate reminder. An "overdue" follow-up is offered only once it is overdue.
* California DROP is no longer listed for people outside California.
* Release workflow actions are pinned to exact commits.

### Upgrading

Run `./update.sh`, which makes a backup first. Three migrations end at `e8b2f6a9c4d3`. **Everyone needs to open Autopilot and approve the letter again**, because approvals now also cover the exact recipients. Nothing is sent until you do. If you use AI, open its settings, choose a model and save.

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
* A reproducible, attributed 2,141-candidate catalog. Individual guidance for 40 candidates. No commissioned third-party broker adapters.
* Owner-scoped findings, conservative matching, manual outcome tracking, seven visibility surfaces, voluntary and Tennessee request drafts, deadline reminders and private URL targets.
* Separate synthetic demonstration with 16 reserved sites, 10 simulated submission workflows, human approvals, paired verification, relisting and recurring remediation.
* Local claim staging, comparison and rollback, optional offline document conversion, review-only mail processing, optional local guidance, reports and minimized exports.
* PostgreSQL migrations, durable worker, loopback deployment gateway, encrypted snapshots, recovery and diagnostic tools. Synthetic desktop, mobile, accessibility and two-adult HTTPS regression exercises.

### Safety and compatibility

First application schema. Keep the data licenses with any applicable derivatives. External discovery, privacy requests, outbound mail, automatic confirmation and remote definition updates are unavailable. Configuration cannot commission them.

See [known limitations](docs/implementation-ledger.md) and [upgrade and recovery procedures](docs/operations/recovery.md).
