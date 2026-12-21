# Phase 1 security and verification review

Reviewed 2026-12-21 during integration, before release. A separate implementation agent reviewed the API dispatcher, runtime configuration, workflow, initial mail processing, import, rights, scheduler and backup components against the [household threat model](threat-model.md). This reviewer implemented authentication, cryptography, identity and subsequent mail refinements. Other contributors reviewed [identity and session handling](auth-review.md) and commit timing. This was a project-internal source and synthetic integration review. It provides no third-party audit, legal opinion or production security certification.

## Findings and corrective checks

| Risk observed during review | Impact | Corrective action and evidence |
| --- | --- | --- |
| The original verification path could pair observations across a changed identity policy or workflow revision. | A different search or consent scope could contribute to an incorrect verified result. | The workflow now compares the previous policy version and reviewed recipe revision before pairing checks. See `test_policy_changed_between_verification_observations` and `test_changed_workflow_suspends` in `tests/test_cases.py`. |
| Suspension blocked a person's ability to revoke an earlier approval. | A previously authorized operation could remain eligible after resumption. | The owner-only revoke path remains available while paused. All other dispatch actions check the active profile. See `test_owner_can_revoke_while_paused`. |
| A request-scoped database commit could complete after an HTTP success response. | The UI could show a stop or issue a cookie even if persistence failed. | Database dependencies use function scope. The failure injection in `tests/test_commit_boundary.py` verifies failed stop and sign-in transactions return errors before issuing success or cookies. |
| Background identity and delegated-profile polling could extend an idle session. | An unattended browser could remain unlocked. | Polling the session or another person's delegated state no longer renews the idle timestamp. Both time-shifted cases run in `tests/test_auth.py`. |
| IMAP waits initially held the global installation lock. | A slow or unavailable mailbox could delay emergency stop and other users' work. | Network retrieval occurs outside the transaction. A worker checks the job lease, owner profile, system and broker controls again before recording anything. A network operation already in progress may still complete. |
| A subject-only inbox search could fetch another adult's mail on a shared account. | The worker could acquire unrelated bodies before discovering a mismatch. | Polling requires an active configured case, distinct alias and scoped header checks before the full message. A late pause or alias change blocks ingestion. See [mail operations](../operations/mail.md) and `tests/test_mail.py`. |
| MIME text traversal could enter forwarded attachments, and malformed subject parsing could interrupt a whole batch. | Unrelated content could influence categorization or prevent review. | The parser skips attachments and nested messages, bounds part traversal and isolates header parse failures. Classification never creates an authorization, follows a link or marks a case verified. |
| Retention originally ignored suspended or unconsented profiles. Concurrent deletion and job completion also had inconsistent lock order. | Withdrawn data might persist unnecessarily or erasure could fail under contention. | The scheduler retains local expiry work while a profile is inactive. Global stop still halts cleanup. Profile erasure and worker completion take the installation lock before dependent rows. Database cascades are exercised by `test_deletion_cascades_profile_data_only`. |

## Enrollment and identity follow-up

The updated household policy requires TOTP before an account can open data or enable processing. Initial sign-in permits only the session summary, logout, password change, authenticator enrollment and emergency stop. Even an administrator cannot resume in that state. The recovery CLI requires an existing emergency stop, removes sessions and requires the adult to enroll again. The isolated demonstration retains its synthetic sign-in. The standard household state and identifier-edit responses omit vault values. The owner can request a separately audited vault read. Identifier updates must include the current policy version and are rejected on concurrent changes.

Three focused tests in `tests/test_auth.py` exercised these changes with the full application in household mode on temporary SQLite, synthetic accounts and a TestClient HTTPS origin. A first run rejected inherited demo-only recurrence as intended. The household fixture now explicitly disables discovery and recurrence. All three follow-up tests passed. This was a functional regression exercise by the implementer. See [the separate identity review](auth-review.md) for the earlier independent assessment.

## Boundaries inspected

- **Authentication and delegation.** Argon2id with 64 MiB memory and three iterations, required household six-digit TOTP with time-step replay prevention, credential rotation, opaque session cookies, independent CSRF proof and exact origin and host checks. Owner predicates apply even when the reader is an administrator. A grant is explicit and read-only. The integrated API test checks the redacted response, blocks attempted mutations across major routes and repeats the read after revocation using the existing cookie.
- **Evidence and authorization.** Case snapshots bind state dimensions, owner, broker, case and sequence through authenticated encryption. Detailed history is redacted for delegates. A human statement, imported claim, broker message or failed parser cannot establish independent absence. Authorization checks compare the reviewed workflow revision, observed listing generation, controller scope, current field choices and approval token. The controller ledger prevents duplicate simulated submissions.
- **External content.** The development-only browser harness uses an offline Playwright context, disabled JavaScript and service workers, exact destination and field checks, intercepted requests and input masks. The test compares screenshot bytes from two synthetic identities. This is a controlled form exercise. It does not provide a hardened production browser sandbox. No live browsing adapter should inherit unrestricted networking or application secrets.
- **Data ingestion.** The API accepts bounded tables and inert grayscale pixels. Raw PDF or PNG processing belongs outside the API in the isolated converter. Uploaded claims remain encrypted separately from case evidence. The reviewed rights module creates owner-controlled drafts and calendar estimates. It cannot grant new rights or dispatch.
- **Operational controls.** The installation sentinel checks the configured key and synthetic mode. The logical archive uses a distinct Fernet key and omits web sessions. Restore requires empty migrated tables, removes delegations, invalidates profile authorizations and activates the emergency stop. SQL timestamps and broker IDs remain visible to database operators.

## Evidence and limits

The following targeted commands passed during review on temporary SQLite databases, using generated credentials, synthetic subjects and local browser fixtures.

```sh
.venv/bin/pytest -q tests/test_auth.py tests/test_identity.py tests/test_cases.py
.venv/bin/pytest -q tests/test_commit_boundary.py tests/test_migration.py tests/test_rights.py tests/test_matching.py tests/test_workflow_browser.py
.venv/bin/pytest -q tests/test_mail.py tests/test_scheduler.py tests/test_auth.py tests/test_identity.py tests/test_commit_boundary.py tests/test_backup.py
```

The three groups passed 67, 83 and 98 tests respectively. Groups overlap and were run as changes landed. The test runner warned about Starlette's transitional HTTP client dependency. Use the final build's test report for release-wide counts. No live service, real mailbox, real document export, actual broker or personal data was used.

A host administrator can ultimately recover plaintext. Metadata, browser memory, already viewed screens, a mailbox provider's copies and old backups have independent risk. Configure private TLS, device locks, separate accounts and MFA, retain only necessary identifiers and keep backup keys offline. Rotate credentials and reconcile any prior revocations after restore. A seized unlocked device, malicious operator, poisoned dependency or copied backup with both keys is outside application-level isolation. No real-world efficacy or protection against those conditions is established. See [privacy impact](../privacy/impact.md) for retention and withdrawal limits.

## Final operations review

A separate reader reviewed the provisioning helper, restore tooling and TLS integration harness. The changes after that review include the following safeguards.

* Detect both retained volumes and existing containers before startup and migrations. A prior `down` may leave household data in place. The restore test double also checks unsuccessful Docker inventory queries and an unexpected bind mount.
* Reserve a separate image tag for the synthetic build. The optional build CA path uses the same demo tag as Compose.
* Reject optimized Python when running the browser and household acceptance scripts. Omitted assertions could otherwise make a failed exercise look successful.
* Verify existing operator-owned secret file modes, links, encoding, decoded encryption key size and independence. Avoid creating missing credentials in an existing set. Fresh database credentials during restore require both existing keys and the explicit recovery option.

A local privileged operator can still replace files or change volumes after inspection. Use a trusted host and exclusive project access during commissioning, upgrade and recovery. Recovery requires the original keys. An empty replacement directory is indistinguishable from a first installation.
