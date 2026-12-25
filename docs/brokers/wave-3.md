# Public checks and broker capabilities

**25 December 2026 · No authorized live submissions, live confirmations or independently verified removals.** These three counts are zero for every row. No executable browser workflow has proved an entire removal. No mail destination is qualified for the same listing-specific operation. Keep ordinary privacy mail separate.

## Where access stopped

The restricted development shell could not establish DNS or proxy sockets.
The managed network resolved names. Nine CONNECT requests received 403
before a TLS session with the broker. This is a proxy decision. Three
public destinations returned HTTP responses, detailed below. No sign-in,
personal query, form submission or challenge workaround was used.
The packaged relay has no ambient proxy. It could resolve public addresses
but all 12 attempts reported `connect_failed` at the TCP stage before TLS.
Chromium never received those pages. The installed renderer and restricted
sockets passed their synthetic smoke checks. This localizes the observed
blockage. It leaves real application interoperability unproven.

The [owner session](../operations/one-adult-pilot.md) tests all 12 starts.
A **page** check records reachability. A **form** check compares inert HTML
against reviewed controls. The two **request** checks additionally compare
versioned initial scripts, and separately authorized writes enforce a
listing match, field allowlist, destination, script policy and form tokens.
No raw site response is included in the report.

| Product | Managed public read | Shipped action and controlled evidence | Required evidence before expanding |
| --- | --- | --- | --- |
| PeopleFinders | CONNECT 403 | Form and first-request pilot. Exact name, city, state and G-number link. One URL-encoded request in replay. | Recover the current opt-out component, verify the actual handler, POST and error or receipt, then authenticate the email and check the record independently. |
| Spokeo | CONNECT 403 | Form and first-request pilot. Product-specific path, token checks and JSON request in replay. | Review the full loaded bundle and ordinary challenge, encoding, receipt, sender, link and verification outcome. No AnyWho authority. |
| IDCrawl | 202, WAF challenge and empty body | Page. The two-stage replay is fictional. | Obtain the real form, method, token, permitted challenge and confirmation semantics. |
| FastPeopleSearch | CONNECT 403 | Form only | Verify individual and agent branches, declarations, verification and selection. No implicit attestation. |
| USPhoneBook | CONNECT 403 | Form only | Check role, agreement, email path, final suppression and independent search. |
| Intelius via PeopleConnect | 200, 820-byte application shell | Page and a separate isolated sign-in email action only | Review authenticated selection, suppression and Intelius-specific observation. |
| US Search | Same PeopleConnect shell | No separate write | Confirm the product is affected and independently check its listing. |
| TruthFinder | Same PeopleConnect shell | No separate write | Confirm the product is affected and independently check its listing. |
| Instant Checkmate | Same PeopleConnect shell | No separate write | Confirm the product is affected and independently check its listing. |
| TruePeopleSearch | CONNECT 403 | Page | Verify the access step, consent, search, selection and email. |
| BeenVerified | CONNECT 403 | Page | Verify the current first-party search and selection before relying on a third-party endpoint description. |
| Whitepages | CONNECT 403 | Form only | Review all five steps. Keep private phone verification with the adult. |
| FamilyTreeNow | CONNECT 403 | Page | Verify terms, verification, search, selection and completion. |
| ThatsThem | CONNECT 403 | Form only | Confirm required address fields, purpose, actual write and result signals. |
| AnyWho | 308, no redirect followed | Page | Determine whether a specific AnyWho listing is in scope and test it independently. |

A missing or unreviewed script, changed destination, new terms, denied
request, unexpected secondary write or unsupported challenge can prevent
either pilot from dispatching. A static match is insufficient to establish
that the site functions. Neither pilot qualifies for unattended confirmation,
verification or recurrence. There are no live cases pending propagation.

## Reproducible source and maintenance notes

* The [Wave 2 table](wave-2.md) links the public pages, original archive
  captures and review limitations. For the three PeopleFinders and four
  Spokeo initial scripts in `app/catalog/web`, compare the exact HTTPS
  URLs with Internet Archive raw captures using the `id_` replay modifier
  at 20261218005700 and 20261218005701 respectively. Hash the **decoded**
  file bytes, excluding transport gzip and archive rewrites. Recipes carry
  the ordered SHA-256 values. Only identity encoding is accepted at runtime.
  These are dated references. The extra PeopleFinders opt-out chunk returned
  404 and the first additional Spokeo chunk returned a redirect. Dynamic
  dependencies remain incomplete. Do not authorize arbitrary scripts.
* Revisited [Delistd 3.8.2](https://github.com/drumandbytes/delistd/tree/5f6617c2b1326776b6bf5751a18f373ec3a5583b)
  under MIT. Its weekly checks and separation of provider onboarding from
  sending informed the review job and courier. Device-only and hashed-ID
  objections cannot stand in for a household's listing removal.
* Rechecked the [OpenOptOut, broker, email and datapurge pins](wave-2-sources.md).
  The AGPL components describe a general PeopleFinders step, an unverified
  BeenVerified search and Microsoft Graph authorization. No plugin or
  automation code was imported. The MIT datapurge lead remains descriptive.
  Reused the project's own route comparison, renderer and mail transport.
  The Outlook implementation follows Microsoft's [device authorization](https://learn.microsoft.com/en-us/entra/identity-platform/v2-oauth2-device-code)
  and [mail protocol guidance](https://learn.microsoft.com/en-us/exchange/client-developer/legacy-protocols/how-to-authenticate-an-imap-pop-smtp-application-by-using-oauth).
* The optional weekly local run spaces page starts by at least 20 seconds
  and conditional script reads by five seconds. Review flags preserve prior
  match history. A new exact match may clear drift, never authorize a write.
  Unavailability does not imply an absent listing. The repository checks
  supported capabilities and expiry separately from the [public registry
  comparison](../../app/catalog/README.md#weekly-evidence-review). Run
  `python -m app.registry --backlog` on both revisions, then
  `python -m tools.route_audit before.json after.json`. Review changed
  contacts, checkpoints, lost methods, destinations and controller scope
  before shipping. No job edits the release book or executes a remote rule.
  Weekly public form checks cover the listed routes only.
