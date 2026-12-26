# What the browser can complete

**25 December update** · [Current matrix](wave-3.md) and
[one-session owner procedure](../operations/one-adult-pilot.md). Use Action
Center for the two listing pilots. Earlier per-site commands below are
historical.

**Update for 23 December 2026.** The [new matrix](wave-2.md) supersedes
the earlier sample for public form evidence. Six anonymous checks and two
owner-only first writes are available through the [pilot
commands](../operations/one-adult-pilot.md). Current standing removal
eligibility remains zero. The local MCP `pending` tool returns an approved
attempt's status and next action. It cannot arm or qualify a pilot.

## Earlier network sample

No fully automatic removals and no completed removals with a human step.
Public reads on 2026-12-22 used no personal data. No form was submitted.
A proxy refusal happens before TLS to the broker. It says nothing about
what the broker serves on a home connection. We did not infer fields,
CAPTCHAs or receipts for unreachable sites.

This table records the earlier network sample. The separate
[route evidence review](route-evidence.md) has 16 browser-policy refusals,
one network failure and three rendered pages on the same date. The two
samples overlap. Neither establishes the frequency of challenges or a live
removal. See the [controlled results](../route-replay.md).

| Public route | Removal status | Evidence |
| --- | --- | --- |
| `https://www.fastpeoplesearch.com/removal` | Blocked | Proxy refused HTTPS CONNECT with 403 |
| `https://www.truepeoplesearch.com/removal` | Blocked | Proxy refused HTTPS CONNECT with 403 |
| `https://www.usphonebook.com/removal` | Blocked | Proxy refused HTTPS CONNECT with 403 |
| `https://www.cyberbackgroundchecks.com/removal` | Blocked | Proxy refused HTTPS CONNECT with 403 |
| `https://www.smartbackgroundchecks.com/optout` | Blocked | Proxy refused HTTPS CONNECT with 403 |
| `https://www.peoplefinders.com/opt-out` | Blocked | Proxy refused HTTPS CONNECT with 403 |
| `https://thatsthem.com/optout` | Blocked | Proxy refused HTTPS CONNECT with 403 |
| `https://www.familytreenow.com/optout` | Blocked | Proxy refused HTTPS CONNECT with 403 |
| `https://clustrmaps.com/bl/opt-out` | Blocked | Proxy refused HTTPS CONNECT with 403 |
| `https://www.spokeo.com/optout` | Blocked | Proxy refused HTTPS CONNECT with 403 |
| `https://www.beenverified.com/app/optout/search` | Blocked | Proxy refused HTTPS CONNECT with 403 |
| `https://www.whitepages.com/suppression-requests` | Blocked | Proxy refused HTTPS CONNECT with 403 |
| `https://suppression.peopleconnect.us/` | Blocked | HTTP 200. Chromium rendered step 1. Email verification needed for step 2. |
| `https://radaris.com/control/privacy` | Blocked | Proxy refused HTTPS CONNECT with 403 |
| `https://www.mylife.com/privacyrequest` | Blocked | Proxy refused HTTPS CONNECT with 403 |
| `https://www.advancedbackgroundchecks.com/opt-out` | Blocked | Proxy refused HTTPS CONNECT with 403 |
| `https://www.searchpeoplefree.com/opt-out` | Blocked | Proxy refused HTTPS CONNECT with 403 |
| `https://infotracer.com/optout/` | Blocked | Proxy refused HTTPS CONNECT with 403 |
| `https://www.idcrawl.com/remove-my-information` | Blocked | HTTP 202, empty body, x-amzn-waf-action challenge |
| `https://dashboard.propertyrecs.com/opt-out` | Blocked | HTTP 202, empty body, x-amzn-waf-action challenge |

## PeopleConnect and Intelius

The public Suppression Center includes Intelius, US Search, TruthFinder and Instant
Checkmate. The rendered login form uses a generated ID, stable names
`login-email` and `consent`, and a Continue button. The public client
`app.82072afbd46ca6dfc5e3.js` sets the API origin and version.
`Login.d3d1b709829a225ddc14.js` shows the email-only JSON request, the
terms text and the acceptance and refusal messages used in the
[recipe](../../app/catalog/web/intelius.recipe.json). Only those public
files and the first rendered page were observed. No verification link
shape, post-login search, final suppression receipt or absence signal is known.

An offline browser also replayed the public JavaScript and CSS against a
local, simulated response with synthetic data. The client generated a single
matching email POST and displayed the verification message. It showed its
failure message when the simulated response omitted credentialed CORS.
The relay forwards the site's own application and device headers only on
the exact approved API write. No header values or site assets ship in Git.
This replay establishes the shape of the first step only.

### Repository owner test

1. Run `./setup.sh`, sign in with MFA, authorize processing and save one email in Family.
2. In Action Center → Browser tasks read the PeopleConnect terms, review the email
   and hosts, then approve the single test. Leave the panel open to watch the browser.
3. On that same installation run `./tools/qualify.sh intelius`. This makes a real
   request for a verification email. Follow the account link yourself. Only the
   first step is implemented. Do not repeat after an uncertain send.
4. The ignored file `evidence/intelius.result.json` contains only fixed identifiers,
   revision digest, step and outcome codes. A verification email cannot qualify
   a removal. Never publish a screenshot, link, listing, cookie or email.

For a complete removal recipe only, review the redacted passing JSON and merge
it as `app/catalog/web/SITE.result.json` beside the exact recipe. A matching
digest, site, final step, owner run and terminal signal are required. A
confirmation workflow requires the final confirmed signal, exact sender and
instruction, a dated review window and an admitted removal POST. See the
[one-adult pilot](../operations/one-adult-pilot.md). No
household runs qualification to turn on a released recipe.

### Security review

The installation lock serializes claims, stops and the durable send boundary.
The renderer has no database, credentials or network route. It runs headed
Chromium on a private virtual display. The dispatcher checks the live approval
before each step and resource. The HTTPS relay pins public DNS answers and
validates certificates. Scripts on an approved host can see typed fields.
A compromised site can misuse them or misreport a result. An uncertain send
holds the controller across channels. A receipt never proves deletion.

Browser storage persists cookies and local storage encrypted per adult and site.
It excludes cache, history and session storage. Live frames and input are sealed
and excluded from backups. They are cleared on completion, revocation and lease
recovery. Browser assistance accepts a bounded visual provider iframe before
form values are present. A decline or unsupported challenge goes to the owner.
Audio transcription and provider-specific challenges remain unverified.

## Standing approval and confirmation

Only a merged removal qualification appears in the recurring plan. Open
Autopilot, choose recurring requests and select web sites before reviewing the
letter. The preview includes exact details, hosts, agreements, repeat interval,
optional challenge provider and any eligible fallback mailbox. Approve once
with MFA. Web-only approval lives in Browser tasks. An approved plan can run
signed out for at most 365 days. The mail pilot remains a single round.

**Evidence limits.** Local tests exercise the confirmation and recheck paths.
No public page read exposed a post-submission removal message or proved that a
listing disappeared. No production confirmation rule is bundled. PeopleConnect
sends an account verification link, which stays with the owner.

**Security review.** Mail and web share the installation lock and controller
holds. A refusal before admission can activate only a previously displayed
mailbox in the same letter plan. Otherwise use the guided link. The courier
checks the dedicated mailbox revision and UID validity, one pending request,
exact sender address and domain for a qualified route, recipient, subject, date window, receiver authentication
and one matching HTTPS link. Provider authentication results rely on the
provider stripping forged headers. Multiple verdict headers or ambiguous links
require owner review. Links are encrypted separately from the grant and omitted
from backups. Held links stay out of the dashboard. Reconcile in the original
mailbox without opening an unverified link. A second form must match the
approved listing, target, control, inputs and receipt before it can complete.

A confirmation claim consumes the link before navigation. Losing the browser
after that leaves a hold. A scheduled check can send another request only
after an explicit absence followed by a matching record. A persistent listing,
empty parser result or failed load does not authorize another send. Repeated
failure affects only this adult's installation. Model, consent, host or
workflow changes cannot authorize new disclosures.

## Use a different browser or agent

Choose a client in **Action Center → Browser tasks**. The same adult, recipe,
site holds and stops apply. Each optional handoff lasts 15 minutes. Keep the
dashboard open and clear the clipboard. Do not paste a pairing code into a
chat, issue or website.

* **Local agent.** Choose the local MCP option. On the household computer run
  `bash tools/agent.sh pair` and paste the one-time code at the hidden prompt.
  This guided option checks readiness before saving. The original
  `connect` command remains available. Use `bash tools/agent.sh ready` to
  recheck an unused local code and its disclosure mode without starting work.
  Cancel an unused local code with `bash tools/agent.sh revoke`.
  After connection the ticket rotates. Use the agent's stop tool or
  **Stop and revoke** on the dashboard. A consumed code cannot stop a session.
  See the [least-privilege instructions](../agents/family-privacy/SKILL.md).
  Configure your MCP client to run `bash /absolute/path/to/tools/agent.sh recipe`
  over stdio. Ask it to advance the approved visit. It can poll progress, respond
  to a challenge, accept a preapproved label or stop. It receives field names
  unless you explicitly share values. A missing selector can fall back only
  to a single visible control with an exact approved label. A changed agreement
  always stops the visit.
* **Your Chrome.** Follow the [extension instructions](../../extension/README.md).
  This uses the signed-in tab and an explicit host permission request.
* **Cloud browser.** Name your provider and review every detail it will see.
  With a local MCP client, use the cloud option, connect as above and configure
  `bash /absolute/path/to/tools/agent.sh cloud`. The client can call
  `take_packet` once, then `report` with `accepted`, `failed` or `unsure`.
  The provider must supply the browser. For a provider that accepts only text,
  choose the copied packet option, send only that JSON to your browser agent
  and record its response on the same dashboard panel. There is no hosted
  MCP endpoint or provider-specific browser API integration.

Use `bash tools/agent.sh forget` once the client has connected or the unused
code has been revoked. This only deletes the local copy. Only one pairing file is used
per install. Aim client settings at the same trusted computer. Keep Docker,
shell, passwords and mailbox access outside the agent's tool permissions.

### Client security review

The local agent's pairing code cannot read a cloud packet. The app checks
the owner, expiry, site scope, live grant and duplicate holds at dispatch.
The cloud packet contains no reporting ticket or server secrets. Once details
leave the household, a stop cannot recall them. Stop the remote session too.
A lost or uncertain acknowledgement keeps the site on hold. External reports
never qualify a site. Evidence so far covers offline Chromium form behavior and
local protocol tests. A provider session and an installed toolbar have yet to
be demonstrated.
