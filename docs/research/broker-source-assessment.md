# Broker sources and reconciliation

Reviewed 2026-12-21 UTC. The household application has **2,141 catalog candidates**. We mapped all **951** supplied rows, including **648** reconstructed standard and **303** custom targets. The remaining 1,190 are research leads. Forty candidates have individual review guidance. No real broker was accessed, no proprietary customer export was available, and zero real broker integrations were demonstrated.

## Supplied research and discrepancies

The plan and the entire 951-row, 22-column inventory were read locally. The input stays outside the application distribution. We compared the inventory to the public [December Optery files](https://github.com/optery/optery-data-brokers-directory/tree/34c52409dea9accbc9bbcc0d929c534101ce3ca9/data). All 942 source IDs matched, including the website, opt-out URL, listed email, guide and original tier and Expanded Reach fields. One title used a different apostrophe and three empty categories were marked for review. The remaining nine names lacked directory IDs. None of these comparisons required fetching the listed websites.

| Working group | Public directory | Reconciled candidates | Adjustment |
| --- | ---: | ---: | --- |
| Core excluding Expanded Reach | 159 | 162 | Four additions and Weekday moved to Expanded Reach |
| Extended | 178 | 179 | One addition |
| Ultimate | 77 | 80 | Three additions |
| Expanded Reach | 225 | 227 | One addition and Weekday |
| Standard including Expanded Reach | 639 | 648 | Nine additions overall |
| Custom Removals | 303 | 303 | Separate research queue |

All 225 public Expanded Reach rows have the directory's Core label. Counting them twice would inflate coverage. The original fields imply 384 total Core-coded rows. The independent application tier used for comparison separates Expanded Reach and records the original label in source observations. For Weekday, ID 30653, the public Core observation remains alongside the reconstructed Expanded Reach classification. MaxPreps, ID 29484, is an Ultimate directory entry omitted from the supplied pricing reconstruction. The reported pricing list has 647 standard names, including 638 in common with the public standard list. We did not re-fetch pricing, use an account or independently establish subscription eligibility.

The nine pricing-only candidates are Capturify, Customers.ai, Data Legion, DemandScience, LeadOcean, Leadfeeder, Lightcast, LocalPipe and UNPAN. Their domains are candidate metadata. Policy-page or help-center references require independent confirmation. The reconstruction stores only a small set of public brand facts and Weekday's classification. [Dataset terms](../../app/catalog/README.md) apply.

The offline inventory replay yielded **951 distinct matched IDs, zero additional IDs and zero working-tier mismatches**. Its five research waves contained 13, 284, 124, 227 and 303 rows. Every source row was untested with dispatch disabled. The source's route counts were independently reproduced for the standard group.

| Lead in the 648 | Count | Interpretation |
| --- | ---: | --- |
| HTTPS reference | 405 | Review form ownership, current requirements and permission |
| Email without a listed opt-out URL | 206 | A contact may be inappropriate, undeliverable or unrelated to rights requests |
| HTTP reference | 14 | Block submission. Re-establish a secure route |
| Additional policy or form lead | 9 | Identity and current route need confirmation |
| Guide only | 2 | No operating mechanism established |
| No listed route | 12 | Research needed |

These counts describe public leads before filtering. The curated data omit all individual contacts, non-HTTPS routes, query parameters, fragments and other unsuitable links. Of 511 raw URL and 794 raw email fields in the 942-row directory, the projection retains 487 HTTPS references and 538 role mailbox candidates. Delistd contributes 974 HTTPS references and 667 role mailboxes before cross-source deduplication. Even a retained role address is quarantined.

## Reconciliation and drift

We loaded 942 public directory rows, nine brand additions, 1,455 Delistd rows and one historical-only ClustrMaps record. **266 cross-source pairs** reconcile to one candidate each. Matching requires an identical normalized hostname and matching normalized name, including a conservative corporate-suffix comparison, or a reviewed exact-domain alias. ZoomInfo Technologies, MobileMonkey and Lightcast have explicit mappings supported by California filings 1137, 1861 and 1259. A controller's registered name may differ from the public brand. Radaris has a current Delistd lead and a historical Optery reference. The German entry stays separate.

Across the bundled index, 374 candidate rows share 179 hosts, and six normalized names each identify two distinct records. InMobi, LiveIntent, Search Quarry, Spectrum Mailing Lists, Sterling and eLocal USA require a domain to resolve unambiguously. No shared domain, email address or form is sufficient evidence for a controller-wide request. The 2,141 rows may include related, duplicate, unavailable or out-of-scope entities. There are 63 route conflicts, 24 role-address conflicts and three tier conflicts in the filtered observations. These are review signals. A conflict withholds the single candidate URL, while retaining observations for review.

The [April snapshot](https://github.com/optery/optery-data-brokers-directory/tree/bc8c0e49e53af4555d07cb345f65515e63dcb9d3) had 956 rows, including 318 custom rows. ID 21367 occurred twice, leaving 955 distinct IDs. Against December, 59 IDs disappeared, 46 appeared and 93 surviving IDs changed selected facts. The field changes overlap and include 66 tier, 16 retained route, eight route-class, seven retained mailbox, four title, three category and two domain differences. ID 26741 changed from pointcom.com to point.com. ID 27263 changed from number.com to numbercom.com. These observations do not establish corporate succession. The [machine-readable comparison](../../app/catalog/optery-changes.jsonl) retains previous values for changed fields and rows for additions or disappearances. Delistd's upstream research dates are distinct from Family Privacy review dates.

## Public registries

* The [California Privacy Protection Agency](https://cppa.ca.gov/data_broker_registry/) published a 2026 table marked updated 2026-10-30. We parsed the [CSV](https://cppa.ca.gov/data_broker_registry/registry.csv) locally as 625 filings. The public website column may contain multiple semicolon-separated sites. We removed schemes, paths and a leading `www.`, then compared exact hosts against the reviewed catalog. The [factual overlap](../../app/catalog/ca-registrations.jsonl) consists of **669 host and filing pairs, 641 distinct hosts, 602 filing numbers and 767 catalog records with a host match**. These include 297 standard and 14 custom candidates. Sixteen hosts appear in more than one filing. For example, leadfeeder.com appears under filings 1528 and 1529. Reports of shared ownership are evidence for investigation only. The [California terms](https://www.ca.gov/legal/conditions-of-use/) distinguish public information from third-party content. We retain public numbers and host facts only. The [DROP program](https://privacy.ca.gov/drop/) requires California residency. This application does not use it for Tennessee households.
* The [Oregon Division of Financial Regulation](https://dfr.oregon.gov/business/licensing/data-broker-registry/Pages/index.aspx) describes annual registration, opt-out method disclosures and its license verification search. These are leads for a human reviewer. No provider search was run.
* Texas [SB 2105, §§ 509.005–006](https://capitol.texas.gov/tlodocs/88R/billtext/html/SB02105F.htm) establishes registration and a searchable central registry. Previously cited Secretary of State routes returned a redirect or 404 during research. No Texas list is bundled.
* Vermont [9 V.S.A. § 2446](https://legislature.vermont.gov/statutes/section/09/062/02446) covers registration and consumer opt-out disclosures. The statute also displays a version effective 2027-01-01 requiring a public spreadsheet. The registration site returned an access restriction. No Vermont list is bundled.

A registry entry is a self-reported filing. The site may cover another product, may be outdated or may identify an unrelated operator sharing a domain. No jurisdiction-specific rights are inferred.

## Human route research

All 23 requested targets and 17 additional targets have offline guidance in [pilots](../../app/catalog/pilots.json) and [additional reviews](../../app/catalog/reviews.json). The checks distinguish a no-cost option to investigate, a human decision, and the strongest defensible evidence. The [coverage guide](../brokers/coverage.md) explains how to read them. Sources include the public directory and registration references above, Delistd [broker metadata](https://github.com/drumandbytes/delistd/blob/18f936031c0c7d7feab9c65a9603d9efac87250a/data/brokers.yaml), OpenOptOut [specifications](https://github.com/rlnunez/openoptout-brokers/tree/d268ee1b2fe1e9837a5938f64710dd65a1b5e08c/brokers) and RightOut's [provider review](https://github.com/Olli0103/rightout/blob/8aa27ac9ce60a355b5eb702fbdff792f9aa69823/docs/provider-terms-review.md). The OpenOptOut files lack populated structured verification dates. RightOut records restrictions on several public automation paths, including Spokeo, BeenVerified, PeopleFinders, ThatsThem and the PeopleConnect suppression process. We assume no automation permission for any site.

| Evidence | What needs confirmation |
| --- | --- |
| California filing 1242 names Intelius and US Search. 1241 and 1243 identify TruthFinder and Instant Checkmate separately. OpenOptOut's PeopleConnect spec describes a common tool. | A shared tool may have scope limits. Review the receipt before considering a second request. Verify every product independently. |
| Filing 1322 lists BeenVerified, PeopleLooker, PeopleSmart and NumberGuru among others. | A comprehensive form might exclude contact, property or phone lookups. Check affected products and exact identifiers. |
| Filings 1361 and 1366 associate Spokeo with ThatsThem, and FastPeopleSearch with USPhoneBook respectively. | Verify each site's listing and policy separately. Shared operator evidence cannot establish shared suppression. |
| Whitepages and 411.com have related route leads. Delistd and the directory disagree on the Whitepages route. | Check the current form, human call requirement and premium limitations. Do not assume common ownership from a URL. |
| TruePeopleSearch, MyLife, PeopleFinders, FamilyTreeNow, Radaris and ClustrMaps have listing or privacy-page leads with eligibility, challenge, stale-page or delivery uncertainty. | Confirm exact brand, person and current human checks. Recheck public URLs individually. |
| Acxiom and ZoomInfo have private or professional database leads. UNPAN and LeadOcean are solely reconstruction leads. | Confirm eligibility, identity and the actual consumer channel. Keep written scope, profile visibility and paid visibility separate. |

The 17 further reviews cover AdvancedBackgroundChecks, Apollo, Epsilon, InfoTracer, LexisNexis Risk Solutions, LocateFamily.com, Lusha, NumberGuru, Nuwber, PeopleConnect, PeopleWhiz.com, Pipl, RocketReach, SearchPeopleFree, SpyDialer, Veripages and ZabaSearch. Each has a source-spec reference for audit. The reviewed spec names identify external research locations only. No upstream selector, workflow file or executable code is imported. No current free path, response time, status, account requirement or success rate was independently tested on any broker.
