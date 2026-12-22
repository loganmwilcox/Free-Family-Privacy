# Developing a broker adapter safely

The runtime supports inert catalog records, owner-entered observations, local evidence analysis and controlled synthetic workflows. There is no external adapter loader or server-side browser. The optional [confined browser](../operations/browser-tasks.md) runs on the adult's computer, outside the application, and is off by default. Keep those boundaries intact until independent review.

## Local evidence boundary · 2026-12-22

An adult can ask Family Privacy to compare an authorized export for one product against their discovery-enabled fields. This introduces a hostile file boundary. Resolve the owner and lock current consent, policy revision, installation and broker controls before processing. Accept only the reviewed public listing products and exact file structures below. Neither a catalog change, a related brand, a file field nor an agent can select additional products or grant any permission.

* Read at most 64 KiB of UTF-8 text and 20 records in memory. Never accept a path, evaluate a formula, resolve a JSON-LD context, render markup or fetch a URL. Broker network, redirect and retry budgets are zero.
* Reject unexpected structure, instructions, mixed destinations, non-public references and contradictory rows. Match each listing independently. Never join details across rows to obtain a stronger match. A shared name, home and telephone are insufficient. Never retain a bystander's identifiers or a raw export.
* A match creates a local review lead. Only corroborated, inert references and signal labels may appear in the encrypted private assessment. Keep them outside the set of original URLs until an owner records a finding. Expire them under normal evidence retention. Audit opaque IDs and event codes only.
* Treat even a complete empty list as a statement about that file alone. Incomplete, blocked, ambiguous and malformed input cannot advance verification. Preserve prior good sightings, broker claims and deadlines. A possible return prompts the owner to check the source. No import can mark a removal, confirm identity for dispatch, submit a request, alter a grant or establish independent absence.
* Reuse the fenced case scheduler and existing review tasks. At execution, respect owner consent, global, profile and broker pauses, controller holds, dismissed cases and the case monitor setting. A due recheck never replays an old file as fresh evidence.

## Compare a saved file

1. In **Family**, allow discovery for the details you want to compare. Include dates for previous names and addresses. Choose one product in **Brokers**. Open **Discovery and rechecks → Compare a saved listing file**. The option appears on the 16 [supported people-search products](assisted-coverage.md#local-file-support).
2. Use only a file you are entitled to analyze for yourself. Remove unrelated people, secrets, query strings and identifiers embedded in links. Never upload a full birth date, document, page archive, login, session, tracking code or challenge. Choose a UTF-8 CSV, JSON or JSON-LD file up to 64 KiB. Approve the comparison for this file.
3. Review the outcome. A match highlights the private listing reference and the kinds of details that matched. Check the source independently using an authorized method. If you see your listing, use **Record finding** or **Add observation** and corroborate the details you can see now. Record restrictions separately using **Save check**. The app cannot tell when a file was collected or whether it is authentic.
4. A review appears in **Action Center**. The profile or case schedule requests fresh discovery. Once you have recorded a corroborated URL, the reminder asks for original checks and fresh discovery. The normal monthly schedule shortens to seven days for confirmed or returned listings. Weekly, monthly, quarterly and off are explicit overrides. An open review suppresses duplicate scheduled prompts.

### Supported file structures

The [local parser](../../app/workflows/exports.py) implements `public-export-v1`. This release makes no claim that any broker publishes these exact formats. The following examples contain only fictional data and an inert reference. The product host or its www variant must agree with the selected catalog entry. Only a direct HTTPS path with simple, unescaped segments is accepted. The parser rejects obvious redirects and account links. It cannot detect every token or determine whether a path really points to a listing. Review each reference before importing.

A CSV must have unique headers and one to 20 complete rows. The required columns are `name` and `url`. Optional columns are `email`, `phone`, `address`, `city`, `state`, `birth_year` and `year` (the source record year). Headers ignore case, and spaces can replace underscores. The aliases `full_name`, `listing_url`, `email_address`, `phone_number` and `record_year` are recognized. A blank or header-only file is unreadable.

```csv
name,url,email,birth_year
Taylor Example,https://www.spokeo.com/sample/fictional,taylor@example.test,1987
```

For JSON-LD, the root must have an exact `https://schema.org` context and a `Person` or `ItemList` type. Each person needs a plain name and URL. Optional fields are `email`, `telephone`, a four-digit `birthDate` year and an `address` string or `PostalAddress` object with streetAddress, addressLocality or addressRegion. A list requires an exact integer count and an array of direct Person objects. Duplicate keys, unknown fields, alternate contexts and incomplete lists fail closed.

```json
{
  "@context": "https://schema.org",
  "@type": "ItemList",
  "numberOfItems": 1,
  "itemListElement": [{
    "@type": "Person",
    "url": "https://www.spokeo.com/sample/fictional",
    "name": "Taylor Example",
    "email": "taylor@example.test",
    "birthDate": "1987"
  }]
}
```

### Evidence interpretation

| Result | What it means |
| --- | --- |
| `candidate` | At least one exact full name or approved complete alias matches with an email and another corroborator (address, phone or birth year), or with a phone and matching birth year. The exposure can move from unknown to possible only. |
| `possible_return` | A candidate follows two previous owner absence rounds. The old file could predate those checks. Only a new corroborated sighting can reopen the case as returned. |
| `ambiguous` | Weak matches, conflicts, inconsistent versions of the same URL or no corroborated candidates. Distinct records never contribute signals to one another. Unrelated names are discarded. |
| `empty_export` | A structurally complete ItemList explicitly has zero items. This says nothing about an original URL or a fresh search. |
| `technical_failure` | Invalid or unexpected content, an unsafe reference, unsupported structure or an incomplete listing. The parser retains no raw file or error text. |

An observation year must agree with all participating identifiers. With no year, the matched periods must overlap. A reported city or state can veto a conflict but cannot establish a match. Every comparison resets incomplete verification rounds and requires a fresh corroborated observation before supervised form assistance. Earlier good public observations keep their original timestamps. Imported references never enter outgoing fields or count as originals. A paid, operator-only or affiliated product remains unknown.

The API accepts an owner-authenticated, same-origin `POST /api/discovery/import` with `profile_id`, `broker_id`, current `policy_version`, boolean `authorized` set to true, `format` (`csv` or `jsonld`) and `evidence` as text. The response contains an opaque case ID, outcome and confidence. It omits candidate values. The existing encrypted case holds the latest assessment subject to retention. A new assessment replaces it. The file and filename are never persisted. Prior backups have separate retention.

## Start with a candidate

1. Locate a stable broker ID using `app.registry.reconcile(name, domain)`. A missing or ambiguous match requires investigation. Check the filing IDs, alternate names, conflicting routes and prior source revisions. Names and hostnames alone do not establish common suppression.
2. Record the current controller, relevant product, dates, governing terms, available free mechanisms, geography, eligibility, account or fee limits, expected identity checks and desired evidence. Cite authoritative public sources. Keep directory entries as research observations until confirmed. Avoid visiting real brokers in development.
3. For offline research guidance only, update `app/catalog/reviews.json` with a known ID, upstream reference, method, proposed mechanism, manual steps, human checkpoint and verification limitation. Keep instructions plain text and free of personal data. Review the source and changed digest before updating `PINS`. Changes to research files cannot add executable destinations or permissions.
4. Check for a reviewed free path before any account-dependent research. If a process requires an ID, account creation, government identifier, purchase, legal assertion, sensitive verification or user agreement, keep it outside the engine. Never store proof documents, authentication codes or verification answers.

## Develop and validate offline

The [fixture recipes](../../app/workflows/recipes.py) accept only synthetic brands with reserved test destinations. Use the existing fictional sites to exercise features before adding another. A new fixture should be independent of catalog entries and use synthetic values. Do not add an arbitrary URL option, executable expressions, remote plugin installation, arbitrary headers or network access to these recipes.

| Module | Responsibility and expected checks |
| --- | --- |
| [assisted.py](../../app/workflows/assisted.py) and [discovery.py](../../app/discovery.py) | Describe real handoffs, required checks, region, known references and evidence limits. Keep the web request budget at zero. Test temporal variants, conflicting rows, changed controls, owner-only evidence and separated rounds. Add dated sources to the [provider matrix](assisted-coverage.md). |
| [recipes.py](../../app/workflows/recipes.py) | Declare exact channel, controller, disclosure fields, reviewed terms, version, human steps, deadline, cooldown, retry limits, verification interval and success criteria. Group brands explicitly. Any material change requires invalidation of prior approval. |
| [directory.py](../../app/workflows/directory.py) | Implement a deterministic, isolated synthetic source with explicit positive and empty states. Review parsing separately from case state. A failed parse, incomplete search, redirect, authentication wall or error page cannot count as absence. |
| [browser.py](../../app/workflows/browser.py) | Limit form exercises to the offline harness. Assert exact request method, origin, fields, challenge behavior and expected receipt. Block all other requests. Mask fields before capturing evidence. |
| [matching.py](../../app/matching.py) | Give the matcher only authorized fields. Include same-name strangers, conflicting data, shared contacts, historic identifiers and duplicates. Ambiguity must stop before approval. |
| [cases.py](../../app/cases.py), [removal.py](../../app/workflows/removal.py) | Verify subject scope, field-level grants, explicit preview, controller scope, authorization expiry, version, destination, restrictions, cooldown and idempotency at the point of use. Test changed conditions between review and execution. |
| [store.py](../../app/workflows/store.py) | Keep evidence encrypted, isolate each subject and record separate observation, request, reply, verification and health changes. Check retention, interrupted transactions and recovery. |

Run the focused suite and the full project suite. Verify every added recipe's current version, exact preview, refusal cases, repeated checks and relisting. Include a changed form, compromised recipient, payment request, expired confirmation, deceptive 200 response, stale session and inaccessible original URL. Capture no raw screenshots or live responses.

```sh
python -m pytest -q tests/test_registry.py tests/test_discovery.py tests/test_export_discovery.py tests/test_matching.py tests/test_cases.py tests/test_workflow_browser.py
python -m pytest -q
```

After building the web application and starting a disposable loopback demo, run `python web/tests/listing_import.py http://127.0.0.1:3100` with its actual port. The test checks file-specific consent, a matching CSV, an empty JSON-LD file, one open review, desktop and mobile accessibility and absence of browser requests outside the demo.

## What a production route would still need

* Document the operator's permission for the precise access method, including any API restrictions, third-party hosts and published rate limits. Absent evidence means manual review. Do not bypass challenges, authentication, fees or provider restrictions.
* Introduce versioned, reviewed application code and a narrowly scoped transport. Never use a catalog URL, local CSV, email link or model output as an allowlist. Bind the current agreement, expected form, method, jurisdiction, required fields, confirmation method, action and permitted origin to a reviewed revision. Suspend on any material change.
* Run the browser in an expendable, isolated worker with scoped task data only. Deny database access, unrelated profiles, host mounts, Docker sockets and direct networking. Require an independently tested egress proxy that checks exact HTTPS destinations, DNS answers at connect time, redirects and subresources. Block private, local, reserved and metadata targets. Use a separate, narrowly scoped sender for mail.
* Recheck global, subject and broker stops immediately before any irreversible operation. Write a durable intent tied to the subject, controller, action and target scope first. Require provider idempotency or explicit reconciliation of an uncertain result before retrying. Never equate a scheduled check with authorization to send.
* Check all previous listing URLs plus a fresh permitted search on separated occasions. Use realistic production intervals and respect rate limits. Preserve earlier valid results on failure. Verify related products independently and retain the scope of any written confirmation.
* Commission in distinct stages with synthetic validation, authority review, explicit household approval and observed results. Preserve evidence labels and dates. Set a coverage flag only after the corresponding [criterion](coverage.md) has been demonstrated. No such production route ships today.

See [case semantics](../architecture/cases.md) and the [threat model](../security/threat-model.md).
