# Implementation ledger

## Wave 3 · 25 December 2026

[Results and release gates](wave-3-results.md) · [product evidence](brokers/wave-3.md)
· [owner session](operations/one-adult-pilot.md).

* Added a sealed, owner-scoped inspection queue, fixed-code export, low-rate
  optional weekly checks, drift holds and atomic MFA approval for up to four
  separately identified records. The executor rechecks policy and lease
  before reads. Two first-request recipes now pin the initial script bytes.
* Added independent record holds, conditional former-name searches and
  controlled new-URL verification with another exact match before a new
  episode. No live product has this monitor enabled.
* Added staged connection feedback, one retry for temporary failures,
  experimental personal Outlook OAuth and credential-free Autopilot
  snapshots. Scoped delivery reports, model calls and replies to the
  approved mailbox. Rejected reminders preserve the original intent.
* Separate weekly public filing evidence from workflow activation.
  No automatic recipient changes and no imported upstream automation.
  Still missing a live removal, a real provider journey, a verified fallback
  and meaningful owner effort measurements.

What works today, how it was shown, and what is missing. The 0.5.0 baseline is preserved below the development notes. See the [qualification report](release-qualification.md) for test results and the [change log](../CHANGELOG.md) for history.

**Evidence levels**

| Level | Meaning |
| --- | --- |
| Local | Automated tests with invented people and local servers |
| Simulated | Works only in the built-in demonstration |
| Research | Read from public sources. Not tried |
| Live | Shown with a real service. **Nothing has reached this level** |

## Development since 0.5.0

### Wave 2 · 23 December 2026

Base main `e97c44a47fead6a9a9ec17d768a2218f6ea19234` after PR 12.
See the [measured results and remaining work](wave-2-results.md),
[product evidence](brokers/wave-2.md), [source register](brokers/wave-2-sources.md)
and [owner commands](operations/one-adult-pilot.md).

| Capability | Evidence | Boundary |
| --- | --- | --- |
| Six anonymous form inspections and two listing request programs | Archived public markup in inert Chromium and local first-write tests | No authenticated live acceptance, confirmation, absence or release qualification. Intelius remains sign-in only. |
| Unique match, submission, authenticated mail, second form, independent checks and relisting | Synthetic TLS, mail and headed Chromium using the existing workers and one grant | A single approved listing per adult and product. No shipped product authorizes the monitored path. |
| Exception handling | A challenge resumed after one accepted input. The mobile journey opened the exact task and preserved the duplicate hold on a private receipt. | A changed form stayed blocked. No recovery of unsaved work inside a lost browser. |
| Recovery and clients | Competing claims, interrupted mail and admission, restored visits, paired MCP SDK, Chrome digest and permission tests | No live provider, hosted AI or real toolbar connection tested. |

The five-selection mixed exercise yielded four accepted submissions, one
automatic confirmation, one separate mail claim and one independently
verified absence. The unattended completion rate was **20%** on fictional
services. No schema or dependency change. Encrypted visit metadata is
versioned by the approved recipe. Roll back using the matching pre-upgrade
archive with the old runtime, never an old dispatcher against new states.

### Earlier development

### Authorized agents and prebuilt images

| Capability | Local evidence | Limits |
| --- | --- | --- |
| Owner and named adult approve one mail plan | `test_delegated_sending.py`, PostgreSQL browser handoff and printable slip in `web/tests/household_sharing.py` | Both adults need accounts and fresh MFA. A broker may require separate proof. |
| Recheck permission for queued mail, reminders and visits | Local SMTP, signed-out revocation, agent changes, stale credentials and synthetic visit interruption in `test_web_fallback.py` | Cannot recall mail. No live recipe qualifies for delegated web access. |
| Separate addresses for a shared inbox | Exact alias, Reply-To and request reference tests, including the wrong recipient | Anyone with mailbox access can read both adults' mail. Provider alias delivery remains untested. |
| Linux amd64 and arm64 application, renderer and relay | Buildx outputs, checksum and binary inspections, `test_package_images.py`, native amd64 Compose installation, emulated Arm application import | Arm hardware, DSM and Pi deployment remain untested. Local archives are unsigned. |
| Automatic and manual bundle refresh | Workflow lint and local packaging fixtures | The first hosted build requires a merge or a manual run once the workflow is on main. |
| Signed release workflow | Workflow lint and simulated signature, missing digest, stale bundle and checksum failures in `test_scripts.py`. CI verifies a public signature with the pinned Cosign container and rejects the wrong signer | No public tag, registry push, live signing or signed pull was performed for this build. |

Migration `f506c0de0004` adds one revocable sending permission per owner.
It is excluded from encrypted exports. Downgrade disables affected grants
and stops or holds linked visits for review. See [delegation and mailbox
setup](operations/household.md#authorize-an-adult-to-send-a-plan),
[prebuilt installations](deployment/install.md#prebuilt-images) and
[recovery](operations/recovery.md).

### Household setup, checklist sharing and California DROP

| Capability | Local evidence | Limits |
| --- | --- | --- |
| Single-use adult invitation and authenticator enrollment | `test_household_manager.py`, `web/tests/household_sharing.py` | A stolen unused code can enroll an independent account. Share privately. |
| Revocable checklist changes by a second adult | Two browsers, stale-tab denial, owner and signed-out revocation, stop and recovery tests | No proxy approvals, vault access, mail or live visits. Separate read-only grants still apply. |
| Guardian draft for one confirmed listing | `test_dependents.py`, `test_dependents_browser.py` | Parent or legal guardian of a child or teen only. No child identifiers in the draft, no dispatch. |
| Private filing record and California email exclusion | `test_drop.py`, `test_web_fallback.py`, `test_backup.py` | Self-reported. No California connection, coverage determination or verified absence. |
| Setup diagnostics and guided hints | `test_cli_doctor.py`, `test_routes.py` and Compose smoke check | Clock and backup signals require independent checks. Site hints reuse existing research. |

See [operator instructions](operations/household.md) and the [trust boundaries](security/threat-model.md).
Migration `f505c0de0003` adds invitations, checklist grants and encrypted DROP
filings. Back up before upgrading. Downgrade removes those tables and DROP
reminders. Keep processing stopped and restore a compatible backup before
using an older release, since it cannot enforce a new DROP exclusion.

The [post-merge replay report](route-replay.md) records primary-product
fallback checks at proposal and dispatch, partial-reply handling, the
two-browser controlled removal and the separate emailed-form replays.
The [route inventory](brokers/route-evidence.md) tracks the 20 research
leads. Owner-qualified removal revisions, live submissions, authenticated
live confirmations and observed live absences all remain zero.

The [live check](brokers/live.md) covers the 20 explicit guided entries. One partial
PeopleConnect flow reaches an email request in offline Chromium replay. No real
submission or authenticated continuation has been attempted. New recipes use
the isolated browser services installed by setup. Earlier static-form and
personal-agent results below describe the previous paths.

The shared-client tests cover local MCP pairing, label recovery, separate
cloud packet consumption, ticket rotation, cross-adult rejection and an offline
Chrome form. The full Chrome toolbar flow, a hosted agent and real challenges
have no live results. No external report counts as proof of deletion.


Review coverage includes passive terms notices, distinct conflicting confirmation links and a stop during a browser visit. Ambiguous links now produce owner work while separate listing checks stay scheduled. Late receipts cannot overwrite a stop.

A second review added sentence-level notice handling, retries of outages before disclosure, one lane per adult in the dispatcher and mail matching from admission. Mailbox changes no longer cancel separately approved listing checks.

The [isolated Compose profile](operations/reviewed-removals.md) packages a private dispatcher, a networkless renderer and a separate HTTPS relay. The packaged sandbox ran a synthetic handoff. Offline archive replay supports one public PeopleFinders form inspection. The owner supplies all details and completes the request. No live pilot has occurred.

A follow-up review found that terms inside closed details, dialogs or popovers went unread before disclosure, and that a full renderer left the dispatcher waiting instead of refusing. Both are fixed with regression tests.

| Capability | Evidence | Limit |
| --- | --- | --- |
| Built-in submission, controlled email confirmation and direct rechecks | Local Chromium, TLS IMAP, sealed intents, delayed mail, two worker sessions | Disabled, only an inspection ships, no external qualification |
| One approval across two built-in sessions | Local 20-target runs, 390 px approval and owner handoff | One adult and operation, 32 sites total, 30 minutes, no live workflows |
| Automatic continuation after private human check | Exact response and form reference, expiry and stop tests | Only reviewed verification-only pages with a status endpoint, no generic CAPTCHA handling |
| Status-only MCP action | Isolated renderer protocol with synthetic sites | No hosted transport or real model |
| Guided coverage and audit | 179 unique URLs, 257 product rows, 14 research and search routes | Offline inventory only |
| Standalone planner | Mobile, offline cache, encrypted draft round trip and generic calendar | Local full-app preview and service selection only. No identity or approval transfer |

Read the [development report](post-05-report.md) for remaining work. The following
sections describe the prior release.

## Changes in 0.5.0

| Capability | Evidence | Limit |
| --- | --- | --- |
| Guided setup, saved letter choices, first monitoring schedule and single-round pilot | Local mobile browser, TLS mail fixtures | External account setup and human decision time unmeasured |
| Daily and weekly count digests, local quiet hours, optional urgent override | Local mobile and courier tests | No delivery guarantees or live provider checks |
| Shared task leases and priority, manual and mail overlap holds, recovery and reconciliation | Local API, concurrent claims and restart drills | Native mail and scheduler retain their specialized intent and lease records |
| A personal agent can search 12 sites, and fills and sends 6 reviewed removal forms, through a browser that hides the values | Local TLS sites, PostgreSQL, real Docker pipe, sandboxed Chromium | Off by default. No real site and no real model. CAPTCHAs, logins and new terms return to the adult |
| Approval per request until two have arrived, then approval per list | Local | Relies on the adult's honest answer |
| Recheck discovery permission after filling, before network access | Local regression suite | A request already sent cannot be recalled |
| Resume after an agent crash or restart, within the original time limit | Local | An interrupted submission needs the adult |
| Agent clients: MCP SDK ran a batch, Claude Code and Gemini CLI connected | Local, no model run | ChatGPT and hosted apps are not supported. Codex CLI connection untested |
| Confirm a lead by ticking saved details | Local mobile browser | The adult can be mistaken |
| Adult requests refused when birth details indicate a minor | Local | A profile without birth details relies on the adult |
| 12 research destinations and seven owner-assisted form handoffs | Research and local fixtures | ThatsThem's form needs details an agent is never given |
| Emailed confirmation links | Reminder only | The adult opens them |
| Local CSV and JSON-LD lead discovery for 16 products | Local | No fetch, native broker export guarantee or independent verification |
| Separate guardian records, private review holds, expiry and revocation | Local | A declaration cannot establish legal authority. No external action or backup of these records |
| Upgrade from 0.4.0 and restore of the old backup with both images | Local PostgreSQL | Roll back with the matching pre-upgrade archive |

## Requests and replies

| Capability | Evidence | Limits |
| --- | --- | --- |
| One approval, then email requests, one reminder and a new round every 180 days | Local | No real provider or broker |
| Approval tied to the exact letter, details, recipients, brands and sender | Local | A changed contact is held until reviewed |
| No repeat after a possible delivery, crash or retry | Local | The adult reconciles uncertain deliveries. A restored backup does not know about later letters |
| Consent, pauses and stops checked again just before sending | Local | A message already handed over cannot be recalled |
| Replies sorted, with deadlines and safe links | Local | English patterns written for the tests. Accuracy on real replies is unknown |
| State, EU, UK and Canadian law citations | Research | No legal review. Voluntary by default |
| Optional AI summaries | Local, with stand-in providers | Off by default. Redaction is best effort |
| Alerts with counts only | Local, with stand-in providers | Email alerts cannot report that the mailbox itself failed |

## Finding and watching listings

| Capability | Evidence | Limits |
| --- | --- | --- |
| Catalog of 2,161 entries, 1,345 with a mail route or guided form | Research | Contacts are untested. Entries can overlap |
| Private search checklists and 20 reviewed site instructions | Research | The adult searches. Notes are marked out of date after 180 days |
| Matching with an exact name and either email plus another signal or phone plus birth year | Local | Scores are not calibrated. Uncertain matches go to the adult |
| Returns reported after two clean rounds, however long after | Local | Depends on the adult's checks |
| Cases that open again when a listing outlives a broker's claim | Local | Needs a sighting seven days or more after the claim |
| Automatic discovery and independent verification | Simulated | No real site. None planned without separate review |
| Search-engine cases for four engines | Local | The adult submits refresh requests |
| Custom websites, with drafts, deadlines and appeals | Local | The adult sends the request |
| Web forms by hand: ranked list, quick copy and browser helper | Local | No live site, Firefox or real toolbar click. CAPTCHAs stay with the adult |

## Household, privacy and operation

| Capability | Evidence | Limits |
| --- | --- | --- |
| Separate encrypted profiles, required authenticator, revocable read-only sharing | Local | Whoever holds the computer and keys can read the data |
| Every route tried as another adult and as a delegate | Local | |
| Reports for 30 and 90 days as PDF or JSON, counts only | Local | Broker claims, own checks and verified absence are counted apart |
| Local assistant connection (MCP): eight read-only tools, 15-minute access | Local | Off by default. Cannot approve, send or change anything |
| Scheduler with leases, retries and crash recovery | Local | No long-running home test |
| Encrypted backups and restore, including older archives | Local | Tested at small size |
| Prior release qualification from 0.3.0, failed upgrade, downgrade | Local, PostgreSQL | |
| Clean install, upgrade and network isolation in containers | CI | |
| Only the courier has internet access | CI | Destinations are limited in code, not by a network filter |
| Accessibility | Local, automated | No manual screen-reader test |

## Not implemented

| Item | Why |
| --- | --- |
| Web-form submission without an agent of your own | The app has no browser of its own. CAPTCHAs will not be bypassed |
| ChatGPT and other hosted apps as agents | They need a server reachable from the internet |
| External requests for dependents | No provider-specific review of legal authority, eligibility and proof |
| Outlook.com, Hotmail and Proton mailboxes | They do not accept app passwords from other programs |
| Automatic updates of broker data | Changes arrive only with a reviewed release |

## Next steps

1. Independent security review, starting with the courier.
2. A supervised trial by one consenting household, following the [owner acceptance procedure](operations/privacy-operations.md#separate-owner-acceptance).
3. One observed agent request on one real site, following the [owner trial](operations/browser-tasks.md#owner-trial).
4. A network filter in front of the courier.
5. Tune reply sorting on privately reviewed real replies.
6. Recheck the 19 priority web forms and record the date for each.

### Standing web removal checks

The combined approval, mailbox matching, one-use confirmation and scheduled
returning-record checks have local coverage in `tests/test_standing.py`.
See the [operations and security notes](brokers/live.md). No live email
link has been opened and no removal has been qualified.
