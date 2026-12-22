# Release qualification · 0.4.0

Reviewed 2026-12-22. Every test used invented people and local servers. No broker, search engine, mail provider or AI service was contacted, and no real household data was used.

## Decision

**Ready for the owner's final review, if CI is green on the commit being merged.** After merging it is suitable for a supervised trial by one household.

It is **not** proven to remove anything from a real broker. It makes no claim to match a commercial removal service. Keep any service you pay for until you have compared results side by side.

## Critical and high findings

No critical finding. Five high findings, all fixed.

| Finding | Effect | Correction | Regression test |
| --- | --- | --- | --- |
| A forged sender address could settle a request | Anyone could make a request look finished | A reply without its reference needs a DMARC or DKIM pass recorded by the adult's mail provider | `tests/test_v3_features.py` |
| Cloud AI could receive unrelated mail and unredacted details | Private mail or a name or address could leave the computer, if an adult had turned on cloud AI | Only matched replies are sent. Redaction covers name parts, reformatted addresses, dates and links | `tests/test_v3_features.py` |
| AI output could dismiss a question and supply a link | A hostile reply could hide a deadline or offer a phishing link | AI cannot settle a question or refusal. Its links are discarded | `tests/test_v3_features.py` |
| Two development lines had separate database histories | Installing both stopped the upgrade with "multiple heads" | One joining migration, tested from each starting point | PostgreSQL drill below |
| A listing that came back after two clean checks was reported as an ordinary sighting | The household was not told that data had returned | A lasting mark survives failed checks, profile edits, retention and long gaps | `test_return_is_found_however_long_after_the_absence` |

The first three were already corrected on a separate, unmerged branch. That branch is now part of this one.

## Medium findings, fixed

| Finding | Regression test |
| --- | --- |
| A listing still visible after a broker said "done" raised nothing. The case now opens again after seven days. | `test_listing_that_outlives_a_broker_claim_reopens_the_case` |
| Same-name relatives at one address and landline could be confirmed as the adult when the listing's birth year could not be checked | `test_listed_birth_year_the_vault_cannot_check_never_confirms` |
| Mail refused before any content was sent was held as "maybe sent" | `test_refusal_before_message_data_is_not_an_uncertain_send`, `test_failed_permission_check_is_not_an_uncertain_send` |
| Backups from earlier versions were refused | `test_archive_from_before_additive_columns_restores` |
| Updates changed the database while the app could still write and send | `test_setup_stops_writers_before_migrating` |
| Old site instructions looked current. They are now marked after 180 days. | `test_old_site_notes_are_marked_out_of_date` |
| The release workflow could publish packages through unpinned actions | Pinned to commits |

## Tests

| Check | Result |
| --- | --- |
| Unit, integration and adversarial tests | 490 passed |
| Every API route tried as another adult, as a delegate and with another adult's record ids | No access. The suite fails if a new route is left out |
| Browser journeys: enrollment over TLS, Autopilot with a local mail server, removal, guidance and imports, household operations | 5 of 5 passed |
| Accessibility, light desktop and dark phone | 24 views, no automated WCAG 2.1 A/AA violations. No manual screen-reader test |
| PostgreSQL upgrade from 0.3.0 and from both 0.4.0 development lines, with data | Same row counts, schema matches the code, records decrypt |
| Upgrade failure injected halfway | Rolled back as a whole. The retry succeeded |
| Downgrade to 0.3.0 and opening it with 0.3.0 code | Passed |
| Restore of each older archive | Passed. Processing starts stopped |
| Scheduler: expired leases, retries, duplicate and crashed work | Covered in `tests/test_scheduler.py` |
| Docker Compose: clean install, upgrade, rollback, worker recovery, two adults over HTTPS, only the courier has internet | Passed in CI on 2026-12-22, commit `abadc3c`. Not repeated by hand, because container images could not be downloaded where this review ran |

The PostgreSQL drills above ran on version 16. The CI container upgrade ran on 17, the production version.

## Broker coverage by evidence

| Capability | Entries | Evidence |
| --- | ---: | --- |
| In the catalog | 2,161 | Attributed public directories and registry |
| Email request | 1,110 through 977 contacts | 493 contacts filed with the California regulator, 47 in two directories, 437 in one. Sending is tested with a local server only |
| Guided web form | 257 through 246 sites | Links from directories. The adult submits |
| Reviewed site instructions | 20 | Archived public pages. 9 archived forms, 8 need review, 2 restricted, 1 on hold |
| Mail route or guided form | 1,345 | Overlap of the two rows above removed |
| Automatic search or form submission on a real site | 0 | Demonstration only |
| Independently verified absence on a real site | 0 | Demonstration only |
| Contact or removal confirmed with a real broker | 0 | Not attempted |

## Still needs real-world validation

1. Delivery, bounce rate and spam placement with a real mailbox and a small first group of brokers.
2. Reply sorting on real replies, reviewed privately by the household.
3. At least two monthly rounds of the adult's own checks on people-search sites, compared with any paid service.
4. The current state of the 19 priority web forms, and the browser helper on them.
5. Live AI and alert providers, for anyone who wants them.
6. A security review by an independent person. Review the courier first, because it holds the vault key and has internet access.

Follow the [owner acceptance procedure](operations/privacy-operations.md#separate-owner-acceptance).

## Material limitations

- "Done" is what a broker reported. The app cannot see inside a broker's systems.
- Public searches are done by the adult. Two clean rounds are recorded as the adult's own observation, never as independent proof.
- The courier's destinations are limited in code, not by a separate network filter.
- Whoever controls the computer and its keys can read the data.
- A restored backup does not know about letters sent after it was made. See [recovery](operations/recovery.md).
- Removing details before a cloud AI call is best effort.
- Law citations have had no legal review.
- Requests on behalf of children or parents are not supported.
