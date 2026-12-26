# Wave 3 security review

25 December 2026. A separate coding agent reviewed the cumulative Wave 1
and Wave 2 design, then the Wave 3 changes in several read-only passes.
This was an internal source review and controlled regression exercise.
It did not use a real identity, customer installation or provider account.

| Boundary | Finding, correction and regression evidence |
| --- | --- |
| Household access | Keep all public-check reads, stops, approvals and reports owner-only. Background polling no longer extends idle sessions. Fresh MFA gates the exact listing batch. See `test_auth.py`, `test_isolation.py`, `test_qualification.py` and `visit_handoff.py`. |
| Script and token changes | A form could change an executable script or replace a token between fill and click. Pin decoded script content and order, restrict frames and execution before parsing, and compare fingerprints again at admission. Reject an unreviewed method, destination, field or post. See `test_request_pilots.py` and `test_qualification.py`. |
| Browser and relay | Separate non-root service accounts and private socket volumes, peer UID checks, no network in Chromium, public-address and certificate checks on the relay. Removed world socket access. No alternate proxy, solver or generic grant. Packaged smoke and isolation tests cover these boundaries. |
| Pauses and holds | Recheck the lease and product pause before each resource. Seal the canonical listing key at approval. Keep broad holds for unidentifiable old records. Purge terminal details independently of recipe changes. Distinct records cannot close each other's cases. A possibly dispatched request stays held. |
| Inbound correspondence | Require the sole recipient, reject mixed or ambiguous references before domain fallback, allow only known provider verdicts and discard rejected verification secrets. One-time codes use a keyed fingerprint. Read receipts, ambiguous reports and delayed notices cannot release a hold. Only a reviewed service, authenticated sender, one failed destination, matching scope and unambiguous send may do so. Reminders and manual retries preserve the original protection. See `test_autopilot.py`, `test_v3_features.py`, `test_standing.py` and `test_recurring_listing.py`. |
| Optional AI and delegation | Redact the agent's name even where the owner has opted out of local redaction. No ambiguous mail is sent to a model. Recheck mailbox revision, policy and model status before disclosure. Use the local classification if model permission changes before storage. No model can authorize a request. A call already in flight cannot be recalled. |
| OAuth and recovery | Fixed Microsoft consumer hosts, bounded responses, encrypted grants, renewal fencing, deletion on terminal sign-in failure, no provider credentials in new Autopilot archives. Restores require reconnecting. See `test_outlook.py` and `test_backup.py`. |
| Recurrence | A positive observation vetoes a negative streak even if the next step fails. No inference of absence from a challenge, rate limit or parser failure. New URL checks require explicit renewed evidence under current standing permission. |
| Imported data | The separate weekly filing job emits fixed proposals and checks the pinned source. No executable imports. Upstream comparisons and raw evidence stay outside the runtime. See `test_directory_review.py`, `test_route_audit.py` and the [source notes](../brokers/wave-3.md). |

Bandit flagged the original world-writable socket as high. The corrected
mode is 0660, with explicit supplementary groups only for the executor.
The follow-up medium-or-higher scan reported zero high and two medium
findings. The remaining reports are the service-group socket permission and
the fixed courier heartbeat in the per-container temporary filesystem.
Both need local service access. Do not share these mounts with other
applications. Runtime Python and npm advisory checks reported no known
vulnerabilities at scan time. No dependency audit proves absence of defects.

Important residual risks include a privileged machine operator, older
backups, compromised providers, changing page behavior and messages already
in flight. Review each new confirmation issuer and dynamic browser dependency
before allowing it. There is no qualified external delivery-report service.
Reconcile an untrusted failure privately before attempting any repeat.
