# Coverage and evidence

For current web and mail denominators, see the [Wave 3 results](../wave-3-results.md)
and [broker matrix](wave-3.md). Catalog presence, reviewed contacts,
executable first requests and independently observed removals are separate.

## Wave 2 · 23 December 2026

| Measure | Count and boundary |
| --- | --- |
| Catalog identities | 2,161 product IDs across 1,961 domains. Distinct controllers unknown. |
| Guided coverage | 246 rows, 257 distinct product IDs and 179 distinct URLs |
| Correspondence | 977 distinct role inboxes for 1,110 product IDs. No validated listing-equivalent fallback. |
| Anonymous inspections | Six public entry forms, including two request candidates |
| Executable product-specific v2 actions | Three. PeopleConnect sign-in through Intelius, plus PeopleFinders and Spokeo request pilots |
| Controlled-test-qualified first writes | Two listing pilots. No complete real-product removal contract qualified in fixtures. |
| Complete live-qualified removal integrations | Zero. No live autonomous completions or independently verified live removals. |

The [product matrix and remaining evidence](wave-2.md) cover each priority
broker. URLs and mailboxes can overlap in product scope. The registry keeps
all 2,161 unsupported for complete live removal. Historical capability flags
and partial operations use different definitions. See the
[measured results](../wave-2-results.md) for denominators.

## Routes that receive requests

[`app/routes.py`](../../app/routes.py) builds the list from checksummed files in the release. Run `python -m app.routes` for current counts.

| Group | Requirement | Contacts |
| --- | --- | ---: |
| Registered | The broker filed this mailbox with the California regulator | 493 |
| Corroborated | On the broker's own domain and in both directories | 47 |
| Extended | On the broker's own domain and in one directory | 356 |
| European | As above, for brokers mainly active in Europe | 81 |

Personal mailboxes of named employees are left out, even when filed. A filed contact always wins over a directory. Brokers that share a mailbox get one request. Local overlays cannot add a recipient. The default recurring groups are registered, corroborated and extended. Europe is optional. A pilot uses selected filed contacts only.

Filing shows who published the contact. It does not show that the mailbox works or that the broker complies. No route has been tested live, so every `contact_validated` flag below remains zero.

## Catalog

The catalog has **2,161 entries**: 951 from the Optery directory and its reconciliation, 1,190 found only through Delistd or an older directory snapshot, 19 registered brokers that neither directory lists, and Happierleads from its own public policy. They use 1,961 distinct domains. An entry is a lead. It is not a separate company and says nothing about removal success.

Each mail contact gets one letter. A few company groups, such as Experian and TransUnion, filed several registrations with different mailboxes. They can receive more than one.

## Use the registry

1. Open **Brokers**. Search by name, domain, category or parent and filter by tier and capability. Demo integrations are explicitly marked Synthetic.
2. Open a broker. Read the possible no-cost route, human checkpoints, verification limits, related brands, source IDs and any conflicts. An unverified URL is inert text. No click, email or browser operation is triggered.
3. Use **Create task** to schedule research, a manual check or a rights review. Use **Record finding** for a corroborated listing belonging to the authorized profile. Do not upload other people's information. User reports stay distinct from independent evidence.
4. Keep case progress, observed exposure, a broker's statement, verification evidence and integration health separate. Drafting a request, checking off a task and receiving an acknowledgement cannot prove disappearance or deletion.
5. Confirm the precise destination, current policy and identity requirements before deciding whether to act independently. Refuse paid trials. Keep sensitive verification outside this application. Review existing requests and their product scope before any repeat request.

The [provider maturity matrix](assisted-coverage.md) covers 20 local handoffs. Nine have archived forms, eight still require policy or control checks, two are restricted and one is held. The 977 distinct mail destinations cover 1,110 entries. The 246 guided sites cover 257 entries with 19 priority sites. The union is 1,345 entries. These counts overlap and say nothing about outcomes.

Happierleads is a separate, checksummed company entry with no contact route. MaxPreps retains its prior ID. Reconciliation checks stable IDs and normalized brand and domain pairs. Repeated names on distinct sites require a qualifying domain. Ambiguous names alone never resolve. Preserve the [source projections and notices](../../app/catalog/README.md) when updating coverage.

## Guided destination audit

Run `python -m app.registry --backlog` to group all 246 guided rows by their
179 exact URL strings. The 257 product rows include 15 awaiting shared-scope
evidence, 233 missing adapters, seven missing end-to-end receipt workflows and two
missing record selection. A URL shared by
multiple products does not establish common authority. Candidate mail route
IDs confer no fallback approval. Unknown evidence dates stay null. Happierleads
and the Radaris ownership hold remain visible outside the guided list.

Compared with 0.5.0, historical challenges at TruePeopleSearch and FamilyTreeNow
now allow research and a separately authorized search. A current challenge stops
the task. The seven helper routes include seven agent form candidates. None has
a qualified built-in workflow. The weekly read-only workflow checks pinned
data and coverage offline. It neither probes sites nor writes updates.

The [December route review](route-evidence.md) records 11 scope-compatible
mail leads among 17 inaccessible destinations. None establishes the exact
listing action. The backlog separates candidate class and conflicts from any
approved fallback. A URL rank estimates one owner visit per affected product
plus one additional action for a known historical challenge, login or observed
listing and email step. Count that increment at most once per product.
Use the rank for planning only. Controller count and unobserved dates stay
unknown. A directory mailbox or fixture adds no executable removal.

## Capability matrix · post-0.5 working tree

The offline command below reads local files, performs no network I/O and includes one row per candidate. Omit `--matrix` for aggregate counts. Observe [data licenses](../../app/catalog/README.md) before sharing derivatives. The counts below reflect the bundled household configuration on 2026-12-22. Browser handoffs are omitted from real entries in demo mode and expire when their site notes go stale.

```sh
python -m app.registry --matrix
```

| Capability | Entries | Scope and evidence |
| --- | ---: | --- |
| Cataloged · `cataloged` | 2,161 | Traceable candidate identity |
| Route researched · `researched` | 40 | Dated secondary review and human guidance, including 34 standard targets |
| Contact validated · `contact_validated` | 0 | Requires current destination, ownership and product confirmation |
| Email request route · `mail_route` | 1,110 | 977 distinct mailboxes. Dispatch needs independent approval |
| Guided web route · `guided_route` | 257 | 246 sites. Includes associated brands, without asserting shared suppression |
| Browser research · `browser_research` | 14 | Explicit priority destinations eligible for review without identity disclosure. An agent can also search all 14 for the adult when the operator enables form work. Synthetic tests only |
| Assisted form handoff · `manual_helper` | 7 | Eligible after corroboration and consent. The owner submits, or a [confined agent](../operations/browser-tasks.md) when the operator enables form work. Synthetic tests only |
| Local discovery · `local_discovery` | 16 | Owner-authorized CSV or JSON-LD analysis of public listing evidence |
| Synthetic tests · `synthetic_tested` | 16 | Each supported product domain exercised offline with invented data. No real format or website tested |
| Live discovery · `discoverable` | 0 | Requires permitted, repeatable discovery with recognized error states |
| Qualified removal · `removal_supported` | 0 | Requires an authorized route reaching a defined outcome |
| Qualified assisted removal · `assisted` | 0 | Requires live broker-specific handoff and return evidence |
| Agent-assisted removal · `agent_assisted` | 0 | Requires a permitted, observed live run. None has happened. The seven form destinations above stay unqualified |
| Qualified automatic removal · `automated` | 0 | Requires tested dispatch and observed results for a live product |
| Independent verification · `verifiable` | 0 | Requires repeatable checks with completeness and freshness evidence |
| Broker confirmation only · `broker_confirmation_only` | 0 | Requires authenticated, correlated response and scope handling |
| Operationally qualified · `tested` | 0 | Requires labeled evidence for an authorized live run on the current version |
| Restricted · `restricted` | 2 | Archived access challenges at TruePeopleSearch and FamilyTreeNow |
| Unavailable · `unavailable` | 1 | Radaris is held pending renewed controller review |
| Unsupported · `unsupported` | 2,161 | No commissioned integration. Local workflows and research may still be available |
| Retired · `retired` | 0 | Requires authoritative evidence of retirement |

The categories overlap. The `route_channels` totals describe available workflows. The `capabilities` totals separate local analysis and tests from live qualification. No field grants authority. Each matrix row includes product domains, aliases, the recorded parent, shared-filing leads and possible shared routes. An absent relationship means unknown. A common portal or filing never enrolls another brand or transfers a finding. For example, Intelius can have a research handoff while a related TruthFinder record lacks its own browser handoff. Synthetic fixtures and private custom targets stay outside these counts.

### Web forms an agent can attempt

Field names come from archived copies of each form, read in 2026. A live page can differ, and then the task returns to the owner. A CAPTCHA always returns to the owner. Check current terms before a trial.

| Site | Search | Removal form asks for | Expected handover to the owner |
| --- | --- | --- | --- |
| FastPeopleSearch | Yes | Name, email | Challenge, emailed link within 24 hours |
| USPhoneBook | Yes | Name, email | Challenge, emailed link within 24 hours |
| CyberBackgroundChecks | Yes | Name, email | Challenge, emailed link within 24 hours |
| PeopleFinders | Yes | Listing address, email | Emailed link |
| SmartBackgroundChecks | Yes | Email | Record selection on a later page |
| ClustrMaps | Yes | Email | Later steps |
| ThatsThem | Yes | Street address and phone as well | Check required fields. The seven-site synthetic journey exercised the additional fields under explicit approval |
| Whitepages, Intelius, BeenVerified, MyLife | Yes | No reviewed form | Removal by the owner |
| Spokeo | Yes | Shared route excluded from submission | Check each listing and its confirmation separately |
| TruePeopleSearch and FamilyTreeNow | Yes | No reviewed form | Verify selection and current challenge |
| Other products | No | None for an agent | Check any applicable mail route separately |

See [comparing a saved file](adapter-development.md#compare-a-saved-file) for supported structures, identity requirements and the limits of a positive or empty result.

## Optional inventory overlay

The complete reconciled baseline ships with the application. Use an overlay only for a **public catalog**. Every authenticated adult can read its metadata. Use the owner-scoped migration workflow for supported personal report formats. Keep other private material outside the shared catalog. Never commit an overlay.

Preview an operator-supplied catalog offline before installation.

```sh
python -m app.registry /private/inventory.csv
python -m app.registry /private/inventory.csv --matrix
```

The preview reports row count, matched and new candidates, repeated IDs, tier disagreements, omitted URLs and any research-wave counts. Local inventory cells are excluded from the aggregate report. The parser accepts a comma-separated UTF-8 file with an optional BOM, up to 4 MiB, 5,000 data rows and 96 columns. Include a unique header for each column. Examples include `Broker`, `Website`, `Working group`, `Category hint` and `Listed URL`. Raw Optery directory columns are recognized. The program compares labels and hosts, ignores imported permissions and contact fields and preserves only selected research metadata. Unsafe labels, malformed rows, suspicious personal-data headers, unsupported domains and excessive duplicates reject the entire candidate file. A questionable URL may be omitted while preserving the row. Never rely on the parser to detect all personal data.

```csv
Broker,Website,Working group,Category hint
Example Directory,https://www.directory.test,Custom Removals,People Search Site
```

Exact names are compared after case folding and removal of punctuation and spaces. If a domain is supplied it must agree with the name. No domain-only merge or fuzzy match occurs during inventory import. New IDs are deterministic over the normalized name and host, so repeated rows contribute separate observations to one candidate. Ambiguous entries are flagged for manual review. A local claim never changes a bundled ID, parent, tier, human instructions or permissions. It can flag a conflict and hide a formerly unambiguous candidate URL.

To install the reviewed file, set `FP_CATALOG_FILE` to its path **inside each runtime** and mount the same read-only file for the API and worker. The default path for a local checkout is `.private/catalog.csv`. A missing optional path uses the bundled data. Restart all processes and verify the counts after an update. The program deliberately does not hot-reload changes. To roll back, restore the prior file and restart. Preserve referenced local IDs for historical cases. This operator-managed file is separate from database backups.

## Verification boundaries

| Surface | Strongest reasonable statement after sufficient evidence |
| --- | --- |
| Public listing | Absent from the particular original URLs and the fresh permitted searches performed on recorded dates |
| Free account | Absent from that account's observed view |
| Privacy center | Portal reported a specific suppression or preference |
| Paid subscriber data | Unknown unless an authorized existing account or disclosure independently establishes that view |
| Internal processing | Broker claims a particular outcome for named data and products, subject to stated exceptions |
| Sale, sharing or advertising restriction | Broker reports the particular restriction, which may require retaining suppression data |

Check every brand independently. Use two separate occasions for strong absence, covering both known listings and a fresh permitted search. Keep the last valid sighting when permissions, session, form, pagination, parsing or connectivity fail. A CAPTCHA, paywall, access denial or 200 response containing an error is inconclusive. Reappearance at a new address requires renewed identity and authorization checks. Only the controlled demonstration exercises automatic paired verification in this version. The phase-one UI does not independently validate any of these real surfaces.

See the [catalog notes](../../app/catalog/README.md) for sources, official registries and known discrepancies.

## Controlled batch coverage

The 20-site regression supplies test rules to the production resolver. It uses
four of the existing form routes plus 16 additional guided products, confirmed
listings and isolated TLS pages. Each additional product needs an exact
checksummed entry URL, one unambiguous bundled domain, a current single-product
rule and its own listing origin. An endpoint shared with a second guided row
fails this check. Moving the URL or widening the scope invalidates the route.
The same rules apply to later checks and confirmation. No new destination
becomes available to a helper or agent through this mechanism. The production
index contains zero built-in rules. Local CSV data is excluded from the
planner, mail route book and guided destination list.
