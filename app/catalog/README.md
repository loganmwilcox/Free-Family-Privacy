# Public broker data and terms

These files contain untrusted directory observations. No entry by itself authorizes a lookup, message, form submission, payment or disclosure. An adult's Autopilot approval does, for the groups they choose. No contacts were tested. Never place household evidence, case notes, identities or customer exports in this directory.

## Source boundaries

| Files | Origin and terms | Changes |
| --- | --- | --- |
| `optery.jsonl`, `optery-changes.jsonl`, `optery-reconciliation.jsonl` | Copyright © 2025 Optery, Inc. [Directory](https://github.com/optery/optery-data-brokers-directory) under [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/legalcode). [Source notice](OPTERY-LICENSE.md). Family Privacy's adaptations of these data carry the same license. | Retained public facts, normalized hosts, collapsed Expanded Reach into its own working tier, classified lead types, restricted contacts, compared historical snapshots. A small reconciliation file adds nine candidate brands and a tier discrepancy. |
| `delistd.jsonl` | [Delistd](https://github.com/drumandbytes/delistd), © 2026 digisamroc and Drumandbytes OÜ. [MIT license and notice](DELISTD-LICENSE.txt). | Selected public business facts and source labels. Dropped private notes, delivery history, free text, individual contacts and search templates. |
| `ca-registrations.jsonl` | [California Privacy Protection Agency public registry](https://cppa.ca.gov/data_broker_registry/), 2026 edition. [State use conditions](https://www.ca.gov/legal/conditions-of-use/). | Original comparison of already cataloged hostnames against public registration numbers. Only the factual overlap is included. No agency endorsement, verification of a controller relationship or permission to use a service is implied. |
| `ca-contacts.jsonl`, `ca-registrants.jsonl` | The same California registry. | Filing number, website host and privacy role mailbox. Named individuals' addresses are left out. Transcribed from the published file on 2026-12-21 and compared with `ca-registrations.jsonl`. `tools/registry_contacts.py` rebuilds the first file from the original CSV and may differ in which role names it keeps. |
| `guided.json` | Original ranking and hints. | Links come from the directories above, plus the PeopleConnect suppression page. Steps on those sites can change. |
| `pilots.json`, `reviews.json` | Original manual review guidance, written from the directories above and official registries. | Human decisions and possible evidence limits. No third-party code, selectors, form steps or message templates. |

For noncommercial redistribution of the Optery material, preserve credit, original source and license links, and an indication of changes. Redistribute adaptations under the same license without adding restrictions. Seek separate permission for commercial use. Keep the MIT notice with the Delistd material. Apply the relevant terms to any exported matrix or derived catalog. These terms concern the respective datasets. Consult the root [third-party notices](../../THIRD_PARTY_NOTICES.md) for other dependencies.

## Pinned sources and known discrepancies

| Source | Revision or date | SHA-256 of the input |
| --- | --- | --- |
| Optery directory, current | `34c52409dea9accbc9bbcc0d929c534101ce3ca9` | `bcfe0e463352bb3b51343ab393385574aba41f171a85f27b47f49dcfc4d3a0f1` |
| Optery directory, April comparison | `bc8c0e49e53af4555d07cb345f65515e63dcb9d3` | `06da91cca1e3d814455af531a1e45681eeea3d4090cac6d05d2aa0e8b0f221a6` |
| Delistd | `18f936031c0c7d7feab9c65a9603d9efac87250a` | `a8843095cd277f666d35af02c7d3d3c82a5386bce9c3153ed506491d9d913fd0` |
| California registry CSV | Updated 2026-10-30 | `9a465f1104a55eec20fd733d7f7fa395b10f87d8c974ef7f291e553a567b870d` |

- 266 entries appear in both directories and are merged. A merge needs the same domain and a matching name, or a reviewed alias. ZoomInfo Technologies, MobileMonkey and Lightcast are aliases supported by California filings 1137, 1861 and 1259.
- 374 entries share a domain with another entry. A shared domain, mailbox or form does not show common control, and they stay separate.
- InMobi, LiveIntent, Search Quarry, Spectrum Mailing Lists, Sterling and eLocal USA each name two different records. They resolve only with a domain.
- The sources disagree on 63 links, 24 role mailboxes and three tiers. A conflicting link is withheld.
- Oregon, Texas and Vermont also require broker registration. No list from those states is included.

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

## Weekly evidence review

The scheduled catalog job checks the bundled backlog offline. A separate
job downloads the official CSV above over HTTPS without redirects. Use
`python -m tools.directory_review /sources/registry.csv` to compare locally.
A different source digest fails the check and requires human review. The
report contains only filing numbers, change codes, counts and the digest.
Never attach the CSV. Five filings had no mapping on 2026-12-25. Filing
1499 has a website mismatch even in the pinned export. Its filed role address
is on the catalog domain and independently identical in both bundled
directories. Retain that existing address only. Do not import or visit the
misspelled host. An unmapped filing can be out of scope.

Review the source, controller, terms and recipient before changing a pin.
Use the existing offline comparison and route audit to check for losses.
A change proposal never edits a recipient, increments an approved workflow
or gives a household permission to send.
