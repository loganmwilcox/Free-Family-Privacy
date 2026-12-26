# Family Privacy 0.5.0 release qualification

**Current preview decision** · [Wave 3 results and gates](wave-3-results.md).
The earlier 0.5.0 measurements below are historical. No live removal or
authenticated real-provider journey has been demonstrated.

**Post-merge development remains unqualified.** See the separate
[results and remaining work](route-replay.md) and [pilot prerequisites](operations/one-adult-pilot.md).
The primary-site correction, replay code and offline audit do not activate
any new production workflow. No live run or release was authorized.

This page records the previous release. The [post-0.5 development report](post-05-report.md)
covers the new branch. Its built-in executor has no live qualification.
The new code remains on hold for independent review. The following decision
applies only to the prior release.

**Decision: ready for owner review and a supervised trial. Not ready for unattended use on real sites.** Nothing here has contacted a real broker, mailbox, person or AI model. Merge only after the owner has reviewed it.

All results use invented people, generated credentials, local mail servers and local TLS pages. See the [implementation ledger](implementation-ledger.md), [threat model](security/threat-model.md) and [change log](../CHANGELOG.md).

## Status by capability

| Status | Capabilities |
| --- | --- |
| **Works, shown locally** | Guided setup and email pilot. Recurring mail with one reminder. Reply sorting. Monitoring, rechecks and return alerts. Listing confirmation. Agent sessions with approval, scope, revocation, resume and exceptions. Separate adults. Reports, digests, encrypted backup and restore |
| **Only assisted** | CAPTCHAs, logins, payments and new terms. Emailed confirmation links. ThatsThem and any site without a reviewed form. Search engines and custom websites. Proof of removal, which rests on the adult's own checks |
| **Demonstrated on fictional sites only** | Agent search originally covered 11 sites. Spokeo adds a twelfth search through the same checks. Agent removal through 6 reviewed forms. Browser helper extension |
| **Agent clients actually connected** | MCP SDK (full batch by script), MCP Inspector, Claude Code and Gemini CLI (connection only). No model has completed a task |
| **Not supported** | ChatGPT and other hosted apps. Any external request for a dependent. Automatic use of confirmation links |
| **Unproven with real services** | Every broker form and mailbox. Delivery, reply accuracy and removal rates. Whether sites accept a private browser at all. Whether a model matches fields reliably |

## Repetitive work an agent removes

One scripted run on a 390-pixel screen, six fictional sites. An action is a click, tick, choice or typed field. Reading time is not counted. Sign-in and authenticator setup took 7 more actions, once.

| Stage | Human actions | Per site |
| --- | ---: | ---: |
| Hand over the search | 9 | 1.5 |
| Confirm six listings | 36 | 6 |
| Two requests, each approved and confirmed as arrived | 17 | 8.5 |
| Four more requests as one approved list | 10 | 2.5 |

By hand, the same removal form takes at least 11 documented steps per site, before searching. That figure is counted from the instructions, not measured. The agent removes the searching, typing and record keeping. It does **not** remove listing confirmation, emailed links or CAPTCHAs. Many real people-search sites use a CAPTCHA, so expect a much larger share to come back to the adult than in this run. Six steps to confirm a listing is now the largest remaining cost. It stays because it is what stops a request about the wrong person.

## Defects found and corrected

| Severity | Defect | Correction |
| --- | --- | --- |
| High | Adult mail and browser requests could run on a profile whose birth details show a minor | Refused at approval and again before each release |
| High | A released value went to whichever program held the agent pipe, and could reach a hosted model | Values go only to a separate browser that keeps them from the agent |
| High | An old browser helper package could offer every saved detail on any page of a site | Format removed. One field, one exact address, three minutes |
| High | Agent form work existed only in the demo. Households could only read public instructions | Implemented, off by default |
| Medium | Ordinary MCP clients used up the pairing code before doing any work | The code is used by the first tool call. A rotating code resumes a restarted agent |
| Medium | Failed agent calls rolled back their own rate counter | Refusals are counted separately. 40 end the session |
| Medium | The adult could not see the exact values before approving | Shown on the review screen |
| Medium | Finishing a blocked task by hand left no submission record. An unanswered request could not be retried | Both added, with a recheck |
| Medium | No reminder for an emailed confirmation link | Task created |
| Medium | Changing a broker's email permission reset confirmed listings. That step was required for every site | The signed review now authorizes the exact detail |
| Medium | A second form step or a challenge after sending could be recorded as submitted | Recorded as uncertain. The adult checks |
| Low | Refusals looked like crashes and waiting looked like denial | Separate, plain statuses |
| Low | Confirming a listing meant retyping saved details | Tick what the page shows |

Each has a regression test, mostly in [`tests/test_agent_browser.py`](../tests/test_agent_browser.py). Areas reviewed without a significant finding: owner isolation, claim fencing, uncertain-delivery holds, evidence separation, local-only dependents, the read-only assistant and backup exclusions.

## Test results

Run on 2026-12-22 on the final code unless noted.

| Area | Result |
| --- | --- |
| Regression suite | 652 passed before the discovery revocation follow-up. See PR #5 CI for the final count |
| Hostile agents and pages | Included above. Other adults, tasks, fields and addresses. Replayed and stolen codes. Forged results, false removal, prompt injection, redirects, local network, extra and duplicate requests, revocation between typing and sending, crash at each stage |
| Agent journey on a phone screen | Passed in 127 seconds, with automated accessibility checks |
| Household in containers | Passed. Two adults over private HTTPS on PostgreSQL. Agent search, confirmation and one approved removal over the real Docker pipe, with the browser's own sandbox on, as a non-root user |
| Upgrade from 0.4.0 on PostgreSQL | Passed. 2 accounts, 32 cases and 2 tasks before and after. No schema drift. This qualification added no migration |
| Rollback and restore | The 0.4.0 archive restored into fresh projects with both versions |
| Recovery | Dead worker and PostgreSQL restart. Expired lease recovered, exactly one report |
| Browser suites on the upgraded installation | All seven passed: accessibility (24 views), removal, browser flows, privacy operations, listing import, browser tasks, agent over Docker |
| Other journeys | Enrollment, onboarding, digests and local TLS mail passed. The mail journey also passed on PostgreSQL |
| Static checks | Ruff, ShellCheck, TypeScript, Prettier, build, catalog check, Bandit (high severity) and `npm audit` clean |
| Dependency advisories | One, in Pillow 13.0.0 (CVE-2026-137940), with no fixed release. It needs `ImageMath` on a crafted TIFF. Pillow is not in the application, and the offline converter that uses it reads only PNG and never calls `ImageMath` |

**Not run here:** `setup.sh` on a clean machine and the courier's internet isolation check. Both run in CI. Real screen readers, phones, Firefox and macOS or Windows hosts. Long-term operation.

## Remaining concerns

1. **The review was not independent of the author of these corrections.** The new agent browser needs a second security reviewer before wider use.
2. A program running under the owner's account can read the installation's keys. The agent must have no shell or file tools. The app cannot enforce that.
3. The private browser is trusted software. The gateway cannot prove that it is the one connected.
4. Site terms may forbid automated visits. Form details come from archived pages and may be out of date.
5. A search sends the adult's name, city and state to sites that may not hold them.
6. The courier's destinations are limited in code, not by a network filter.
7. Cloud AI redaction for mail replies is best effort.
8. Legal references and guardian authority have had no legal review.

## Before merging and after

1. Review this change, starting with `tools/privacy_browser.py`, `app/browser_tasks.py` and `app/agent.py`. Check that CI passes.
2. Try the demo with your own agent client.
3. Back up, upgrade the household and confirm mail approvals. Leave agent forms off.
4. Follow the [owner trial](operations/browser-tasks.md#owner-trial) on one site, then a second.
5. Keep any paid removal service until you have compared results side by side. No comparison has been made.
