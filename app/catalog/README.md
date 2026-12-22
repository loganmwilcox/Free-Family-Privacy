# Public broker data and terms

These files contain untrusted directory observations. No entry by itself authorizes a lookup, message, form submission, payment or disclosure. An adult's Autopilot approval does, for the groups they choose. No contacts were tested. Never place household evidence, case notes, identities or customer exports in this directory.

## Source boundaries

| Files | Origin and terms | Changes |
| --- | --- | --- |
| `optery.jsonl`, `optery-changes.jsonl`, `optery-reconciliation.jsonl` | Copyright © 2025 Optery, Inc. [Directory](https://github.com/optery/optery-data-brokers-directory) under [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/legalcode). [Source notice](OPTERY-LICENSE.md). Family Privacy's adaptations of these data carry the same license. | Retained public facts, normalized hosts, collapsed Expanded Reach into its own working tier, classified lead types, restricted contacts, compared historical snapshots. A small reconciliation file adds nine candidate brands and a tier discrepancy from the supplied reconstruction. |
| `delistd.jsonl` | [Delistd](https://github.com/drumandbytes/delistd), © 2026 digisamroc and Drumandbytes OÜ. [MIT license and notice](DELISTD-LICENSE.txt). | Selected public business facts and source labels. Dropped private notes, delivery history, free text, individual contacts and search templates. |
| `ca-registrations.jsonl` | [California Privacy Protection Agency public registry](https://cppa.ca.gov/data_broker_registry/), 2026 edition. [State use conditions](https://www.ca.gov/legal/conditions-of-use/). | Original comparison of already cataloged hostnames against public registration numbers. Only the factual overlap is included. No agency endorsement, verification of a controller relationship or permission to use a service is implied. |
| `ca-contacts.jsonl`, `ca-registrants.jsonl` | The same California registry. | Filing number, website host and privacy role mailbox. Named individuals' addresses are left out. Transcribed from the published file on 2026-12-21 and compared with `ca-registrations.jsonl`. `tools/registry_contacts.py` rebuilds the first file from the original CSV and may differ in which role names it keeps. |
| `guided.json` | Original ranking and hints. | Links come from the directories above, plus the PeopleConnect suppression page. Steps on those sites can change. |
| `pilots.json`, `reviews.json` | Original manual review guidance. See [sources and qualifications](../../docs/research/broker-source-assessment.md). | Human decisions and possible evidence limits. No third-party code, selectors, form steps or message templates. |

For noncommercial redistribution of the Optery material, preserve credit, original source and license links, and an indication of changes. Redistribute adaptations under the same license without adding restrictions. Seek separate permission for commercial use. Keep the MIT notice with the Delistd material. Apply the relevant terms to any exported matrix or derived catalog. These terms concern the respective datasets. Consult the root [third-party notices](../../THIRD_PARTY_NOTICES.md) for other dependencies.

## Rebuild the generated portions offline

The app needs only the checked-in files. For maintenance, first obtain trusted local checkouts containing the relevant Git objects and the public registration CSV. Keep raw source files outside the repository. Use an isolated Python 3.12 environment with PyYAML 6.0.3 for the snapshot tool. The filing tool uses the standard library. Run these commands from the repository root, substituting your local paths.

```sh
python tools/registry_snapshot.py /sources/optery-data-brokers-directory /sources/delistd
python tools/registry_filings.py /sources/registry.csv
python -m app.registry
python -m pytest tests/test_registry.py
```

The first command checks SHA-256 before parsing Git blobs. It regenerates the two Optery directory files and the Delistd file. The second checks the pinned public CSV digest and regenerates the California overlap file. The remaining files are hand-reviewed. Neither command contacts the network. Review and preserve raw dataset terms separately when updating versions.

| Input | Exact version |
| --- | --- |
| Optery `data/data-brokers.json` | [34c52409dea9accbc9bbcc0d929c534101ce3ca9](https://github.com/optery/optery-data-brokers-directory/tree/34c52409dea9accbc9bbcc0d929c534101ce3ca9) |
| Historical Optery file | [bc8c0e49e53af4555d07cb345f65515e63dcb9d3](https://github.com/optery/optery-data-brokers-directory/tree/bc8c0e49e53af4555d07cb345f65515e63dcb9d3) |
| Delistd `data/brokers.yaml` | [18f936031c0c7d7feab9c65a9603d9efac87250a](https://github.com/drumandbytes/delistd/tree/18f936031c0c7d7feab9c65a9603d9efac87250a) |
| CA [registry.csv](https://cppa.ca.gov/data_broker_registry/registry.csv) | SHA-256 `9a465f1104a55eec20fd733d7f7fa395b10f87d8c974ef7f291e553a567b870d`, fetched 2026-12-21. Live file may change. |

Check the diff and affected broker IDs before changing `PINS` in [registry.py](../registry.py). An unreviewed change fails the integrity check. These pins detect drift against the installed code. They cannot protect a compromised host or establish accuracy. Historical disappearance does not mean closure. Preserve old IDs where the same entity remains, investigate name or domain changes and never reassign a past ID to a new controller.

## Public company information

`company.jsonl` contains independently summarized public facts, separate from both directory datasets. Reviewed 2026-12-22 using the archived [Happierleads privacy choices](https://web.archive.org/web/20261208221433/https://happierleads.com/opt-out) and [privacy policy](https://web.archive.org/web/20261205191926/https://happierleads.com/privacy-policy). The B2B visitor identification product also appears in the [Zapier directory](https://zapier.com/apps/happierleads/integrations). The brand and website identify the entry. Legal entity and mailbox ownership remain unverified.

The opt-out page describes a form requiring email, immediate first-party email suppression and review within 45 days. It separately describes a privacy inbox for access, correction and deletion. The policy also discusses a browser cookie preference for personalized advertising. These have distinct scopes. Verify the current entity, jurisdiction, contact and requirements before sharing anything. No live qualification, routing permission, subscription tier or deletion is implied.
