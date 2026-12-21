# Capability comparison

All comparisons refer to the [inspected revisions and review limits](upstream-project-assessment.md) on 2026-12-21. A row describes code or data found in that repository. None of these upstream implementations was run against a live provider. The [selection rationale](reuse-decisions.md) requires a stricter household boundary than most tools target.

| Candidate | State and identity | Discovery and action | Evidence and recovery | Disposition |
|---|---|---|---|---|
| A · OpenOptOut | SQLAlchemy vault, sessions, MFA, teams, administrator access | Interpreter, SMTP, browser, domain search, parent requests | Scheduled checks, distributed worker, single gone result can confirm | Study extensively, replace authority and evidence semantics |
| B · Broker specs | Versioned manifests, no application store | Manual, email and form descriptions, parent app required | Dry-run validator depends on A, no site fixture proof | Historical research only |
| C · Marketplace | Static registry | Builds plugin metadata, no standalone request handler | Checks submission fields, checksum fallback and demo entry | Reject updates as an execution source |
| D · Delistd | Local profiles, SQLite history, credential encryption | Mail, reply analysis, web prompts, browser assistance | Pending tasks, digest approvals, journal, scheduled cycles | Import filtered catalog separately, study recovery and sender checks |
| E · OptOut | Single local profile, SQLModel submissions and events | Five web workflows, email engine, user checkpoints | Four scan definitions, mock browser tests, due scans | Study handoffs, no definition imports |
| F · RightOut | OpenClaw sessions, scoped teams, protected file store | Provider gates, search-index signals, browser, email | Direct rescans, delayed second absence, durable leases, redacted reports | Study safety and reporting rules |
| G · Optery directory | Public CSV, Markdown, JSON | References and contact fields | Directory revisions only | Import selected fields in separately licensed snapshot |
| H · Data Takedown | Local selectable profiles, SQLite | Batch email, IMAP, commercial model browser | Single browser result can verify, no test suite located | Exclude |
| Eraser | Local database and config | Bulk mail, IMAP, browser tasks | History and classifier tests | Prefer maintained descendant D |
| Gary23w | Local JSON, optional password manager | Location-aware letters, form assistance, mailbox | Follow-ups, grouping, local test suite | Study company and disclosure distinctions |
| Scrubbr | Local SQLite, multiple profile records | Deterministic signal scoring and assisted review | Request history, cooldowns, injected transports | Study matcher test design |
| PrivacyBot | Gmail-backed operator, CSV | Google API batch requests | No independent absence workflow identified | Exclude |
| DSRHub | uTask, PostgreSQL | Contracted controller HTTP/gRPC calls | Resolution callbacks | Study separation of acknowledgement and outcome |
| Unbroker | Agent, local ledger, optional encryption | Tiered workflows, grouped brands | Explicit transitions, follow-up fields | Historical behavior comparison only |

## Duplicate definitions and conflicting facts

Counts use the complete source snapshots before Family Privacy's filters. They describe string matches. They do **not** imply shared control, unique brokers, permission to contact, current channels or effective integrations.

- A and B have byte-identical `spec.json` files for every one of their 80 IDs. C indexes those same 80 IDs plus a mock. All five E names appear in A and B, and five A/B specs mention Blake104 as a source. Counting A, B, C and E as separate corroboration inflates confidence.
- D and H share 674 exact source IDs. All 764 H records match Eraser's parsed YAML. Of the 674 shared IDs in D and H, 267 have differing email strings (100 populated on both sides), 247 have differing opt-out URLs (176 populated on both sides), 13 have differing websites and seven have differing names. Missing fields were represented as empty strings. A historical contact that disappears must stay quarantined.
- G has 942 distinct normalized website hosts and D has 1,414. **420** hosts intersect. Matching by normalized name alone yields only 135 intersections. The difference explains why a name-only merge loses substantial overlap. Shared service hosts and multiple brands on one domain make a host-only merge unsafe too.
- The 57 F core records and 22 F parity records share 13 IDs. Combining both sets produces 67 normalized names and 64 primary domains because labels and jurisdiction variants can differ. Neither count should be presented as real integrations.
- Scrubbr's seed shares 69 normalized names with G and 43 with D. Gary23w's main file shares 57 with G and 723 with D. Its participants include platforms and registered corporate entities. These were excluded from the initial distribution pending additional source review.

### Pairwise distinct normalized names

For each source take the name (G uses title), lowercase and delete characters outside ASCII `a-z0-9`. Compare sets of nonempty keys. This deliberately lossy screen is useful for review leads only. B is identical to A and C adds one extra broker name to A. F below combines its two catalogs.

| Name intersections | A | D | E | F | G | H |
|---|---:|---:|---:|---:|---:|---:|
| A · OpenOptOut | 80 | 35 | 5 | 25 | 42 | 17 |
| D · Delistd | 35 | 1,455 | 5 | 26 | 135 | 675 |
| E · OptOut | 5 | 5 | 5 | 5 | 4 | 4 |
| F · RightOut | 25 | 26 | 5 | 67 | 38 | 18 |
| G · Optery | 42 | 135 | 4 | 38 | 942 | 65 |
| H · Data Takedown | 17 | 675 | 4 | 18 | 65 | 763 |

### Pairwise distinct reference hosts

Extract URL hostnames, lowercase, strip one leading `www.`, discard empty values and compare sets. Use the website for D/G/H, the domain for E, the first listed official domain for F and the **opt-out URL host** for A where available. The last two choices in particular can identify a shared processor or service rather than a brand. B repeats A and the market itself has no independent operator website inventory.

| Host intersections | A | D | E | F | G | H |
|---|---:|---:|---:|---:|---:|---:|
| A · OpenOptOut | 72 | 47 | 5 | 24 | 47 | 28 |
| D · Delistd | 47 | 1,414 | 5 | 50 | 420 | 675 |
| E · OptOut | 5 | 5 | 5 | 5 | 4 | 4 |
| F · RightOut | 24 | 50 | 5 | 64 | 41 | 39 |
| G · Optery | 47 | 420 | 4 | 41 | 942 | 316 |
| H · Data Takedown | 28 | 675 | 4 | 39 | 316 | 746 |

### Examples for human reconciliation

- Whitepages references differ in path spelling between A/B and E, and upstream notes identify phone verification. Preserve the disagreement and keep a human checkpoint.
- BeenVerified has differing search paths in B and D. A search route cannot establish authority to suppress affiliated brands.
- The historical H list provides a Whitepages role contact while D's Whitepages record reports an earlier bounce. Treat the address as unconfirmed. Do not test by emailing it.
- A PeopleConnect portal reference can span multiple brands. D's Intelius record differentiates deletion of account information from suppression of public data. A common portal and a common owner are separate facts. Confirm current scope before deduplicating submissions and collect observations per brand afterward.

## Evidence thresholds

| Evidence available | Maximum claim supported by that evidence alone |
|---|---|
| Directory row or website host | Cataloged candidate |
| Authored spec, manual notes or role address | Research lead, possible assisted path |
| Public source and dated route review | Documented route for that date |
| Dry-run compilation | Definition accepted by one runtime |
| Fixture browser and mail tests | Controlled workflow behavior |
| Request transport success | Submitted if the intended transaction is positively identified |
| Authenticated, correlated broker decision | Broker-reported outcome within its explicit scope |
| Valid independent original-URL and fresh search checks on separate occasions | Evidence of public absence at the observed times |
| Block, ambiguous result, inaccessible account or changed form | Limited or unknown, preserve the last valid observation |

No row establishes removal from paid reports, internal databases or all related brands. Side-by-side household comparison requires an actual export and separately authorized evidence.
