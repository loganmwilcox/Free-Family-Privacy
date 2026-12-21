# Independent review of identity and session controls

Reviewed 2026-12-21 during Phase 1 development by a separate engineering track from the authors of the authentication code. Scope covers `app/auth.py`, `app/identity.py`, `app/config.py`, `app/crypto.py`, the FastAPI request boundary and the use of profile and session checks in case, import, scheduler and rights paths. This is a defensive code review and local regression exercise. It does not certify a deployed host, browser sandbox, mail service or external broker.

## Findings and disposition

| Risk | Finding | Resolution and evidence |
|---|---|---|
| High | A transaction dependency that exits after sending HTTP success can acknowledge a stop or revocation that subsequently fails to commit. The installed FastAPI request handler closes its request stack after sending the response. | Changed session dependencies throughout the API to function scope. `tests/test_commit_boundary.py` injects a failure between flush and commit. The failed stop returns 500 and leaves the previous setting intact. A subsequent stop succeeds. Failed sign-in persistence returns no session cookie or CSRF token. |
| Medium | Periodic delegated-profile refreshes fetched application state, renewing the idle timeout with no human input. | Excluded session checks and delegated state polling from activity renewal. Both polling tests in `tests/test_auth.py` passed. |
| Medium | Excluding suspended or unauthorized profiles from all scheduler work could retain expired evidence indefinitely after consent withdrawal. | Scheduler now permits local retention work while a profile is inactive. In a separate in-memory exercise, a newly suspended, unauthorized synthetic profile received only a retention job. The job removed a 180-day-old report under the 90-day policy. A global emergency stop still halts scheduling. Profile deletion remains a separate owner action. |

## Controls examined

- Accounts are provisioned locally. The server hashes passwords with Argon2id, limits concurrent hashing, persists failure counters and uses an encrypted TOTP secret. A conditional database update records the accepted TOTP time step. Enabling a factor and changing credentials rotate sessions. The household API now blocks disabling MFA.
- Opaque server-side session handles are stored as digests. HTTPS uses a host-only secure, HttpOnly, SameSite Strict cookie. An exact configured origin and a single session-specific CSRF token protect authenticated POST operations. Invalid requests and model errors return generic messages. The origin must be preserved correctly at the household TLS proxy.
- Access checks distinguish profile ownership from a limited sharing grant. No administrator exception grants access to another adult's vault. The state API withholds identifiers, raw evidence, approvals, mail, imports, jobs and reporting details from a delegate. Shared summaries intentionally reveal the profile label, broker identity, status, timing and history categories. Explain that scope before sharing.
- Profile vaults are encrypted with the owner, row and purpose bound to the encryption context. Cross-profile envelope substitution is covered in the identity tests. Policy version increments on consent, suspension and identifier changes. Profile erasure requires reauthentication and starts a new empty, unauthorized profile. A separate audit trail and pre-existing backups can outlive that erasure.
- Demo and household identity modes are separated in queries and checked against installation state. Never enter actual identifying details in a demo. A person can still paste personal information into general text fields. The number checks are best effort and cannot classify all documents, secrets or formatted identifiers.

## Verification performed

Ran in an isolated Python environment, using the test suite's synthetic identities, ephemeral encryption keys, temporary SQLite databases and in-process TestClient.

```sh
python -m pytest -q --tb=short tests/test_auth.py tests/test_identity.py tests/test_commit_boundary.py tests/test_migration.py tests/test_cases.py
```

The final focused run passed **113 tests**, with one Starlette TestClient dependency deprecation warning. An earlier run while catalog files and pins were changing failed closed on a checksum disagreement. The final run used the aligned catalog and checksum pins. The new transaction test file passed Ruff lint and formatting checks. The count is a subset of the application suite and must not be added to its totals.

## Implementation follow-up

The original review identified access prior to MFA enrollment and inclusion of every vault value in the standard state response. The authentication implementer subsequently added mandatory household enrollment, operator recovery tests, minimized vault reads and optimistic concurrency checks for identifier edits. The test suite covers the restricted session before enrollment, required fresh codes, post-reset re-enrollment, denied MFA removal, administrator stop without resume authority, explicit vault loading and rejected stale edits. The three household follow-up tests passed under an isolated HTTPS TestClient configuration. These later fixes are developer-tested, pending a separate review of deployed behavior.

## Remaining concerns before sensitive use

1. Protect first sign-in and any reset handoff. A person with the initial password could enroll their own device first. Verify a fresh two-factor login before using real identifiers. Recovery through the local reset-access command requires an emergency stop and is audited. Verify the affected adult independently before any reset.
2. The account lockout response and duration can reveal that a known handle is currently locked. Rate-limit login attempts at a trusted private ingress too. Local account handles, operational metadata and record relationships remain visible in database metadata. Use aliases and encrypted host storage.
3. An explicit vault view sends decrypted identifiers to the authenticated owner. Case and import surfaces also carry sensitive information. Keep the browser and host trusted and the device locked when unattended. Server revocation cannot retract information already viewed or saved by a delegate.
4. Trust in the application host and key operator remains essential. There is no independent guarantee against malicious privileged database and application administrators. Verify permissions on secret files, preserve application and backup key separation, and test restoration off the live installation.
5. The focused transaction exercise used SQLite and a forced pre-commit failure. A lost response after a successful external effect, concurrent production PostgreSQL behavior and operational ingress policy require separate validation. Continue to block real submissions until independently commissioned.
