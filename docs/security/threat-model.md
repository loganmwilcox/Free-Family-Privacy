# Household threat model

## Wave 3 boundaries agreed before implementation

For optional Outlook.com use a trusted operator's public client ID and only
Microsoft's consumer device authorization endpoint. Only the courier may
request or refresh a token. The account owner sees a short-lived pairing code
on the authenticated setup page, never a bearer or a provider-supplied link.
Ask for IMAP, SMTP and offline access only. Require TLS and successful mailbox
authentication with the approved address before enabling work. Bind renewal to
the unchanged connection, address and client. Drop access and refresh tokens
on disconnect. Exclude credentials from new logical backups. Never route
Proton Bridge through a broad private-address exception.

A signed-in adult can request a paced public inspection of an exact shipped
manifest. Show all destinations and disclose network address visibility. The
default is one read-only pass. Weekly repeats require separate opt-in, expire
within a year and cannot widen their URL set on upgrade. Queue in the database,
serialize starts, bound the lease and ignore late results. Respect stops and
profile policy. Persist only sealed fixed observations and contract revisions.
Exclude inspection authority from backup. Never follow redirects or install
a remote rule. Distinguish relay, DNS, public-address policy, TLS, HTTP and
renderer failures. Only a recent matching contract can offer a guided pilot.

Each actual write needs an explicit listing, product, current identity, digest,
fresh password and MFA on the adult's installation. One review may cover a
bounded list of such exact decisions. Local execution only. A repeated record
ID, including a differently encoded URL, cannot create another authority.
Keep separate attempt, stop, interaction and hold for each distinct record.
Broader or ambiguous operations still conflict. An owner-reported receipt
cannot establish absence. Fingerprint site tokens before releasing fields,
compare again before admission and enforce approved script dependencies.

Only a new, explicitly approved monitor revision may follow a change of URL.
Require prior verified absence, continued explicit absence at the old address,
unique name, city and state on fresh discovery, separate positive observation
at the new address and an identical match again before a new write. Keep the
previous evidence. Additional approved names can veto absence. They cannot
alone trigger a write. Preserve holds through uncertainty and recovery.

Private mail must not associate mixed recipients with a grant or pass their
content to AI. Treat delivery, authenticated provider evidence and broker
claims separately. Never use an untrusted header as a receiving provider
verdict. No provider credential in browser-worker or inspection state.

This is the security design. It specifies boundaries and abuse tests. A control below is a requirement, not evidence of delivery. Check the [implementation ledger](../implementation-ledger.md) and [qualification report](../release-qualification.md) before commissioning. Assume a motivated attacker, an untrustworthy upstream, a household member with their own valid account, a lost client device and an inadvertently overprivileged operator.

## Wave 2 boundaries (before implementation)

An owner pilot may authorize a single request even when the response and
email contract are unknown. It must never qualify as a completed recipe.
Bind one exact product URL to the adult's full name, city and state and an
explicit listing check. Keep listing query data inside this sealed visit,
outside general profile details, delegation, model and extension packets.
Require a local browser, a reviewed form, bound site tokens, exact write
and current stops. A dispatch without a reviewed receipt needs reconciliation.
An anonymous inspection gets one fixed public document, no data, scripts,
followed redirects or write authority. Return fixed differences only.

Standing verification needs its own explicit recipe scope. Fetch the pinned
original and repeat the approved search in fresh contexts. Demand positive
identity evidence before deriving a listing within an approved product prefix.
Only a unique exact full name with city and state can bind that URL. The
dispatcher validates the URL grammar, saves it separately from approved
identity fields, and refuses substitutions during this grant. Require
page health and explicit absence on both surfaces in two separated rounds.
Never convert a search miss, partial result, outage or model opinion to
absence. Keep prior dispatch holds during checks and after interruption.
Revalidate the listing and corroborating identity before every new episode.
Treat one-use removal codes like bearer links. Require an exact removal-only
template and authenticated sender, one pending visit, a bound listing, a
fixed continuation form and no other purpose. Never pass secrets to clients,
logs or backups. Owner actions count only when accepted on the live attempt.
An authenticated owner may report a matching broker receipt against the
exact outstanding attempt. Close only its reminder, destroy any remaining
session and retain the cross-channel hold, including after restore. Such a
report grants no retry, confirmation, qualification or absence evidence.
Keep spent code fingerprints keyed, separate from bearer links. Stagger
browser starts per broker without serializing unrelated adult work.

## Adult invitations, guided checklists and California DROP

An invitation is a bearer secret. Only an enrolled household administrator with
a fresh password and authenticator check can issue one. Give it to one intended
adult privately. Store only its digest, expire it after 24 hours and make
revocation compete atomically with redemption. Rate-limit public endpoints at
the gateway. Bind a short-lived authenticator setup to the invitation and handle.
Create the non-admin account and independent, unauthorized vault only with a
valid code. Never put a token in a link, log, backup or browser storage. Someone
who steals an unused invitation can create an account, but gets no access to
other profiles.

An adult can separately grant another enrolled adult permission to see and
update their guided opt-out checklist for up to one year. Require fresh
password and MFA, record both parties and show the scope. Keep this out of
ordinary profile visibility, case summaries, vaults, official filings, mail,
browser approvals and dependent records. Check the exact grant, consent and
stops each time. Serialize changes with revocation. A private stop code can
only revoke its own grant without login. Keep its digest only. A manager can
misreport progress. A tick cannot cause dispatch or prove removal. Drop grants
and invitations on recovery. Withdrawn consent ends outgoing checklist grants.
A temporary pause freezes them. Never infer permission from administrator status.

Installation checks must print fixed messages only. Read service status and
file permissions on the host. Keep the Docker socket and backup key outside
the API. Never disclose file paths, account counts, logs, exceptions or
secret values. Host time synchronization and backup integrity require
independent verification.

Treat a DROP filing as an owner's statement. Seal its date and optional
reference for that profile. Task timing can reveal an approximate filing date.
Never query California or infer a filing from an address or a checklist tick.
The two calendar reminders provide review prompts only. Excluding registered
contacts requires an explicit California recurring plan. Bind that choice and
filing revision to the preview and recheck them at dispatch, including new
contacts, reminders and fallback mail. Losing a filing must never widen a
previous approval. Separate owner-approved web work remains independent.

### Delegated delivery

An enrolled adult may authorize one other enrolled adult to activate an
exact pilot or recurring plan. This is independent of checklist access.
Both parties use fresh MFA. The owner chooses the agent's public name,
recipients, existing personal mailbox, shared fields, jurisdiction, timing
and any DROP exclusion. The manager can see that preview and sign off once.
Do not disclose credentials, other identifiers, inbox contents or unrelated
requests. Never let a manager substitute their own address or append contacts.
Offer a printable statement of the permission. It cannot establish identity,
legal sufficiency or provider acceptance.

Bind the named parties, policy, grant ID, date, selected scope and letter
revision into approval. Preserve per-profile references, holds and routing.
An agent letter must identify the representative, avoid personal attestations
by them and use the owner's jurisdiction. Only separately reviewed recipe
revisions allowing representatives may run under a mandate. Check active
consent, stops, expiry and the exact grant again before SMTP DATA and each
browser step. Revocation must disable the linked approval and stop only its
own visits. Preserve uncertain deliveries. Already transmitted data cannot
be recalled. Delete authority on recovery, reset or withdrawal. Never make
a checklist, administrator role or dependent record confer sending power.
Redact the representative's name before a model sees a reply, including
after revocation. They are another adult and have not opted in.

### Shared inboxes

A shared inbox exposes mail to everyone with access to it. Each adult must
choose a distinct plus address and opt in separately. Only derive the login
by removing that address's plus suffix. Never take an arbitrary alternate
sender. Reject mixed private and shared use of the same login. Require
both the exact recipient and one known per-person reference on the header
and before parsing a body. Do not infer a match by sender domain, run web
confirmations or forward uncorrelated text to a model. Keep credentials and
authorization separate for each profile. Providers may reject or rewrite
aliases. Set Reply-To to the alias. Treat missing references as unmatched.

### Release images

Routine refreshes build a single committed tree with read-only repository
permissions. Pair each unsigned archive with its own installer checksums
and revision. Never publish registry tags or use signing credentials for a
routine refresh. Users must trust the repository and originating workflow.

Build the application, isolated renderer and relay from an allowlisted build
context. Keep credentials, household data and build trust roots outside the
resulting images. Publish only through a trusted versioned release workflow,
using immutable multi-platform indexes, signed build provenance and software
bills of materials. Pin all three indexes as a unit and reject stale, partial
or untrusted selections before starting migration. Never commit archive
checksums, because later source would accept an older image. Verify with a
digest-pinned Cosign container when the host has none. Publish a release page
only after all three images are anonymously readable, from a separate job
holding the only repository write permission. Keep rollback and source
builds available. Never give the renderer network access or mount the Docker
socket into the application.

### Guardian drafts

A parent or legal guardian can prepare a local template for a minor only after
the existing corroboration and eligibility review and a separate confirmation
that the exact public listing is still visible. Recheck authority, retention,
the most recent observation on that site, provider restrictions and stops.
Never insert an alias, identifier or URL. Keep private tracking times inside
the dependent envelope. Neither a draft nor a guardian's report of sending
is a dispatch instruction, a case, proof of receipt or proof of removal.

## Standing opt-outs and qualification

A directory entry establishes a potential contact only. A fallback needs
independent evidence for the same operation in the reviewed recipe and an
approved letter. Require the requested primary product and no product outside
the approved and current group. Pin the mailbox, filings, products and letter
version. Repeat these checks on stored plans and recheck the original web
authority at courier claim and before DATA. Never send after web admission,
on a changed destination or on a revoked grant. A partial or shared response
cannot settle other listings. A reply cannot authorize another channel.

Treat a removal email that opens a form as a separate effect. Bind its one-use
navigation, approved listing, fields, exact POST and positive receipt to the
same unexpired request and mailbox. Reject sign-in and recovery mail, ambiguous
or delayed links and changed UID validity. Commit intent before each write.
A lost response holds the case. Keep browser state and bearer links inside
the original grant and out of backups, logs and model messages. A fixture can
exercise these paths without granting a release recipe any new authority.

Keep route comparisons read-only and offline. An observation, guide, candidate
mailbox or local replay cannot install a recipe or qualify a recipient. An
expired review or a local disable marker blocks both qualification and standing
work, including in-flight effects. Check the exact search method, destination
and outbound fields, and retain stable per-grant isolation when prioritizing
pending confirmations across adults. Never use shared group membership as
evidence that one product's result applies to another.

Read agreements with block boundaries intact, in both the page source and its
rendered layout. A blocked third-party beacon, frame or picture has disclosed
nothing and cannot decide an outcome. A blocked main navigation or a write to
an approved host outside the contract stops the visit. A fallback is active
only while a letter is actually queued. A disputed product claim stays disputed
through later replies. An exported packet carries only the fields its own steps
use. An absence needs the approved search. Launch every renderer without name
resolution or a proxy, because interception does not cover preconnects.

These rules supersede the historical worker limits below for versioned opt-out
recipes. The owner approves their own identity, exact fields, site and script
hosts, terms, cadence and any model or external browser disclosure. The grant
survives logout and restart for up to 365 days. Compare each site's snapshot
before use. Stop changed sites independently and check adult, broker and global
stops even during waits. Use a common lock and durable intent before a possible
send, including agent handoffs. A lost receipt or crash after admission requires
reconciliation. Relisting needs fresh positive evidence before another removal.

Public development reads are slow, anonymous and read-only. Never submit people
during development. Only the owner runs live qualification. Store only recipe
revision, fixed signal codes, step number and challenge outcome in shareable
results. Review security in every PR. A merged passing result enables that
revision for approving households. Local failures affect only that installation.
A stated preference against agents or automation has no effect on authority.
A refusal is a technical outcome. Changed agreements require a new review.

Treat the live browser as hostile. Keep it separate from the database and keys.
Allow JavaScript, cookies, subresources and redirects only inside a pinned HTTPS
host list. Scripts can read every field entered on their page. Name these hosts
in the approval. Release each value at its own step. Isolate persistent browser
state by adult and site, encrypted at rest. Never send SSNs, ID documents or
payment. Select only a unique full name corroborated by city and state, age or
a prior address. Present ambiguity privately on the same page. An agent may
suggest a record or control, never add a destination, field or grant.

Let browser checks finish normally. Optional challenge assistance uses ordinary
interaction on this page only, at most three attempts and only the challenge
itself. Never export the form, forge tokens, rotate proxies, spoof fingerprints
or engage solving services. A decline, login, phone call, SMS or unresolved
check goes to the authenticated owner on the live page. Limit frames and
inputs to that owner's live attempt. Do not log or back up frames or answers.
Keep other sites moving. A cloud browser sees the approved details and needs
its own explicit expiring disclosure. No passwords, keys or mailbox access.

Confirmation links are bearer secrets. Match one pending request, recipient,
time window and expected sender domain with trusted aligned DMARC or DKIM
evidence. Require the recipe HTTPS host and path and validate every redirect.
Keep exceptions encrypted for owner review. A confirmation proves neither
absence nor permanent deletion. Test replay, expired authority, hostile pages,
two adults, changed scope, ambiguous mail and crashes at the send boundary.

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
| Duplicate or uncertain delivery | Intent is committed before connecting. A failure before message data is accepted for transfer, including a refused DATA command or a failed permission check, is retried or reported as refused. Any failure after that point is recorded as uncertain and never resent in that cycle. One request per adult, mailbox and cycle, enforced by a unique constraint. | A broker may receive nothing and the household sees "uncertain". A restored backup does not know about letters sent after it was made. |
| Hostile reply | Replies correlate through a random reference sent to one recipient. When a ticketing system strips the reference, an inbox message may match by sender domain, but only if the adult's own mail provider recorded a DMARC pass or an aligned DKIM pass for that domain, the domain belongs to exactly one recent request, and the subject is about privacy. Spam is matched by reference only. A link is offered only when its host belongs to the contacted broker or a short list of privacy-portal vendors, and the host is shown before the click. HTML is stripped to bounded plain text, sealed in the encrypted outreach record, and never rendered as markup. Links are never auto-followed, attachments are never opened, and no field is disclosed in response. | A recipient can lie. A mail provider that lets forged Authentication-Results through weakens the domain match. A portal vendor's tenant can be hostile. "Broker reported done" is a claim, never verified removal. |
| Mailbox credential theft | App password sealed with the vault key, bound to the profile, never returned by the API. The API and scheduler have no internet route. Only the courier container does. | The courier process holds the vault key and has general egress. Destinations are confined in code to allowlisted mail, AI provider, and notification hosts, not yet by a separate network proxy. |
| Mailbox contents | The courier reads headers of mail that arrives after connection across `INBOX` and spam/junk folders (read-only) to find replies, in memory. It fetches a body only when a known reference, bounce notice, or active broker domain matches. Only a short plain-text summary and classification are stored, encrypted. | An app password normally grants the whole mailbox. Use a dedicated address. |

## Opt-in AI assistance boundary (v0.3.0)

AI assistance is optional and ships disabled by default. An adult may configure either a local model (Ollama or an OpenAI-compatible loopback endpoint) or Bring-Your-Own-Key (BYOK) cloud provider (Google Gemini, OpenAI, or Anthropic Claude).

| Risk | Control | Residual |
| --- | --- | --- |
| Household PII sent to a cloud AI provider | Cloud providers require an explicit per-adult risk acknowledgment before enabling. Only text already correlated to one of the adult's own requests may leave. Local scrubbing always runs first and replaces each known name part, address, phone and date, all links, emails, long numbers, dates and ZIP codes. Consent, stops and the saved AI setting are rechecked before every call. | Redaction is best effort. Nicknames, relatives' names, typos and indirect clues can get through. Use a local model if zero third-party text sharing is required. |
| Prompt injection in broker replies | Model responses are parsed as strict, bounded JSON schemas (`category`, short plain-text `summary`, `action_type`, optional `expires_hours`). A `portal_url` from a model is always discarded. Links come only from the deterministic check. A model cannot turn a local "needs you" or "declined" into a finished result. Model output can never add a recipient, disclose a field, send mail, follow a link, bypass consent/stops, or promote a claim to verified absence. | A crafted reply can still produce a misleading classification or summary; adults inspect the original email before acting. |
| API key theft or SSRF | API keys are sealed with the owner's encryption context (`ai:<profile_id>`) and never returned by the API. Cloud hosts are pinned in code (`generativelanguage.googleapis.com`, `api.openai.com`, `api.anthropic.com`) over TLS; local URLs are restricted to loopback/operator-configured hosts. Only `courier` performs outbound calls. | A compromised `courier` container can read configured keys. |
| Provider outage or cost overrun | Requests have short timeouts, bounded input/output lengths, and automatic fallback to deterministic local rules. | Cloud providers bill per API token under the user's own account. |

## Optional push notification boundary (v0.3.0)

An adult may optionally configure alerts (their own everyday email address, ntfy, Pushover, Discord/Slack webhook, or a custom HTTPS webhook) so urgent `Needs you` items (such as expiring confirmation links) surface promptly without opening the app.

* **Zero PII payload:** Notifications transmit only aggregate counts and generic status prompts (for example, `"1 broker reply needs your attention"`). Names, addresses, email contents, and broker identities are never included.
* **Everyday email:** Alerts go from the adult's connected mailbox to an email address already saved in that adult's encrypted profile. The API accepts only the identifier of a saved address, never free text. The wording is fixed and holds a count only. Removing or changing the address stops the alerts. A new address requires fresh selection and testing. Aggregate digests can reveal the timing and volume of activity. Quiet hours suppress routine alerts, with a separate opt-in for urgent confirmations. This channel cannot report that the mailbox itself is broken.
* **Destination validation:** Webhook URLs must be HTTPS (rejecting private/loopback/metadata IPs) and credentials/URLs are sealed at rest (`notify:<profile_id>`). All delivery runs inside `courier`.

## Browser helper boundary

Two extension actions have different authority. The offline helper accepts a
three-minute, single-email package for an exact page. It cannot see a later
stop. The approved visit instead needs the owner's signed-in dashboard tab,
CSRF proof, fresh approval and a rotating ticket. The extension pins the
entire recipe and requests only its HTTPS hosts. Session network rules
limit the target tab. A separate extension tab holds the ticket in memory.

The adult's own browser, extensions and browser history are outside the server
sandbox. A tab rule cannot isolate other tabs, existing workers or browser sync.
The browser can make its own requests. Its reported result cannot qualify a site
or establish removal. Close the tab and revoke access after an interrupted run.
Treat a crash after submission authority as uncertain.

The local recipe MCP connection consumes a one-use code over stdio. Keep agent
clients separate from the shell, Docker and pairing file. The local agent can
accept one predeclared field label on drift. Only the named challenge frame may
be sent. Site text confers no authority. A separate cloud code permits one packet
read and a bounded report. Disclosure creates a durable hold. The 15-minute
deadline stops further app access. It cannot recall copied details or force a
provider to discard them. Never include dashboard tokens, passwords or inbox
access in an external packet.

The local pairing wizard may check a still-unused local code without consuming
it or starting work. Return only readiness and the disclosure mode. Only a
matching unused local code can revoke through the wizard. After rotation use
the live client's stop tool or the owner's dashboard. Forgetting a file has
no server-side effect. Never accept cloud codes on the local readiness path
or print a credential, target, identity value or mailbox detail.

## Loopback household mode

`http://localhost` and `http://127.0.0.1` are accepted for household use because the gateway publishes only on loopback. Every other origin must be HTTPS. Another account or malware on the same computer is outside this boundary.

## Incident procedure

Isolate the host and stop workers and outbound mail first. Revoke sessions and outstanding delegations. Record affected time ranges, owner IDs and action IDs in restricted incident notes. Preserve minimal evidence separately. Assume any key available to a compromised process is exposed. Rebuild from reviewed sources, rotate affected secrets (including mailbox app passwords, AI API keys, and notification tokens), re-encrypt recoverable data offline and restore a known-good backup with external access still disabled. Reconcile uncertain submissions manually. Notify each affected adult and assess any applicable notification duties. Restored authorization may be stale. Reconfirm consent, stops, destinations and pending work before resuming operations.

Revisit this model before adding live browser networking, document rendering, new delegation permissions or a network-facing deployment.

## Privacy operations boundaries

* Discovery uses consented fields locally. A search plan is an owner-only preview, never a network grant. The owner controls all real searches. Neither an owner observation, an adapter description, a screenshot, nor any external payload can assert independent verification or authorize a request. Only trusted, separately qualified collectors could do that. The only such execution path in this release is the isolated demonstration. Failed or incomplete checks must preserve prior evidence and surface uncertainty.
* Store minimal matched evidence and operational history in owner-bound envelopes. Reject arbitrary markup, file formats, unapproved hosts and evidence for other profiles. Keep manual notes, original references and discovery plans out of delegated summaries, logs, reports and assistant output. Search delisting and source removal are distinct. Reports disclose counts to the authorized reader and may disclose activity patterns if exported.
* Recurring work uses the existing fenced job system. Recheck consent and stops at execution. A new candidate, a listing change or an unavailable site can create local review work only. Never feed results into the mail queue. Check the current grant, recipient, message scope, stops and mailbox again after committing send intent. A stop after final admission cannot recall an in-flight message.
* Treat local assistant clients as untrusted. Require an operator switch and revocable, short-lived owner authorization. Use standard input and output only, with no listening port or network tool. Return only fixed vocabulary, aggregate counts, opaque references and generic draft text. Never return imported content or allow mutations, approval or dispatch. Fail closed on revocation, stale policy, emergency stops and restore. Host administrators and clients holding an active bearer secret can see its permitted summaries.

### Enforcement and residual risks

* An authenticated owner may submit untrusted structured candidates, with at most 20 per check. The local matcher uses authorized fields only. Distinct contacts use opaque references that change with the underlying value. Only the vault and encrypted case retain the association. The original listing host must match a catalog domain. Form, policy and target strings are inert. Fixed help links can disclose the user's IP address and browser details when opened voluntarily. They carry no household identifiers.
* The browser decodes a pre-redacted, bounded PNG locally. The API accepts grayscale samples with exact dimensions and byte count and re-encodes on view. Evidence binds profile, broker, case, phase and time. A malicious or careless owner could upload identifying pixels. Encryption and metadata removal cannot correct a bad redaction. Daily retention prunes each listing and capture by observation time. Commission and restore convert older cumulative references using provable first appearances and remove unprovable copies. Private backups have their own expiry.
* Household totals use authenticated case state, current ownership and explicit grants. The UI rechecks while visible each minute and on return to the tab. Background checks cannot extend idle time. Already displayed counts, local screenshots and unencrypted downloads cannot be recalled. Each assistant grant binds the current owner, active MFA session, expiry and policy. Only a digest of the bearer secret is stored. The API container retains its ordinary database and vault privileges. Keep the operator and stdio bridge trusted. Treat every client message as hostile and never return free text from a broker or model.
* Autopilot binds a grant to the chosen fields, sender, terms, current mailbox routes, groups, filings and brand scope. Future contacts are opt-in. Unresolved delivery or review holds also apply to queued overlapping recipients across cycles. The courier checks the sealed request and fresh consent after intent, after SMTP authentication and before DATA. This narrows the race window. Withdrawal cannot interrupt a delivery already in flight. Unknown delivery requires human reconciliation even if a later reply claims success.

## Browser tasks and guardians (0.5.0)

A browser, model, connector, operator of a hosted service and every page they read may be
hostile. A site can read a filled field immediately. It can redirect, change a form, invent a
receipt or ask the model for another person's details. The app must supply authority, destination
and scope from an owner review of a shipped recipe. Never accept a client-selected URL, new
field, raw evidence or instruction as authority. Treat results as reports. Preserve the existing
independent evidence requirements. A person handles authentication, CAPTCHA, payment and any
unexpected request.

Keep the existing assistant read-only. A separately enabled stdio service runs within the
trusted API boundary. Its client receives only a restricted pipe through a trusted launcher.
Do not give it credentials, a Docker socket, a shell or an application session. Bind one-time
pairing to an audience, owner, live MFA session, profile policy, exact task set, attempt and
time limits. A provider label cannot attest to a remote client. Negotiation may only narrow capabilities. Limit hosted clients to
explicitly acknowledged page text with no personal values. No paid tool calls. Form work follows
the [confined browser](#confined-browser-for-a-personal-agent-050-qualification) rules below and
stays off until the operator enables it. Confirmation tasks exist only for fictional sites. Hostile
clients can still misuse anything already disclosed or navigate independently outside the app.
Neither a pause nor revocation can recall a disclosure, clipboard copy or in-flight submission.

Use the owner's existing task and case records. Serialize claims and approval checks, fence
each operation with a fresh proof and check stops again before disclosing data or admitting an
action. A manual handoff that may have led to submission needs a durable intent first. An
interruption after admission creates an uncertainty hold across retries, channels and restores.
Exclude browser grants from logical backups. Keep broker data and scope sealed, log event codes only, and
prune completed records. Continue unrelated work on a blocked task.

A guardian's authority never follows from sharing, administrator status or matching identifiers.
Isolate dependent records from adult discovery, campaigns, delegates, assisted disclosure and
agents. Require explicit review of authority and expiry. Revoke access on transition or restore.
See the [guardian procedure](../privacy/dependents.md) for the limits of local declaration.

## Changed consent and external dependencies

Pilot authorization pins one to three filed destinations, controller membership, exact details and letter, jurisdiction and the current mailbox revision. Claims and pre-DATA checks exclude reminders and later cycles. Replacing a connection, changing policy or changing reviewed scope prevents reuse. Drafts are private preferences only. Re-select a legacy alert destination and approve old mail plans again. A pilot still reveals details to each recipient, even if that recipient had no prior record.

CSV and JSON-LD are hostile inputs. Parse at most 64 KiB and 20 rows against a fixed vocabulary without resolving contexts, formulas, links or redirects. Bind original references to one approved broker domain. Reject conflicts and ambiguous batches. Preserve earlier observations and deadlines, invalidate any old permission derived from a listing and require a fresh owner check for sensitive work. A matching lead can still be wrong.

The courier remains the only process with general internet routing in the household stack. A destination-aware control independent of its code remains desirable. A static IP list cannot reliably distinguish shared hosting, changing DNS or user-selected SMTP, IMAP and HTTPS services. A future operator-controlled gateway would need enforced routing, independent DNS resolution at connect time, address and port restrictions, TLS identity checks, revalidation on every redirect, fail-closed outages and privacy-safe diagnostics. Validate provider compatibility and recovery before deployment. No new network worker or proxy ships here. The app cannot constrain an external browser's separate network or recall any copied data.

## Confined browser for a personal agent (0.5.0 qualification)

Written before implementation. It replaces an earlier design that could release a field value to
whichever client held the pipe, and that gave households no form work at all.

**Assume the agent is hostile.** A model can be steered by a page, by its provider or by its owner's
other tools. A prompt is not a control. The agent therefore chooses *which control means which
field* and nothing else. A separate process on the adult's computer, the confined browser
(`tools/privacy_browser.py`), owns the pipe, the values and the page.

| Threat | Enforced by | Residual |
| --- | --- | --- |
| Agent leaks a name, email or listing address | Values go from the gateway to the confined browser and are never returned to the agent. After the first value is typed the agent sees only the control list captured beforehand. | Page text shown *before* any disclosure reaches the agent and its model provider. So does the choice of site. |
| Page leaks a typed value before approval | A loopback proxy is the browser's only route. It closes every connection before a value is requested and stays shut until the gateway admits the request. | After admission the approved site has the data. That is the point of the request. |
| Redirect, SSRF, other domains, local network | The proxy accepts `CONNECT` to the approved host and its `www` twin on 443, resolves once and refuses nonpublic addresses. Loopback is proxied too. No plain HTTP, downloads, service workers, popups or UDP. | Third-party scripts and CAPTCHAs do not load. Those sites go to the adult. |
| Second submission | The gateway admits once. The browser allows one non-GET request for each admission. The lease, crash and restore rules still end in *uncertain*. | A site can act twice on one request. |
| Agent claims success | The browser reports *submitted* only when it saw the approved host accept the one request. The agent has no way to say so. No report changes exposure or verification. | A modified client can lie. The report stays labeled as an agent report and the adult's recheck is still scheduled. |
| Agent agrees to something for the adult | Only controls marked required can be ticked. Wording about penalties, representation, minors, marketing or payment stops the task. | A site can hide terms elsewhere. |
| Agent finds the wrong person | A found link is stored as an untrusted lead on the cataloged domain. It cannot start a request. The adult says which of their own details the listing shows, and the usual matcher decides. | The adult can be mistaken. |
| Stolen or replayed connection code | Codes are single use, bound to the client label, live session and policy. A restart uses a rotating resume code kept in an owner-only file for the same time limit. | A process running as the same user can read that file, and also the vault key. Give the agent no shell or file tools. |
| Agent probes for more | Denials are counted on the grant. Repeated denials end it. | |
| A profile that belongs to a child | Mail approval, delivery and all identity-bearing browser work stop when saved birth details show, or cannot rule out, someone under 18. | A profile without birth details relies on the account holder. |

**Commissioning.** Household form work ships off. The operator sets `FP_AGENT_FORMS=true` in addition
to `FP_AGENTS=true`. Each adult then reviews exact sites, fields and values with a fresh
authenticator code. Every request needs its own approval until that adult has confirmed that two
agent requests actually arrived. Only then can they approve a batch. No real site is qualified by this.

**Hosted models.** A hosted provider receives the site choice and the public form text. It must be
named and acknowledged separately. It never receives identity values. Dependent records are never
available to any agent.

**Disclosure authority.** The signed review names each site and shows each value. With the password
and a fresh authenticator code it is the authorization for that session. A separate broker tick in
Family is not needed for a browser task and grants nothing here. Mail keeps its own approval.

**Owner confirmation of a lead.** `discovery/confirm` accepts an address on the cataloged domain and
the IDs of the adult's own saved details. It runs the ordinary matcher and refuses anything short of
a confirmed match. The adult's statement is recorded as an owner observation.

**Bounds.** 120 calls a minute, 40 refused steps, five leads per site, 30 minutes and 16 sites.
Failed calls count. A search can disclose name and location even to a site with no existing record.
The confined worker must obtain a fresh, one-use search admission after filling and immediately
before reopening the network. Recheck the live session, grant, task lease, stops, profile and route.
A refusal discards the page. The search stays leased for reporting leads and cannot authorize a
removal. A stop after dispatch cannot recall what was already sent. Upgrade the worker and API
together. Spokeo follows the standard discovery checks. Shared routes stay out of form submission.

## Post-0.5 controlled removal work (design before implementation)

A distinct operator switch and a code-reviewed workflow index
gate the built-in executor. Never derive an executable rule from the catalog, a
model, page content or an inbox. The household approval names the exact listing,
disclosures and endpoints. Bind a separately selected removal confirmation and
dated observations to the same adult, policy, listing, workflow and case. A short
interactive session must not implicitly create either grant. A changed mailbox,
restore, expired authority, pause or revocation must stop the affected work.

Use a trusted dispatcher with short transactions, separate from the browser.
Commit intent before releasing each irreversible request. Keep handles sealed,
short lived, out of backups and out of MCP. A crash after release leaves uncertainty.
Only a specific receipt can count as acceptance. A known provider must authenticate
an unambiguous, single-recipient, exact-reference removal message. No generic
link following, redirects, active content or third-party resources. Interpret only
a bounded, reviewed form and check the actual outgoing body while offline.
A preference in prose grants and denies nothing. Challenges require the owner.

A controlled harness may replace DNS and trust for local TLS services only.
Do not enable household execution until independent review, process isolation,
authenticated dispatcher provisioning, network confinement and operator
qualification are demonstrated. A healthy direct observation is listing-specific
and never establishes verified public absence without separate fresh discovery.
The legacy personal-agent gateway remains a separate trust boundary.

### Offline planning boundary

The optional standalone planner is a public, static document with no connection
to the application. Serve it on a separate origin. Cache a closed list of public
assets only, with no requests derived from input. Keep identity in memory. A
clipboard copy or downloaded calendar file leaves that boundary and must be an
explicit action. Never create an approval, mail link, or network effect from a
draft. Untrusted catalog text must be inert. Keep generated catalogs and their
source notices together.

### One review for several sessions and private human checks

The owner may approve a fixed, ordered manifest of up to 32 built-in removal
targets after commissioning. The signed preview partitions it into sessions
of at most 16. Bind each task to one session and keep separate attempt and
call budgets under the sealed, session-bound parent. All children expire
together within 30 minutes. No extension, replacement site, second pairing,
cross-child proof or additional disclosure is authorized. Keep small plans
and existing clients compatible. A stop on the parent covers every child.

For a reviewed pre-disclosure check, an adult can open a verification-only
page in their own browser. The ordinary browser is outside the isolated
worker and can retain history and cookies. Never automate the verification,
request the answer, export a cookie, accept a callback from the page or
treat tab focus as proof. Only offer this for a separate, reviewed check
that cannot submit the removal. Keep its opaque reference in the encrypted
grant excluded from backup. Require a same-session owner action, a matching
positive status from the reviewed origin and an unchanged form. Limit status
GETs, check authority before each, serialize them with fenced leases, and
expire without a replay after an ambiguous interruption. A status GET
never permits a POST. Recheck scope, case, overlap, policy and stops before
claim, field release and fresh admission. No automatic resume for generic
challenges, an ambiguous send, changed terms, unsupported sites or expired
authority. No live workflow is enabled by this change.

### Opening an offline plan in the full app

Only an owner may use the preview. Retrieve the same public projection from
the authenticated app without sending a file, broker choice, passphrase or
draft. Decrypt and validate in memory. Reject unknown properties, unsupported
destinations, control characters and unexpected sizes. Resolve the exact
product and mail route from the current checksummed catalog. Recreate the
voluntary letter as inert text. Clear sensitive state when leaving the view.
Only an explicit choice can open the broker record. Never transfer personal
details to a profile, create a task or authorize a request from a plan.

### Selecting built-in targets outside the legacy helper list

Use the production destination resolver for larger controlled benchmarks.
An additional product requires both a compiled, current reviewed rule and
an exact single-product route from the checksummed guided list. Reject
shared endpoints, sibling scope, ambiguous hosts and mismatched paths.
No other client acquires a capability from this lookup. The same resolver
must still agree before any continuation. An inspection rule confers no submission authority.

### Late results and passive notices

A stop or expired lease wins over a late browser response. Discard that response
without terminating the dispatcher. A lost worker cannot retry an admitted
confirmation. Conflicting links require owner review and cannot select a link
on the owner's behalf. A passive automation notice does not change the scope
of a reviewed form. Keep actual agreements, attestations and changed controls
subject to the existing checks, including after a supervised wait.

### Notices, interruptions and follow-ups that outlive an authority

Judge a notice one sentence at a time. A sentence that only mentions terms, AI,
agents or automation is inert on the form, check, receipt and listing pages. It
never adds an approval or a manual route. Hold a sentence that accepts terms,
attests to a fact, grants a permission, reports changed terms or passes details
to another party. A mention in the same line cannot hide one. On a page reached
after a side effect, never discard a sentence that could describe its result.

Retry a site outage only before any value is typed, within the approved
attempts. A worker lost before admission had its network closed. The task may
queue again under the same grant with a fresh proof and a fresh field release.
An admitted request never does. A supervised wait belongs to one adult. It must
not delay another grant or an approved follow-up.

A mailbox change ends only the mail authority. Separately approved listing
checks continue. When a changed policy, rule or mailbox ends a follow-up, leave
the adult a task. An explicit stop leaves none. Match confirmation mail
from the moment of admission, with five minutes of clock tolerance. The exact
reference, recipient, sender and provider verdict still bind it.

### Isolated reviewed worker and inspection-only forms

The optional reviewed stack adds an offline dispatcher, a networkless Chromium
container and a separate HTTPS relay. Keep it outside the default profiles.
Only the dispatcher holds the database credentials and vault key in this stack.
Run the coordinated stdio bridge there too. The API and scheduler have neither
browser sockets nor external routes. Never start a browser as a fallback.

Use separate project-private Unix sockets. The dispatcher mounts each read-only,
checks the service UID and limits message size, time and transitions. Neither
service mounts the other's socket. Give Chromium its own non-root UID, PID and
network namespaces, no capabilities, secrets, host mounts or Docker socket.
Keep its sandbox on. Bound concurrent interpreters and discard each session
on disconnect. A compromised interpreter could misreport observations or abuse
an assigned task. Never let it name a network destination, add a field, change
a value, repeat an admission or turn a result into proof of deletion.

Only the dispatcher can ask the relay for a document. Derive one GET from
a committed claim or follow-up and one POST from a current admission and
the exact released fields. Check the intercepted form body before transmission.
No automatic redirects, cookies, page headers, subresources or script execution.
Resolve public addresses at connection time, pin the socket and verify TLS
against the approved hostname. Limit responses to bounded HTML. Enforce a
restrictive content policy before parsing. Read text the browser collapses on its
own, such as closed details, dialogs and popovers. Refuse a connection at once when
the renderer is full, so one household member cannot hold up another. Inert scripts and styles may accompany
a static form. Hidden terms, extra fields and active dependencies must fail
closed. Keep logs free of URLs, values, tokens, page contents and errors.

An archived form can support an inspection-only rule. Require a dated review,
exact product and destination, signed owner approval and ordinary stops. Explain
that loading a page reveals the network address. Permit only a public GET.
Compare the documented controls and return the task to its owner. Never release
a field, reuse a site token, approve a POST or create follow-ups under this rule.
Promotion requires a separate reviewed contract and evidence of its receipt.

### Public evidence and isolated services

Only the weekly maintainer job retrieves the fixed California registry URL,
without credentials or redirects. Treat every field as untrusted. Compare a
bounded temporary file offline. Output only a source digest, counts, fixed
actions and numeric filing references. This job cannot modify the checkout,
recipient book, active reviews or a household. Never publish the input.
Both one-time and weekly inspection consent cover the displayed public pages
and the exact conditional script resources in the manifest. No other host
may receive a probe. Limit the renderer and relay socket modes to their own
service groups and grant supplementary membership only to the executor.

An ambiguous, oversized or malformed reference cannot fall back to a domain.
Only a structured permanent failure from an authenticated provider for one
matching original destination and one reference can change a sent letter to
undelivered. Never release a hold for a read receipt or an ambiguous notice.
Check mailbox revision, policy and optional provider approval again immediately
before any model disclosure and before writing back fetched mail.
