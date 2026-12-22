# Cases, workflows and verification

A case belongs to one adult and one broker. The unique pair contains a set of listing URLs. Multiple URLs can require separate checks, while duplicate rows with the same URL do not multiply submissions. Manual observations, imported claims and simulated tests have distinct origins and privileges.

## What the household can do now

For a cataloged broker, **Record a finding** accepts a name or a listing URL plus optional details. A submitted URL must use HTTPS on a cataloged domain or its www variant, with no credentials, query, fragment or port. It stays local. A missing domain can be handled with a name and corroborating identifiers. Conflicting identities are rejected. A URL alone enters review. The case stores the source URL, matched signal labels and score. The application discards raw candidate names, emails, phones and addresses after comparison.

An adult can mark a finding as a false positive, report a missed finding, and record an outside submission or written broker confirmation for a strong match. This last step leaves the public observation unchanged. A 30-day manual follow-up is a scheduling convenience. Check the separate rights tracker for applicable legal deadlines.

**Visibility reports** retain the latest owner observation for each of seven surfaces and a history of previous reports. Record the result and its origin using the case form. For example, a public listing may be gone while the subscriber surface requires payment and internal processing remains unknown. Use the payment-required result and stop. These reports never drive discovery, an approval, a broker response, a new request or a verified outcome.

| Surface | Interpret the observation narrowly |
| --- | --- |
| Public | Publicly visible listing at the time of a check |
| Free authenticated | What the adult could view using a permitted free account |
| Privacy portal | What the controller's request portal showed |
| Subscriber | Visibility in paid products can remain unknown |
| Internal processing | A controller's statement may be the only available evidence |
| Sale and sharing | Restrictions can differ from deletion or public suppression |
| Search cache | Search results can lag changes at the source |

**No real broker is contacted by this engine.** The code issues no production requests and performs no real browser or mailbox confirmations. The browser adapter is a development tool. Production scope requires individually reviewed interfaces and legal, destination and consent controls.

## Matching decisions

Only fields with discovery consent participate. Unicode normalization, whitespace and case folding, common phone punctuation and numbers with a US country prefix are supported. Full aliases and previous full names can provide a direct name match. Inferred names from a former surname and approximate names are review hints only. Source years constrain the periods of applicable identifiers. A conflicting recognized identifier vetoes the match. Ambiguous, contradictory or malformed rows cannot establish absence.

A strong match requires an exact complete name with an email plus a phone, address or birth year, or a phone plus a birth year. A shared home and phone together cannot establish a match. Dated details must overlap. If the listing shows a birth year that your details cannot check, only an email match is strong enough, because relatives often share a name, address and landline. A name and shared address alone fail this test. City and state aid review without counting as independent authorization evidence. Scores sort results and have no calibrated probability meaning. The matcher cannot determine who exclusively controls a household contact. For that reason strong matches still require a separate approval, and real-world automation remains unavailable.

## Common operation lifecycle

The authenticated adult and profile policy govern every method. A catalog reference, imported lead, delegate or agent can never supply permission. Work for one product progresses through selection, scope checks, assignment, execution, an evidence-specific outcome and the next due check. Owner work uses the task ID, broker and case reference. Manual research and custom targets need no external execution lease. The server serializes mutations and keeps a single open key per operation.

| Execution | Durable authority and claim | Outcome and next action |
| --- | --- | --- |
| Scheduled discovery, monitoring and verification | Profile, approved fields and per-product schedule. A job ID, expiring lease and domain lock fence retries | Record a separate observation or queue one owner check. Preserve earlier evidence on failure |
| Native fixture removal | Reviewed case generation, controller scope and approval token | One receipt per controller and generation. Confirmation starts separate verification |
| Mail | Signed-off letter, mailbox revision, destination scope and outreach ID per cycle. Commit sending intent before SMTP | Recheck before DATA. Preserve uncertain delivery across cycles. Replies requiring action use the shared task queue |
| Agent, extension and direct browser | A browser work row extends one existing task. The sealed grant binds the session, methods, scope, allowed fields, case revision, limits and expiry | Queue, lease, optional approval wait, admission and reported result. A lost admission becomes uncertain. Hold overlapping mail and require explicit reconciliation |
| Manual and restricted workflows | The owner records a claim, reviews a private target or follows a deadline. No remote access implied | One active review key and a dated next action. A manual closure creates no verified observation |

The courier and scheduler keep their own transactional claims. Copying those claims into another writable queue would give a retry two sources of authority. Shared delivery checks run before queuing, claiming and admitting mail and before releasing manual form details. Browser work cannot be completed through a generic task endpoint. A scheduled reminder cannot resolve it. Indeterminate delivery always takes precedence over retry. See [browser protocol and recovery](../operations/browser-tasks.md).

## Model and integrity

| Table | Data | Guard |
| --- | --- | --- |
| cases | Five queryable status dimensions, timestamps and encrypted state | Unique adult and broker, row locking, revision check, encrypted copy of dimensions |
| case_evidence | Timestamped observations, signals, approved scope, before and after URLs, receipt and method | Context-bound authenticated encryption for each event with a per-case sequence |
| case_submissions | Opaque receipt, adult, controller, generation, time, confirmation flag | Unique adult, controller and generation |
| fixture_listings | Synthetic public visibility and listing generation | Separate fixture state tied to case deletion |

The five dimensions answer different questions. Exposure describes the last valid observation. Workflow progress describes what was attempted. Broker response records a reported outcome. Verification describes the evidence quality. Integration health describes whether data could be read reliably. Thus a broken integration can coexist with a historical verified absence. Inspect the last valid time, latest event and health together. An earlier public absence makes no claim about the current state of a broken integration.

The case and each event use separate authenticated encryption contexts bound to profile, broker and case. Swapping evidence rows, times or ciphertext fails authentication. Fundamental metadata, including broker association, statuses and timing, remains visible to a database reader. This is not a tamper-proof audit log against an operator able to restore an earlier entire database or control the running application. The API checks ownership and installation stops. A delegated summary omits URLs, signals, reports, disclosure payloads, approval tokens and mutation actions.

Retention deletes expired evidence and per-surface claims. Old case state loses sensitive details and pending permissions when the last valid observation is outside the configured retention period. Active monitoring may keep updated URL references. A dispute removes active listing details and stops rescans. Historical encrypted events, including prior URLs, survive until retention or profile deletion. The opaque submission ledger remains for deduplication until profile deletion. Existing backups follow separate retention.

## Controlled test workflows

Sixteen fictional broker IDs exist exclusively in the isolated demo. Ten permit simulated suppression, with nine distinct controllers. The remaining six exercise matching and coverage limits. All destinations use the reserved .test namespace. Every step stays inside an application transaction.

| Fictional sites | Behavior |
| --- | --- |
| Atlas, Grove, Harbor, Isle, Juniper | Public lookup, disclosure preview, simulated form, explicit confirmation and verification |
| Beacon | Simulated email recipient and written confirmation |
| Cove and Drift | Explicit shared controller scope, one request, separate verification for each brand |
| Elm and Field | Multiple listings and duplicate rows respectively |
| Kite and Orbit | Name only and wrong identity respectively |
| Lumen, North and Pioneer | Human challenge, payment and account restrictions |
| Maple | Healthy search without a listing |

The reviewer inspects the limited disclosure, exact destination, affected brands and workflow version. Individual fixture requests need a current email and listing URL. The shared mechanism needs just the email with grants covering both brands. No controller grouping is inferred from names. The application binds each approval to a nonce for each brand, the identity policy version, directory generation and reviewed workflow revision. Discovery, policy, target, match and expiry are rechecked before a simulated write or confirmation. A changed definition or form suspends the request. A real transport would need independent idempotency support or a durable reconciliation step for a crash after an uncertain write. The local transactional test cannot establish that property for a remote service.

~~~mermaid
sequenceDiagram
    participant Owner
    participant Cases
    participant Site as Synthetic directory
    Cases->>Site: Fresh search
    Site-->>Cases: Listing
    Cases->>Owner: Match evidence and exact proposed disclosure
    Owner->>Cases: Approve once or allow recurring remediation
    Cases->>Site: Recheck and submit one simulated request
    Owner->>Cases: Explicitly confirm
    Cases->>Site: Suppress test listing
    loop Two separate occasions
        Cases->>Site: Check every original URL and a fresh search
        Site-->>Cases: Explicit empty results
    end
    Cases->>Owner: Verified public absence on this fixture
    Site-->>Cases: Matching listing at a new URL
    Cases->>Owner: Reopen case and show new evidence
~~~

A positive search for a previously verified case reopens it. Automatic resubmission requires a still-valid per-workflow recurring grant, the global recurring control, a fresh multi-signal match, current field permissions, controller cooldown and a new fixture generation. A scheduled check alone never sends another request. Revoking approval is possible even while processing is paused. It cannot retract a prior submission.

Strong verification in the laboratory requires a prior matched listing, suppression confirmation, explicit empty results at all original URLs and an independent fresh search at **two distinct times**. The fixture gap and cooldown are one second to make tests practical. Never use these accelerated intervals with a real service. A redirect, failed parser, error page with HTTP 200, account boundary, CAPTCHA, policy change or conflicting row cannot promote verification. Neither an empty initial search nor a confirmation alone qualifies.

## Running the checks

Run from the repository root with development dependencies and Chromium installed.

~~~sh
python -m pytest -q tests/test_matching.py tests/test_cases.py tests/test_workflow_browser.py
~~~

The browser test runs a synthetic form in an offline Playwright context with all requests intercepted and no site JavaScript, service workers or downloads. It validates the exact body and endpoint and compares masked screenshot bytes under two different test addresses. The image stays in memory. The production service has no deployed browser worker or page screenshot capture. Any future live adapter needs a separate sandbox with no shared application secrets, host mounts or unrestricted networking and a reviewed egress gateway.

The synthetic directory and its checks are suitable for regression tests. They provide zero evidence of a real route being open, an actual listing being removed, subscriber invisibility or equivalence to a paid subscription.

## Private custom targets

In **Brokers → Custom targets**, the owner can track a search result, directory, public document, filing or another public page outside the broker list. Supply the publisher or search provider, a direct HTTPS page and a request type. For search results, enter the source page and provider separately. Distinct providers may reference the same page. Query strings, fragments, ports, credentials, IP literals and local names are rejected. Check the path yourself for tokens or unnecessary identifiers before storing it.

The application renders an inert reference as text. It does not resolve a hostname, download a PDF, contact a provider or perform a search. The voluntary inquiry draft excludes identity and URL details. Requests for access, correction, deletion, suppression, redaction or deindexing all require external human review. Public records may have special limits. Search deindexing leaves source documents intact.

Only the owner sees the custom list. The encrypted `custom_targets` payload binds the label, URL, request type, history and latest reminder to the owner profile, target ID and update time. Opaque task IDs link to private review reminders in Action Center. Closing a reminder leaves the tracked request unchanged. Recording a new status replaces its active reminder. Suggested intervals are seven days after intake or denial, thirty days following reported submission or claimed suppression and fourteen days after acknowledgement. These operational reminders confer no legal entitlement.

Owners can close or reopen tracking and delete a reference even when processing is stopped. Expiry is based on the last target update and the profile retention period. Erasing a target removes its private history and linked reminders from the active database. Existing backups and opaque audit codes follow separate retention. Limits are 500 targets per adult and 128 status entries per target. Tracking does not add a public broker, create an observed exposure or increment verified removals.

Run `python -m pytest -q tests/test_targets.py` for authorization, reminder behavior, erasure, link restrictions, non-disclosure and duplicate checks.
