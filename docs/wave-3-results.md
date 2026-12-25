# Wave 3 qualification report

**25 December 2026 · Hold the functional public beta.** A private technical
preview can exercise useful workflows. There is no measured basis to invite
households to rely on unattended real-world removal or cancel another service.

[Start one owner session](operations/one-adult-pilot.md) · [Broker-by-broker evidence](brokers/wave-3.md)
· [Mailbox setup](operations/autopilot.md) · [Recovery](operations/recovery.md)

## Measurements

| Measure | Result and denominator |
| --- | --- |
| Bundled catalog | 2,161 entries, 1,345 IDs with a guided or email route. |
| Unique broker products | 257 distinct mapped product IDs across 246 guided definitions and 179 URLs. A global count of distinct real products or controllers has not been established. |
| Mail coverage | 977 deduplicated candidate addresses covering 1,110 IDs. 493 filed, 47 corroborated, 356 listed, 81 European. These groups count destinations. Zero live-tested deliveries or equivalent listing fallbacks. |
| Executable integrations | One general SMTP/IMAP engine, two limited browser first-request pilots, one PeopleConnect sign-in action. Zero complete released browser removals. Six form comparisons and six page checks. |
| Authorized live work | 0 selected live cases, 0 submissions, 0 confirmations, 0 independently verified real removals, 0 pending live checks. 0 live-qualified workflows against a target of five. |
| Controlled mixed cohort | Five selected, two initial web requests and two initial letters, one authenticated browser follow-up, one letter with a suppression claim, one independently observed absence. |
| Unattended completion | Controlled 1/5 (20%) counting only verified absence, including the blocked request in the denominator. Live rate undefined. |
| Owner interventions | One scripted challenge action in five selected (20 per 100), excluding initial setup and approval. One outstanding change-of-form intervention. Four cases lacked independent proof including that exception. No live rate. |
| Owner active time | Unmeasured. The harness took 0.009 seconds to inject the challenge input. This cannot estimate reading, decisions or human effort. |
| Incorrect disclosures and duplicates | None observed across the five controlled requests. No live denominator. No independent production safety estimate. |

The mixed trial is `tests/test_wave_two.py::test_mixed_plan` rerun with the
packaged renderer and local test dispatcher. The second POST on one case
completes a different form. It is excluded from the four initial requests.
A changed form stopped one case. The mail channel continued while another
case awaited an actual control input. Test reports are separate cohorts.
Never add the following demonstrations to that numerator.

## Background and household trials

* **Packaged, signed out.** `tests/packaged_background.py` launched the
  installed application image without networking, secrets, API or dashboard
  and used the shipped renderer through its Unix socket. The executor loop
  found one listing and sent one request. The courier cycle read an
  authenticated synthetic message. A secondary form submitted once, followed
  by direct, fresh and alias checks across two rounds. One verified absence
  and zero inputs after the fixture grant. The trial took 44.42 seconds.
  Test-only rules, TLS endpoints, IMAP, SQLite and a simulated clock replace
  the live network, production database and natural waiting periods.
  This does not demonstrate multiple days of ordinary daemon uptime.
* **Recurrence.** `test_recurring_listing.py` covers different former names,
  URL changes after a prior clearance, explicit absence on the old URL,
  corroboration on the new address and repeat matching. A positive result
  breaks a negative streak. A direct and discovery disagreement cannot send.
  The same-broker batch test keeps separate case holds and stops. Multiple
  completed live cases for one product remain untested.
* **Onboarding.** Local Chromium ran enrollment, household sharing, onboarding,
  planner, visit handoff, notifications, agent and Autopilot journeys. The mobile
  fixture measured 17 controls in 10.9 seconds for local setup and 28 in
  22.2 seconds for the one-letter pilot including a pause. These are scripted
  actions. Onboarding ran three accessibility checks and household sharing
  fourteen. The planner passed the local web path. Managed Chromium blocked
  direct file opening. The 390 and 1280 pixel owner journey exercised reload,
  two listings with one actual password and authenticator review, revocation
  and receipt reconciliation without an executor or external request.
* **Connectivity.** See the [network breakdown](brokers/wave-3.md).
  A credential-free packaged Gmail IMAP probe stopped at the public-address
  check and implicit SMTP received connection refused before authentication.
  No private login was available or requested. Outlook device flow, renewal,
  temporary failures and token destruction were tested offline. Do not
  interpret mailbox catalog counts as delivery or provider compatibility.

## Installation and security evidence

Main at start was `45e92222e04fbd54d5c606b59bcc1d6664c97ebe`, the merge of
PR 13 with Wave 2 head `d221e2f71db4b7e0165a0b1252c601acb77580ed` in its history.
[Main CI](https://github.com/loganmwilcox/Free-Family-Privacy/actions/runs/51802202921)
and the [image refresh](https://github.com/loganmwilcox/Free-Family-Privacy/actions/runs/51802202862)
succeeded. Consult the PR checks for the exact candidate revision.

* Linux AMD64 Docker on the cloud host, with a clean project and isolated
  volumes. Source installation needed the documented build CA on this
  inspected network. Upgraded against the same database and keys. A VFS
  replacement exhausted space. Retiring obsolete test layers and rerunning
  setup recovered it. All nine services ran, Alembic reported no drift,
  both renderer smoke tests passed, diagnostics passed, and a restarted
  worker regained health. Restored an old archive on the old version and
  a new one into another empty project. Both remained stopped for processing.
  This local no-account installation contained no real household data.
  GitHub's separate upgrade job exercises populated demo recovery.
* No native Windows or macOS host and no ARM64 builder or emulator in the
  local trial. No release signing, publishing, deployment or image refresh
  was performed for this preview. Use an exact-commit source archive and
  build all components together. A source checksum does not attest to the
  resulting image bytes.
* Project-internal independent review covered Wave 1 and 2 and the new
  changes. [Corrections and residual risks](security/wave-3-review.md).
  Local tests ran in groups. A run interrupted by exhausted disk also hit
  timeouts and a recurrence failure. All 48 checks in the affected group
  passed on isolated rerun. This is distinct from CI on the final revision.

## Acceptance, missing evidence and next actions

| Criterion | Evidence and blocker | Next action | Owner authorization |
| --- | --- | --- | --- |
| A · background | Controlled packaged trial passed. No multi-day live chain. | Qualify one product and let two independently scheduled observations mature. | Required for the live case. |
| B · broker | All packaged TCP starts failed. No authenticated receipt or actual removal. | Run the local dry session. Review missing dynamic resources before enabling new steps. Validate a receipt, then check absence. | Local public check opt-in and separate listing approval. |
| C · provider | Gmail connections stopped before auth. No live mailbox or OAuth consent. | Use a dedicated Gmail account, verify both logins and approve a small relevant pilot. Check delivery, bounce and authenticated replies. | Required locally. Never send credentials to a reviewer. |
| D · mixed plan | Five controlled cases, one blocked. No live combined cohort. | Repeat under approved mail and qualified site grants with ordinary delays. | Required for live work. |
| E · recurrence | Synthetic URL change and two listing holds passed. No released discovery monitor. | Validate current listing selection, false positives, new URLs and independent outcomes on one product. | Required for personal searches and recurrence. |
| F · effort | Scripted controls only. No human active time. | Measure actual local setup, approval and exception time with a consenting adult. Keep only aggregate counts. | Required. |
| G · distribution | Linux AMD64 exercised. No native desktop or ARM64 results for this revision. | Run matched image, restore and rollback checks on those platforms. Verify signatures in the release environment. | No for isolated labs. Yes for publishing, signing or changing an installation. |
| H · safety | Internal review and targeted regression checks. No external production assessment. | Review the final changes and every new live provider and product boundary. Stop promotion on any high finding. | No for offline review. |
| I · regression | Local grouped checks and GitHub jobs. Direct file opening blocked by managed browser policy. | Confirm the PR head is green and repeat the offline-file check on a compatible desktop. | No for disposable CI. |

## Launch decisions

1. **Technical preview** — limited to informed testers on the tested Docker path with passing revision checks. Use synthetic profiles first. A pilot can send actual personal information.
2. **Functional public beta** — hold. First remove the network and current-resource uncertainty on the owner's machine. Next validate a real mailbox and one authorized end-to-end removal with independent absence. Then confirm provider and platform safety, measure intervention burden and expand toward five independently qualified products. No synthetic result substitutes for this gate.
3. **Commercial-service replacement** — hold. Requires broad live coverage, longitudinal recurrence and effort data, and an authorized side-by-side comparison with the household's Optery coverage. No such comparison took place.

### Short announcement draft for a technical preview

Free Family Privacy is a self-hosted technical preview for households. You
can review a privacy letter, choose recipients, schedule email requests and
track replies. A local dry run checks 12 public pages. Two experimental
browser pilots can attempt a first request. Real mailbox delivery and
independently verified broker removals still need field testing. No paid
AI is required. The source is available for noncommercial use.

## Reproduction

On a disposable Linux installation with the project test environment and
its own Compose project name beginning with `fp-test-`, run setup before
these checks. Never point them at a household. The last command requires
a local Linux Python 3.12 test environment compatible with the image.

```sh
python -m app.registry
pytest -q
FP_TEST_PACKAGED_RENDERER=1 pytest -qs tests/test_wave_two.py tests/test_recurring_listing.py
python tests/packaged_background.py
```
