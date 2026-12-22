# Optery live coverage and product benchmark — 2026-12-21

## Scope and method

Read the visible website-name column only in the authenticated broker directory (nine pages; 421 distinct names), the five groups in [Optery's public pricing directory](https://www.optery.com/pricing/#data-brokers-we-cover/), and general help documentation. No household profile, exposure record, profile link, personal export, request, or scan was accessed or performed. The separate general [broker directory](https://www.optery.com/data-brokers/) returned HTTP 503; the pricing directory was available. No automation permissions, live provider results, or subscription parity are inferred.

Normalized names to lowercase ASCII letters/digits, after NFKD decomposition, then compared distinct-name counts and sorted per-initial FNV-1a checksums against the pinned Optery projection plus reconciliation; compared the two differing initial buckets directly. Matched the public tier fingerprints exactly after excluding MaxPreps and applying the existing Weekday tier correction.

| Public category | Observed | Existing baseline |
| --- | ---: | ---: |
| Core excluding Expanded Reach | 162 | 162 |
| Extended | 179 | 179 |
| Ultimate | 79 | 80 |
| Expanded Reach | 227 | 227 |
| Custom removals | 303 | 303 |
| Total | 950 | 951 |

Combined live union: 951 names. The public list contained 950, and the authenticated list added Happierleads. Existing baseline matched 950 of 951. MaxPreps remains a pinned historical discrepancy, not evidence of closure, retirement, or loss of eligibility. Keep its ID.

Add Happierleads (happierleads.com) to the reconciliation data as an Additional, non-dispatchable B2B candidate. Its public Optery tier is unknown. The brand's [privacy choices](https://happierleads.com/opt-out) describe a form and privacy mailbox, distinct from the visited site's own controller and upstream data providers; an opt-out cannot recall already exported data. This is a first-party research reference, not a commissioned route. Do not add an automated mailbox or active form based on the observation. Verify scope/eligibility separately before acting. Preserve the source license and attribution for the existing Optery-derived data.

After the candidate addition: 2,161 catalog records; 1,346 with existing mail or guided routes; no newly authorized routes. Catalog inclusion is not operational coverage. No household validation or real submission was attempted.

## Feature opportunities (original implementation)

Public [plan features](https://www.optery.com/pricing/), [Expanded Reach](https://help.optery.com/en/article/how-does-expanded-reach-work-1gptduf/), and [custom scans](https://help.optery.com/en/article/how-do-custom-scans-work-1ja6p2w/) show a clear separation between public presence, private-database opt-outs, and manual exceptions. Build the following as original workflows, not copies of proprietary implementation or interface:

1. **P0: independently verified discovery and removal evidence.** Commission a small allowlisted set of high-impact public broker workflows only after reviewing terms, eligibility, exact fields, throttling and human checkpoints. Recognize blocked and failed scans as unknown, not absent. Collect two successful checks across distinct dates, original URL and fresh discovery; support locally encrypted, minimized before/after evidence. Display independently observed absence separately from broker-reported deletion. Existing synthetic verification isn't live parity.
2. **P0: monthly monitoring and a re-exposure queue.** Add authorized periodic public checks, immediate review when a listing reappears and consent-scoped remediation; keep six-month outreach cadence separate. New broker candidates must enter quarantine instead of silently joining dispatch. Include date/source/capability drift and explicit age of evidence.
3. **P1: scoped on-demand discovery.** Each adult may initiate a scan using approved name variants, historical city/state pairs, and optional separately approved phone/email. Include an identity-confidence challenge and manual match/reject decision. Do not assume a blocked site has no record. Prefer local-first, no remote search disclosure without consent.
4. **P1: search-engine residual results.** Track stale indexed URLs separately from live broker records; guide authorized requests to official removal tools and independently recheck. Preserve distinction between delisting and deletion. Include Google/Bing, DuckDuckGo/Yahoo when authorized and supported.
5. **P1: custom removal intake and evidence reports.** Owner-scoped intake for an uncovered domain or known listing; establish ownership and policy, quarantine, prepare a minimal scoped request, manual approval, and separately verify outcome. Export quarterly and on-demand locally generated reports with coverage, risk, last observation, request status, evidence and re-exposure; redact third parties. Avoid raw screenshots and exposure report storage in the repository.
6. **P2: other privacy tools.** Guided household-owned map imagery blurring, privacy preference controls and reputable non-invasive breach-monitoring integration with explicit opt-in. Do not collect or store leaked credentials, buy illicit data, or send household identifiers to unapproved providers. Keep these separate from broker coverage.
7. **P2: read-only local agent integration.** Optional authenticated, per-adult, narrowly scoped MCP interface for aggregate status, due tasks and draft preparation. No raw sensitive profile by default, no autonomous transmission, no new authority; keep existing courier separation and audit trail.

Expanded Reach's own documentation acknowledges that private-broker coverage can lack independent verification and proactive requests can disclose information to organizations that did not already have it. Family Privacy must consciously distinguish verified public removal, broker statement, unknown private visibility, and contact attempts. Maintain existing consent, stop, encrypted evidence, quarantine, deduplication, and side-by-side acceptance requirements. Implement only after threat model review and tests; the above is a roadmap, not implemented functionality.
