# Developing a broker adapter safely

The current runtime supports inert catalog records, owner-entered observations and controlled synthetic workflows. There is no external adapter loader or production browser worker. Keep that boundary intact until an external transport and its isolation have passed independent review.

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
python -m pytest -q tests/test_registry.py tests/test_discovery.py tests/test_matching.py tests/test_cases.py tests/test_workflow_browser.py
python -m pytest -q
```

## What a production route would still need

* Document the operator's permission for the precise access method, including any API restrictions, third-party hosts and published rate limits. Absent evidence means manual review. Do not bypass challenges, authentication, fees or provider restrictions.
* Introduce versioned, reviewed application code and a narrowly scoped transport. Never use a catalog URL, local CSV, email link or model output as an allowlist. Bind the current agreement, expected form, method, jurisdiction, required fields, confirmation method, action and permitted origin to a reviewed revision. Suspend on any material change.
* Run the browser in an expendable, isolated worker with scoped task data only. Deny database access, unrelated profiles, host mounts, Docker sockets and direct networking. Require an independently tested egress proxy that checks exact HTTPS destinations, DNS answers at connect time, redirects and subresources. Block private, local, reserved and metadata targets. Use a separate, narrowly scoped sender for mail.
* Recheck global, subject and broker stops immediately before any irreversible operation. Write a durable intent tied to the subject, controller, action and target scope first. Require provider idempotency or explicit reconciliation of an uncertain result before retrying. Never equate a scheduled check with authorization to send.
* Check all previous listing URLs plus a fresh permitted search on separated occasions. Use realistic production intervals and respect rate limits. Preserve earlier valid results on failure. Verify related products independently and retain the scope of any written confirmation.
* Commission in distinct stages with synthetic validation, authority review, explicit household approval and observed results. Preserve evidence labels and dates. Set a coverage flag only after the corresponding [criterion](coverage.md) has been demonstrated. No such production route ships today.

See [case semantics](../architecture/cases.md) and the [threat model](../security/threat-model.md).
