# Implementation ledger

What works today, how it was shown, and what is missing. Current for 0.4.0, 2026-12-22. See the [qualification report](release-qualification.md) for test results and the [change log](../CHANGELOG.md) for history.

**Evidence levels**

| Level | Meaning |
| --- | --- |
| Local | Automated tests with invented people and local servers |
| Simulated | Works only in the built-in demonstration |
| Research | Read from public sources. Not tried |
| Live | Shown with a real service. **Nothing has reached this level** |

## Requests and replies

| Capability | Evidence | Limits |
| --- | --- | --- |
| One approval, then email requests, one reminder and a new round every 180 days | Local | No real provider or broker |
| Approval tied to the exact letter, details, recipients, brands and sender | Local | A changed contact is held until reviewed |
| No repeat after a possible delivery, crash or retry | Local | The adult reconciles uncertain deliveries. A restored backup does not know about later letters |
| Consent, pauses and stops checked again just before sending | Local | A message already handed over cannot be recalled |
| Replies sorted, with deadlines and safe links | Local | English patterns written for the tests. Accuracy on real replies is unknown |
| State, EU, UK and Canadian law citations | Research | No legal review. Voluntary by default |
| Optional AI summaries | Local, with stand-in providers | Off by default. Redaction is best effort |
| Alerts with counts only | Local, with stand-in providers | Email alerts cannot report that the mailbox itself failed |

## Finding and watching listings

| Capability | Evidence | Limits |
| --- | --- | --- |
| Catalog of 2,161 entries, 1,345 with a mail route or guided form | Research | Contacts are untested. Entries can overlap |
| Private search checklists and 20 reviewed site instructions | Research | The adult searches. Notes are marked out of date after 180 days |
| Matching that needs an exact name and two other details | Local | Scores are not calibrated. Uncertain matches go to the adult |
| Returns reported after two clean rounds, however long after | Local | Depends on the adult's checks |
| Cases that open again when a listing outlives a broker's claim | Local | Needs a sighting seven days or more after the claim |
| Automatic discovery and independent verification | Simulated | No real site. None planned without separate review |
| Search-engine cases for four engines | Local | The adult submits refresh requests |
| Custom websites, with drafts, deadlines and appeals | Local | The adult sends the request |
| Web forms: ranked list, quick copy and browser helper | Local | No live site, Firefox or real toolbar click. CAPTCHAs stay with the adult |

## Household, privacy and operation

| Capability | Evidence | Limits |
| --- | --- | --- |
| Separate encrypted profiles, required authenticator, revocable read-only sharing | Local | Whoever holds the computer and keys can read the data |
| Every route tried as another adult and as a delegate | Local | |
| Reports for 30 and 90 days as PDF or JSON, counts only | Local | Broker claims, own checks and verified absence are counted apart |
| Local assistant connection (MCP): eight read-only tools, 15-minute access | Local | Off by default. Cannot approve, send or change anything |
| Scheduler with leases, retries and crash recovery | Local | No long-running home test |
| Encrypted backups and restore, including older archives | Local | Tested at small size |
| Upgrade from 0.3.0, failed upgrade, downgrade | Local, PostgreSQL | |
| Clean install, upgrade and network isolation in containers | CI | |
| Only the courier has internet access | CI | Destinations are limited in code, not by a network filter |
| Accessibility | Local, automated | No manual screen-reader test |

## Not implemented

| Item | Why |
| --- | --- |
| Automatic web-form submission | Needs an isolated browser, reviewed terms and supervised live tests. CAPTCHAs will not be bypassed |
| Requests for children or parents | Needs a decision on proof of authority |
| Outlook.com, Hotmail and Proton mailboxes | They do not accept app passwords from other programs |
| Automatic updates of broker data | Changes arrive only with a reviewed release |

## Next steps

1. Independent security review, starting with the courier.
2. A supervised trial by one consenting household, following the [owner acceptance procedure](operations/privacy-operations.md#separate-owner-acceptance).
3. A network filter in front of the courier.
4. Tune reply sorting on privately reviewed real replies.
5. Recheck the 19 priority web forms and record the date for each.
