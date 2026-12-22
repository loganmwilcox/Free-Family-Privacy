# Discovery and removal maturity

Reviewed 2026-12-22. These are public policy and form snapshots. A snapshot can be incomplete or out of date. No household data was used. Links below cite the evidence for the assessment. Never enter details into an archive.

The [catalog matrix](coverage.md) counts commissioned capabilities separately. The [local rules](../../app/workflows/assisted.py) cover 20 catalog entries. They support owner-led public searches and known-listing checks, or a hold for changed ownership. The discovery engine has zero web requests and retries. A separately approved browser handoff may direct an agent to research a reviewed route without releasing identity fields. No handoff establishes verified public absence. Independently approved [mail routes](../operations/autopilot.md) have their own consent and retry policy.

| Provider and evidence | Maturity | What to check with the owner |
| --- | --- | --- |
| [Whitepages privacy page](https://web.archive.org/web/20260716175201/https://www.whitepages.com/privacy) | Review needed | General policy only. Reconfirm the listing suppression URL and any phone challenge. Premium visibility stays unknown. |
| [Spokeo](https://web.archive.org/web/20261218005659/https://www.spokeo.com/optout) | Archived form | Check each distinct listing URL and the email confirmation step. |
| [TruePeopleSearch](https://web.archive.org/web/20261212090933/https://www.truepeoplesearch.com/removal) | Restricted | A challenge prevents qualifying the form. Leave record selection and confirmation to the owner. |
| [FastPeopleSearch](https://web.archive.org/web/20261214050910/https://www.fastpeoplesearch.com/removal) | Archived form | Review the name, email and challenge. Check the verification link within 24 hours. Allow three days for processing. |
| [PeopleFinder.com](https://web.archive.org/web/20191111003903/https://www.peoplefinder.com/optout.php) | Review needed | Old generic page. Confirm current control and process. Keep PeopleFinders and similarly named domains separate. |
| [PeopleFinders](https://web.archive.org/web/20261218005658/https://www.peoplefinders.com/opt-out) | Archived form | Check the listing URL and email step. Keep query parameters on the provider's site. |
| [BeenVerified](https://web.archive.org/web/20241116205135/https://www.beenverified.com/app/optout/search) | Review needed | A redirect and [old policy](https://web.archive.org/web/20150316123857/http://www.beenverified.com/privacy) cannot establish a current address. Reconfirm before record selection. |
| [TruthFinder](https://web.archive.org/web/20221002161729/https://www.truthfinder.com/opt-out/) | Review needed | Check the current product policy and suppression center. An old handoff is insufficient authority. |
| [Intelius](https://web.archive.org/web/20221129041956/https://www.intelius.com/opt-out) | Review needed | Confirm the current suppression center and product scope before any private verification. |
| [InstantCheckmate](https://web.archive.org/web/20261214165403/https://peopleconnect.us/privacy-policy/) | Review needed | The controller policy points to separate products. Reconfirm the product's own process. |
| [US Search](https://web.archive.org/web/20261218121914/https://suppression.peopleconnect.us/) | Review needed | Common portal is a research lead. Verify participation and scope independently. |
| [MyLife](https://web.archive.org/web/20261216032414/https://www.mylife.com/privacyrequest) | Review needed | Compare the form with the [privacy policy](https://web.archive.org/web/20261207035641/https://www.mylife.com/privacy-policy). Confirm eligibility and required fields before acting. |
| [FamilyTreeNow](https://web.archive.org/web/20261211184653/https://www.familytreenow.com/optout) | Restricted | Access challenge. Never upload relatives' information. |
| [USPhoneBook](https://web.archive.org/web/20261216032414/https://www.usphonebook.com/removal) | Archived form | Review name, email, challenge, 24-hour link and three-day processing guidance. |
| [ThatsThem](https://web.archive.org/web/20261210163747/https://thatsthem.com/optout) | Archived form | Check name, address, phone and email against the listing. Watch for confirmation within 72 hours. |
| [CyberBackgroundChecks](https://web.archive.org/web/20261216032414/https://www.cyberbackgroundchecks.com/removal) | Archived form | Check the selected record, name, email, challenge, 24-hour link and three-day processing guidance. |
| [SmartBackgroundChecks](https://web.archive.org/web/20260928061815/https://www.smartbackgroundchecks.com/optout) | Archived form | An email and terms check precede selection of up to five records. Check caches separately. |
| [ClustrMaps](https://web.archive.org/web/20260509191655/https://clustrmaps.com/bl/opt-out) | Archived form | Email is the first step. Verify current later steps, people listings and address listings separately. |
| [Happierleads](../../app/catalog/README.md#public-company-information) | Archived form | Email opt-out, data rights requests and cookie choices have different effects. Catalog and guidance only. |
| [Radaris](https://web.archive.org/web/20260929222104/https://radaris.com/control/privacy) | On hold | A court transfer notice raises a controller change. Suppress contact and monitoring until requalified. Keep historical case evidence subject to retention. |

The [PeopleConnect policy](https://web.archive.org/web/20261214165403/https://peopleconnect.us/privacy-policy/) and [suppression center](https://web.archive.org/web/20261218121914/https://suppression.peopleconnect.us/) establish a reason to investigate shared administration. Email and birth date are possible portal checkpoints. Do not infer that a single request covers all products. A filing, parent name or shared domain cannot authorize a new recipient.

## Local file support

The 2026-12-22 review prioritizes the public people-search products in this table. The [offline adapter](adapter-development.md#compare-a-saved-file) compares owner-authorized evidence. It has no web access. A candidate gives the adult a reason to check that product. Each related site still requires its own observation and verification.

| Product group | Products | Available work |
| --- | --- | --- |
| Public listings with an archived form | Spokeo, FastPeopleSearch, PeopleFinders, USPhoneBook, ThatsThem, CyberBackgroundChecks, SmartBackgroundChecks, ClustrMaps | Local evidence comparison for all eight. Supervised form help for seven. Spokeo needs separate review of each listing URL. |
| Public listings needing route review | Whitepages, PeopleFinder.com, BeenVerified, TruthFinder, Intelius, InstantCheckmate, US Search, MyLife | Local comparison only for discovery. Any browser research is separately limited to unexpired priority destinations. |
| Access restrictions | TruePeopleSearch, FamilyTreeNow | Stop at the challenge. No offline adapter or browser assignment. |
| Changed controller | Radaris | Processing held until the controller and route are reviewed. |
| Outside the people-search scope | Happierleads | Separate policy guidance. No listing adapter. |

The local adapter accepts authorized CSV and a subset of schema.org JSON-LD. Neither format is asserted to be a broker's native export. Synthetic tests cover the exact catalog domains, hostile links, malformed lists and a restricted access result. No test contacted a broker. The archived pages above are historical research, and do not establish current access rights. No real browser search, automated web submission, agent submission or independent web verification is commissioned.

## Promotion criteria

1. Review current first-party terms, scope, lawful eligibility and necessity of every field. Fall back to manual guidance when any element is unknown. Never invent a selector or bypass a restriction.
2. Exercise classification, multiple records, redirects, denial, unsafe content, incomplete results, revocation, expiry and a site change using synthetic fixtures. Verify that changes quarantine approvals.
3. Use the [owner acceptance procedure](../operations/privacy-operations.md#separate-owner-acceptance) outside development before considering a live status change. Require independent security review of any new transport. Record the exact outcome, date, method, product, limits and expiry privately.
4. Revisit every original and use a fresh permitted query on two separate dates. Owner observations remain limited. A production collector must demonstrate that it can distinguish an actual no-result page from access failure. Commission each capability separately.
