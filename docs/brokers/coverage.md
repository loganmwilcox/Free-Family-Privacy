# Coverage and evidence

## Routes that receive requests

[`app/routes.py`](../../app/routes.py) builds the list from checksummed files in the release. Run `python -m app.routes` for current counts.

| Group | Requirement | Contacts |
| --- | --- | ---: |
| Registered | The broker filed this mailbox with the California regulator | 493 |
| Corroborated | On the broker's own domain and in both directories | 47 |
| Extended | On the broker's own domain and in one directory | 356 |
| European | As above, for brokers mainly active in Europe | 81 |

Personal mailboxes of named employees are left out, even when filed. A filed contact always wins over a directory. Brokers that share a mailbox get one request. Local overlays cannot add a recipient. Every group except European is selected by default, and an adult can untick any of them.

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

## Capability matrix

The offline command below reads local files, performs no network I/O and includes one row per candidate. Omit `--matrix` for aggregate counts. Observe [data licenses](../../app/catalog/README.md) before sharing derivatives.

```sh
python -m app.registry --matrix
```

| Capability | Bundled real candidates | Evidence needed |
| --- | ---: | --- |
| Cataloged | 2,161 | Traceable candidate identity |
| Researched | 40 | Dated secondary review and individual human guidance, including 34 standard targets |
| Contact validated | 0 | Current authoritative destination, ownership and product scope checked |
| Discoverable | 0 | Permitted, repeatable discovery with recognized error states |
| Removal supported | 0 | A reviewed, authorized route that reaches a defined outcome |
| Automated removal | 0 | Tested dispatch within an explicit field and destination grant |
| Assisted removal | 0 | Tested broker-specific handoff and return path |
| Independently verifiable | 0 | Repeatable checks with completeness and freshness evidence |
| Broker confirmation only | 0 | Tested authenticated, correlated response and scope handling |
| Operationally tested | 0 | Labeled evidence for an authorized live run on the current version |
| Unsupported | 2,161 | No commissioned integration. Manual tasks and research remain available |
| Retired | 0 | Authoritative evidence of retirement |

The categories overlap. Human research notes and local checklists do not qualify as assisted removal. A domain matching a California registration adds a clue, without changing these flags. The UI uses `health` to show whether a domain is known and whether an adapter is healthy. The matrix's `unsupported` includes every real candidate without a commissioned integration, including rows labeled `unverified`. Synthetic fixtures and household custom targets stay outside these published counts.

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
