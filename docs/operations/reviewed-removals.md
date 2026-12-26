# Controlled removal loop

[Current owner pilot](one-adult-pilot.md) · [Wave 3 matrix](../brokers/wave-3.md). No live end-to-end removal is qualified. The controlled workflows below describe the engine's capabilities.

For v2 request-only commissioning see the [one-adult pilot](one-adult-pilot.md).
For the independent verification schedule, per-product limits and recovery
tests see [Wave 2](../wave-2-results.md). The static worker described here
remains separate from those v2 programs and shares their delivery holds.

**Integration-tested with synthetic data. Pending external qualification.** No
built-in workflow ships enabled for a household. No real broker or mail provider
was contacted. The existing owner helper and personal-agent trial remain separate.

## What ships

The optional `reviewed` Compose profile contains one **inspection-only**
PeopleFinders rule. On 22 December 2026 we replayed the
[18 December archived form](https://web.archive.org/web/20261218005658/https://www.peoplefinders.com/opt-out)
offline. Its form lives inside a Vue template. It asks for a profile URL and
email and has a hidden request verification token. The site's example URL
contains identifying query parameters. Keep those on the provider's site.
The archive provides no evidence of a successful POST, receipt format,
confirmation sender or deletion. No site has automatic submission approval.

An owner can approve a public page check for a confirmed listing. The signed
preview shows no identity fields. The site would see the network address.
A matching form returns **Owner submission required** in **Needs you**.
The owner opens the public link separately, checks the current instructions,
enters the details and handles verification privately. Changed forms and
access challenges also stay with the owner. No token is copied into the app.
This rule cannot authorize a field, POST, mail link or monitoring visit.

The dispatcher in `executor` holds the application credentials on the private
network. The `renderer` service runs sandboxed Chromium as UID 11001 with no
network interfaces except loopback. The `relay` service runs as UID 11002
on its own outbound network. Neither mounts credentials. The dispatcher
connects through separate read-only socket volumes and checks the peer IDs.
It rechecks the current grant or follow-up immediately before releasing a
request to the relay. The relay resolves public IPs and validates TLS.
Chromium receives a bounded HTML response with fixed headers. Scripts,
styles and external resources cannot load. A reviewed form may tolerate
their presence. A form requiring active JavaScript needs separate review.

The dashboard and scheduler stay offline. A status-only agent uses
`bash tools/agent.sh coordinated` as its local MCP command after pairing
with `bash tools/agent.sh connect`. This starts the stdio bridge in
`executor`. Only `browser_advance` is available. The independent operator
switches for agents and agent forms still apply. Replacing a lost connection
requires the owner. The confined personal-agent launcher is a separate mode.

## Verify the packaged renderer

Leave `FP_BUILTIN=false` and keep `reviewed` out of the default profiles.
Use a disposable synthetic install with its own keys and Docker project.
Build the application first. These commands use an in-memory page and never
request a broker URL.

```sh
docker compose --profile reviewed build renderer relay
docker compose --profile reviewed up -d --wait --no-build renderer relay
docker compose --profile reviewed run --rm -T --no-deps executor python - < tests/renderer_smoke.py
docker compose --profile reviewed stop renderer relay
```

The host must allow Linux user namespaces with the supplied seccomp profile.
If Chromium cannot start, leave the feature off. Never disable its sandbox.
The separate reviewed profile and the application switch are both needed
for a future commissioned dispatcher. Setup rebuilds the optional images when
the profile is selected and stops all reviewed services before migration.
For manual procedures stop `executor` before upgrades,
restore or rollback. Stop the two isolated services too. Rebuild all three
images from the same revision before any authorized test. Reconcile admitted
effects before retrying. Independent review and an authorized pilot remain
outstanding.

## Controlled submission walkthrough

After installing the pinned development dependencies and building the web client
as in [validation](../testing/validation.md), run these from the project root.

```sh
.venv/bin/python -m pytest -q -s tests/test_reviewed.py tests/test_reviewed_recovery.py tests/test_reviewed_stack.py
.venv/bin/python -m pytest -q tests/test_agent_browser.py tests/test_browser_tasks.py
.venv/bin/python -m app.registry --backlog
```

The test harness supplies its own rules, loopback DNS mapping and ephemeral TLS
inbox. It turns off Chromium sandboxing and accepts the stand-in HTTPS certificate
**only in tests**. Host names in test output identify the logical destinations
of local requests. The benchmark uses bundled entry addresses, invented
controls, invented response pages and local servers only. Never use
them as site instructions. These submission contracts exist only in the test suite.

1. The test adult confirms the original listings. In a configured test build,
   open **Action Center → Handle my removals**. Select the built-in browser and
   choose sites. Opt in separately to each offered link and check schedule.
   Without a mailbox, a required email check goes to the adult.
2. Review controller, destinations, listing, fields, confirmation sender and
   schedule. Use password and fresh authenticator code. Until two arrivals are
   acknowledged, allow each offline filled form separately. After commissioning
   select whole-list approval for up to 32 built-in removals. Review the
   session sizes, attempts and every target. Choose **Start removal plan** once
   for a list above 16 sites. Two worker sessions share the original deadline
   of at most 30 minutes. Each session has its own budget of at most 16 sites
   and three attempts per site. Keep the approving account signed in. A plan
   cannot add a site or extend its deadline. Stop both groups with **Revoke
   session** or cancel any single unsent task.
3. Chromium opens a fresh offline context, binds the
   reviewed controls and waits for admission. A current challenge leaves a task
   under **Needs you** and the other requests proceed. A passive notice about
   terms, AI or automation changes nothing. An agreement, attestation, changed
   terms or new sharing with another party stops that form before typing. A site
   outage retries within the approved attempts. If offered, choose
   **Open private check**. It opens a verification-only page in your browser.
   Complete the check there. Never send the form in that tab. The worker
   checks the reviewed status address at most six times, 30 seconds apart.
   A matching success and an unchanged, matching form resume work automatically
   within the plan. No one needs to press Resume. The app never handles
   an answer or copies a cookie. An unsupported check needs manual review.
   In that case signal resume only if nothing was submitted. If the owner
   already sent the form, record that instead.
4. The courier reads matching messages in the connected inbox. The approved
   continuation can outlive the session. An exact sender, receiving provider
   verdict, recipient, reference and time window must match. Only one plain-text
   removal URL with a reviewed path and token grammar can be consumed. No
   account codes, HTML, redirects, attachments or arbitrary navigation.
   If different matching links arrive together, review the confirmation task.
   Neither link is opened automatically. Independently approved checks continue.
5. Review **Removal history**. Sent, confirmation completed, the broker’s reply
   in Exposures and the dated observations are separate. Direct checks prove
   nothing about other listings, products or search engines. A return creates
   review work. No resubmission is implied.

## Recovery drill

- Before dispatch, stop a broker or change its workflow after filling. Check
  for a refused admission and zero POSTs. Resume requires a still-current grant.
- Stop the worker after filling and before admission. The network was closed, so
  the task queues again within its approved attempts and the old proof fails. A
  supervised form asks its owner again.
- Interrupt after admission, including after the first confirmation GET could
  have left. Let the lease expire. Expect uncertainty and no automatic replay.
  Check sent history, receipt and original listing before reconciling.
- Choose **Stop follow-ups for this listing** for one continuation. **Revoke
  session and all follow-ups** stops all of this adult’s browser continuations.
  The existing broker pause and global emergency stop also apply. A stop cannot
  recall data already sent. Reconnecting a mailbox ends only the email link and
  leaves a confirmation task. Approved listing checks continue. Disable the worker and operator switch before
  investigating a suspected incident.
- Back up before migration. Restore only into a clean database with matching
  keys. [Recovery](recovery.md) starts stopped. Browser sessions and usable link
  handles are excluded. Reconcile effects after the snapshot independently
  before any fresh grant. For rollback, use the matching pre-upgrade backup and
  0.5.0 checkout. Downgrading the schema discards follow-up history.

## Separate operator pilot, only after new authorization

Use the [one-adult runbook](one-adult-pilot.md) for the v2 visit path.
Keep the static inspection and the login-only recipe outside the removal pilot.

There is no live pilot in this build. First obtain independent security review,
verify worker isolation, TLS, DNS pinning, script confinement, provider header
sanitization, the current product controller and a reviewed rule for one exact
revision. Verify policy source, applicable legal and eligibility restrictions,
disclosed fields and receipt semantics. A preference for manual work alone
does not change eligibility. Never defeat an access check or make an attestation.

With a consenting adult and express authorization for a supervised pilot,
record an opaque adult reference, UTC date, software and browser versions,
operation, policy URL and date, controller, revision digest, expiry and stops
tested. Use one attempt. Retain minimal sealed evidence, exact result category,
confirmation outcome, exceptions and dates of independent observations. Stop
at any unknown destination, changed disclosure, wrong match, unexpected request,
credential prompt or possible duplicate. Pause the route, preserve history and
reconcile. Promote only that observed revision and operation after review. Do
not publish household notes or infer general availability from one pilot.
