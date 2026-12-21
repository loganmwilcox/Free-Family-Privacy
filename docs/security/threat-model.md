# Household threat model

This is the pre-implementation security design for Phase 1. It specifies boundaries and abuse tests. A control below is a requirement, not evidence of delivery. Check the implementation ledger and tests before commissioning. Assume a motivated attacker, an untrustworthy upstream, a household member with their own valid account, a lost client device and an inadvertently overprivileged operator.

## Assets and trust boundaries

The highest-risk assets are the link between two adults, legal and historical identifiers, time and place data, case history, verification evidence, credentials and authorization to send a request. An incorrect submission can disclose an address, suppress a different person's record or establish a new link between identities. The safest failure is to stop and ask the affected adult.

1. Only the trusted host and operator can provision accounts, mount keys, restore a database or install code. They can ultimately recover plaintext. OS compromise, compelled access, malware on an unlocked client and physical coercion exceed application isolation. Use separate installations for mutually distrustful operators.
2. Adult browser to application crosses a network and session boundary. Require private access, end-to-end TLS or a trusted TLS terminator and loopback-only backend. Treat form fields, route identifiers and uploaded bytes as attacker-controlled. A session authorizes one actor. Each read and mutation independently resolves the target owner.
3. API and scheduler are trusted with scoped decryption. SQL, dumps, audit logs, job arguments and backups have distinct exposure risks. Keep raw keys outside the database. Encrypt vault data, evidence and inbound content before persistence. Data encryption does not conceal row volume, timing, relationships or every status from a database reader.
4. Treat workflow definitions, directory contacts, email, websites, documents and model output as adversarial. None may grant permissions. Browser jobs receive a single short-lived assignment and allowlisted fields. Keep them off the application network, without a database connection, host mounts, cloud credentials or Docker socket. Synthetic fixtures can run without public network access.
5. Real outbound automation crosses an irreversible disclosure boundary. Keep disabled until the specific adapter has been reviewed, tested and commissioned with destination confinement. Do not use personal data for development or demonstration.

## Abuse cases and required defenses

| Threat and impact | Design response | Check before release |
| --- | --- | --- |
| Password guessing, session theft or replay | Memory-hard salted password hashes, throttling, one-time TOTP with replay checks, server-side revocation, random opaque tokens, secure HttpOnly SameSite cookies, session expiry | Invalid credentials look alike. Stale sessions, repeated codes and logged-out cookies fail. |
| CSRF, DNS rebinding, XSS, hostile uploads | Same-origin request checks, anti-CSRF proof, trusted hosts, restrictive CSP, bounded body sizes, text rendering, no inline broker HTML or active documents, no credentialed cross-origin API | Reject missing or forged proofs. Render hostile cells inertly. Avoid response caching. |
| Another adult changes an owner ID, delegates to themselves or reads exports | Default deny, enforce owner predicates on all queries including jobs, reports, imports and exports, separate admin and subject authority, explicit revocable scopes. Never derive rights from shared identifiers. | Test cross-owner reads and mutations before, during and after delegation. Recheck authority at execution. |
| Family member withdraws consent during a run | Pause immediately, invalidate pending approvals on scope changes, re-evaluate consent, suspension, field policy, broker version and global stop at the point of use | Queue then revoke before dispatch. Treat any already transmitted request as irreversible. |
| Wrong-person match, stale evidence, repeated submission | Independent signals, reject conflicts, human review, stable idempotency keys, preserve uncertainty across crashes, separate broker statements from observations | Same-name and shared-address cases, replay, recovery and failure during verification never imply deletion. |
| Malicious site, SSRF, unexpected redirects or compromised worker | Only reviewed HTTPS origins, paths and methods. Reject credentials, port changes, IP literals, private, loopback, link-local, reserved and metadata targets. Revalidate redirects and DNS at connection time through a restricted egress gateway. No arbitrary fetches. | Block redirects, rebinding and subresource escape. Keep network off where enforcement is unavailable. |
| Spoofed email, hostile attachment, prompt injection | Pin expected case, recipient, sender and domains. Require authenticated delivery evidence before trust. Never execute instructions, open attachments, follow arbitrary links or auto-expand fields. Validate model outputs as suggestions. | Spoofed, unexpected, expired and ambiguous responses stay isolated. Model outage preserves deterministic behavior. |
| Supply chain or definition compromise | Pin and review dependencies, inspect licenses, separate datasets, validate schemas, quarantine contacts, disallow executable plugins, invalidate approvals on material changes | Unknown step, changed endpoint, broadened field list or changed terms require review. |
| Database theft, swapped ciphertext or backup loss | Authenticated encryption with owner and purpose binding, independent backup encryption and restricted secret files. Keep separate offline key recovery material and rehearse restore | Ciphertext substitution and wrong key fail closed. Check a restored copy offline before reenabling workers. |
| Logging, evidence or diagnostics leak | Avoid request bodies, query secrets, URLs with identifiers, exception payloads, raw browser screenshots and traces. Minimize before encryption. Bound access, retention and export. | Inspect API errors, logs, bundles, snapshots, browser storage and development fixtures for disclosure. |
| Denial of service or restricted broker | Bound requests, login hashing, document parsing, concurrency, retries and storage. Stop on access challenges. Maintain a global emergency stop and per-subject and per-broker pause. | No bypasses or repeated sending. Confirm last valid observation survives parse and transport failure. |

## Mandatory household enrollment

Treat a valid household password before MFA enrollment as a restricted session. Permit only the minimal session response, logout, password change, enrollment and emergency stop. Block resume, browsing, imports, access to existing records and all processing actions. Household users cannot turn off MFA through the API. A stopped installation's trusted operator can reset access, revoke sessions and require fresh enrollment. Protect first sign-in and any recovery handoff against password interception. The synthetic demonstration remains isolated and exempt from this enrollment requirement.

## Optional mailbox boundary

Treat read-only mailbox access as a sensitive external dependency. The mailbox operator can observe the account, alias and search window. Use one dedicated, narrowly scoped account per adult where possible. Authorize polling only for operator-configured public TLS hosts, distinct aliases and active cases with reviewed senders. Resolve each destination once and reject nonpublic addresses. Retrieve minimal headers first, require the exact adult alias and an unambiguous active thread, and recheck consent, pauses and case status at ingestion. Bound message and batch sizes. Keep message bytes transient. Email classification provides a review task only. A forged From or Date field can create a misleading review item even when it resembles a real reply. Manual provider verification remains necessary.

## Autopilot mail boundary

Autopilot is the one component that discloses household data to third parties. It ships switched off. `FP_EMAIL=true` makes it available. Each adult must then connect a mailbox and approve an exact letter, field list and recipient group.

| Risk | Control | Residual |
| --- | --- | --- |
| Mail reaches the wrong party | Recipients come only from the checksummed route book in the release. The first group uses the contact a broker filed with the California regulator. Directory contacts must be role mailboxes on the broker's own domain. They are separate, labeled groups that an adult can untick. European brokers are off by default. No recipient is accepted from the browser, an import, a reply or a model. | A filed contact can be outdated or misfiled, and a directory contact more so. Some brokers learn an address they did not have. |
| Approval drifts from what is sent | The grant holds a digest of the letter version, chosen fields and their values. Editing any of them stops sending until a new approval. New routes in a release are held unless the adult opted in to them. | An operator who changes the code can change behavior. |
| Consent is withdrawn mid-run | Emergency stop, profile pause, broker pause, consent and grant are checked in the transaction that claims each message. | A message already handed to the mail provider cannot be recalled. |
| Duplicate or uncertain delivery | Intent is committed before connecting. Failure before message data is sent is retried. Any failure after that point is recorded as uncertain and never resent in that cycle. One request per adult, mailbox and cycle, enforced by a unique constraint. | A broker may receive nothing and the household sees "uncertain". |
| Hostile reply | Replies correlate only through a random reference that was sent to one recipient. Text is reduced to a category in memory. No markup is rendered, link followed, attachment opened, or field disclosed in response. | A recipient can lie. "Broker reported done" is a claim, never verified removal. |
| Mailbox credential theft | App password sealed with the vault key, bound to the profile, never returned by the API. The API and scheduler have no internet route. Only the courier container does. | The courier process holds the vault key and has general egress. Destinations are confined in code to public addresses on ports 465, 587 and 993, not by a network proxy. |
| Mailbox contents | The courier reads headers of mail that arrives after connection to find replies, in memory. It fetches a body only when a known reference matches, or for a bounce notice. Nothing else is stored. | An app password normally grants the whole mailbox. Use a dedicated address. |

## Loopback household mode

`http://localhost` and `http://127.0.0.1` are accepted for household use because the gateway publishes only on loopback. Every other origin must be HTTPS. Another account or malware on the same computer is outside this boundary.

## Incident procedure

Isolate the host and stop workers and outbound mail first. Revoke sessions and outstanding delegations. Record affected time ranges, owner IDs and action IDs in restricted incident notes. Preserve minimal evidence separately. Assume any key available to a compromised process is exposed. Rebuild from reviewed sources, rotate affected secrets, re-encrypt recoverable data offline and restore a known-good backup with external access still disabled. Reconcile uncertain submissions manually. Notify each affected adult and assess any applicable notification duties. Restored authorization may be stale. Reconfirm consent, stops, destinations and pending work before resuming operations.

Revisit this model before adding external dispatch, browser networking, document rendering, new AI providers, new delegation permissions or a network-facing deployment.
