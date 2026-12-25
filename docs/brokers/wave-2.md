# Removal route evidence · 23 December 2026

**Zero live-qualified removal workflows.** Two product-specific requests
can attempt a first write under a separate owner authorization. Six pages
have read-only inspection contracts. The pre-existing PeopleConnect action
can start sign-in. No live write or real identity was used for this review.
See the [pilot commands](../operations/one-adult-pilot.md),
[source register](wave-2-sources.md), [previous guide comparison](route-evidence.md)
and [controlled results](../wave-2-results.md).

## Priority and remaining qualification

Ordered by the ability to bind one listing with little disclosure, then by
reuse and likely owner effort. No measured prevalence data was available.
Checked public opt-out entry points, first-party references, the local
mail directory and upstream implementations. No documented public removal
API with equivalent product scope was established for any row. A web
application's internal endpoint is only evidence about its own form.
No tested mail fallback establishes suppression of the same listing.
Role addresses below are research leads for general correspondence.
The current route book and an adult's grant still govern every letter.

The network proxy returned **403 to CONNECT before TLS** for the nine
sites marked †. An archived capture is dated separately. Archive responses
are not evidence of a broker's current availability. The exact additional
blockers, attempted alternatives and next steps are per product.

| Product and public route | Evidence and mail scope | Implemented scope and remaining gate |
| --- | --- | --- |
| [PeopleFinders](https://www.peoplefinders.com/opt-out) † | [18 Dec template](https://web.archive.org/web/20261218005658/https://www.peoplefinders.com/opt-out) has listing URL, email, request verification token and Send Request. Filed customercare inbox. | **Request pilot**. The packaged relay also returned unreachable. Need access and owner authorization to verify the Vue handler, actual POST sequence and redirects. Capture a sanitized response classification, authenticated verification semantics and exact listing result before adding continuation. |
| [Spokeo](https://www.spokeo.com/optout) † | [18 Dec entry](https://web.archive.org/web/20261218005659/https://www.spokeo.com/optout) and component require a URL, email and reCAPTCHA. Corroborated privacy inbox. Directory advice differs by jurisdiction. | **Request pilot**. Need the owner's connection and consent. Verify the challenge can complete with approved traffic, JSON encoding, error vs notice, sender, link and receipt for that URL. Never infer AnyWho. |
| [IDCrawl](https://www.idcrawl.com/remove-my-information) | Removal and privacy pages returned HTTP 202 with empty WAF challenges. [29 June capture](https://web.archive.org/web/20260629150323/https://www.idcrawl.com/remove-my-information) also 202. Earlier rendered page and Delistd agree on URL and email. Support offers help finding a profile. | Replayed a synthetic link only. Need normal browser access to read the actual submission action, fields, scripts and challenge, then an authorized owner case to validate the verification email, expiration and result. |
| [FastPeopleSearch](https://www.fastpeoplesearch.com/removal) † | [14 Dec](https://web.archive.org/web/20261214050910/https://www.fastpeoplesearch.com/removal) shows POST to /optout-start-submitted, self and agent fields, email, legal certification and Turnstile. Listed privacy mailbox. | **Inspection**. Capture exact terms for explicit personal consent, self-only encoding and challenge outcome. Observe the post-email selector and receipt with authorization. Synthetic follow-up with a URL proves only the primitive. |
| [USPhoneBook](https://www.usphonebook.com/removal) † | [16 Dec](https://web.archive.org/web/20261216032414/https://www.usphonebook.com/removal) shows verifyEmailForm, POST /removal, token, self and agent fields, agreement and a later link. Delistd removed info after a bounce. Bundled support differs. | **Inspection**. Verify the recipient for the self path and required phone or address after verification. Pin the link expiry and final listing result. Synthetic phone follow-up confers no authorization. |
| [Whitepages](https://www.whitepages.com/suppression-requests) † | [21 Dec](https://web.archive.org/web/20261221120918/https://www.whitepages.com/suppression-requests) shows step 1 of 5, profile URL and Next. Filed legal inbox. Its commercial lookup API provides no observed suppression operation. | **Inspection**. Need the authorized listing for steps 2–5. Bind record confirmation, reason and any call to the adult. Check premium visibility and 411 independently. |
| [ThatsThem](https://thatsthem.com/optout) † | [10 Dec](https://web.archive.org/web/20261210163747/https://thatsthem.com/optout) declares /optout, name, street, city, state, ZIP, email and phone. Listed optout inbox differs from an upstream support contact. | **Inspection**. Determine minimum accepted disclosure and Turnstile flow from the live client. Pin encoding and receipt before authorizing the broader field set. |
| [PeopleConnect](https://suppression.peopleconnect.us/) · Intelius, US Search, TruthFinder, Instant Checkmate | HTTP 200 shell and [policy](https://peopleconnect.us/privacy-policy/). Same app.82072afbd46ca6dfc5e3.js as the prior review. Intelius filed legal contact. Account deletion and search suppression have different scope. | **Sign-in request only**. Needs consenting adult sign-in, then observation of identity selection, records, suppression controls and per-product receipts. A shared portal creates a conservative duplicate hold. It supplies no sibling outcome. |
| [AnyWho](https://www.anywho.com/optout/) | HTTP 308 to /optout, then 308 to Spokeo /optout. No distinct equivalent contact established. | Portal relationship confirmed. Need evidence a specific AnyWho URL is accepted, plus controller, separate receipt and independent checks. Reject AnyWho in the Spokeo pilot. |
| [BeenVerified](https://www.beenverified.com/app/optout/search) † | Archive lookup returned 503. OpenOptOut describes /svc/optout/search/ and an owner pick. Filed privacy inbox. | Need first-party endpoint and query disclosure confirmation. Exercise unique and ambiguous records separately, then bind confirmation to the selected brand. Keep PeopleLooker separate. |
| [TruePeopleSearch](https://www.truepeoplesearch.com/removal) † | [22 Dec capture](https://web.archive.org/web/20261222103402/https://www.truepeoplesearch.com/removal) returned 503. Filed privacy inbox. Secondary sources disagree on sequencing. | Need an accessible page to distinguish mail before selection from final confirmation. Validate the sender, selected row, listing-specific control and terminal signal. |
| [FamilyTreeNow](https://www.familytreenow.com/optout) † | [11 Dec capture](https://web.archive.org/web/20261211184653/https://www.familytreenow.com/optout) returned 403. Filed privacy inbox. Guides disagree on consent and email order. | Need current representation language and email order, then an authorized match and receipt. Do not include relatives in disclosure or infer family-wide suppression. |

## What the two programs actually bind

The [PeopleFinders app](https://web.archive.org/web/20261218005700js_/https://www.peoplefinders.com/assets/js/app/app.81a1acd01dd195e57c8b.js)
also references /opt-out/removal-request and /opt-out/submit. The lazy
opt-out.74133e5a6df58a6ae40c.js chunk returned 404. Only the template's
same-origin POST /opt-out is admitted. If Vue intercepts and changes it,
the attempt stops. The [Spokeo entry](https://web.archive.org/web/20261218005701js_/https://assets.production.spokeo.com/assets/packs/packs/v10/optout/index.entry.c0c958ce0dddc2b6b6a0.js)
led to the [23 November component](https://web.archive.org/web/20261123234035js_/https://assets.production.spokeo.com/assets/packs/84862.2deadab450847cfdc352.js)
which posts to /opt_out with authenticity_token, email, recaptcha and url.
The JSON encoding is a hypothesis tested locally. A provider requiring
unapproved writes cannot finish. No challenge bypass is included.

Reviewed script URLs are versioned references, not byte-level attestations
of every dynamic dependency. Before field entry, compare the form, button,
destination and required references. Bind hidden tokens and enforce the
exact write again in the dispatcher. Once values are released, deny other
network requests. A transport response can yield only a dispatch signal.
Any interrupted possible send stays held. The pilot revisions expire after
23 March 2027. Neither can become a standing removal by adding a result file.

## Maintenance

Archive comparisons used inert Chromium after stripping archive URL prefixes
and restoring same-site form paths. Nothing from those pages ships as code.
For a fresh comparison, use the [anonymous inspection command](../operations/one-adult-pilot.md).
Review dynamic behavior separately. Never run third-party automation on a
household or treat a successful inspection as authority.

Run `python -m app.registry --backlog > before.json` on the prior checkout
and repeat to `after.json` here. Run
`python tools/route_audit.py before.json after.json`. Investigate each
quarantine by product, including changes to the form contract hash, active
revision, workflow, recipients, controller and lost capabilities. Use
`tools/health_diff.py` for redacted public observations. Keep destinations
and templates disabled until reviewed and replayed. A mismatch in the
live email contract holds that attempt. No automatic installation or
promotion is performed.
