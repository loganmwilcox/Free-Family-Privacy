# Household privacy impact assessment

## Wave 3 disclosures

A dry run exposes the household IP address and request metadata to the public
destinations and conditional asset hosts shown before scheduling. Weekly
checking repeats that exposure for up to one year. Results and listing
approvals stay encrypted locally. The optional report still identifies sites
and outcomes. It contains no links, correspondence, identifiers, timestamps
or image data. Keep it private unless you choose to share it.

A real pilot shares the confirmed listing URL and email with that site.
Approved page scripts can see entered data. The broker, script hosts and mail
provider have their own retention rules. With Outlook sign-in Microsoft
receives device authorization, token renewal and mailbox requests. OAuth
permits broad inbox access and sending, even though the application opens
the inbox read-only. Use a dedicated account. Autopilot credentials are
excluded from new logical archives. Older backups and host snapshots remain
sensitive. A keyed record identifier can survive expiry to prevent repetition.
No paid AI service is required. A cloud model receives best-effort redacted
text only after separate opt-in. Consider names of relatives or unique events
sensitive even after redaction.

## Decision and purpose

Use this release for local evaluation with synthetic records and reviewed, deliberately selected input. The household owns the infrastructure. Each adult decides whether to store identifiers and whether to enable monitoring. The benefits are an inventory of claims, a review history, reproducible simulated workflows and an explanation of what was observed. Aggregating a person's address history, aliases and case activity creates substantial breach and coercion risk. Keep the household installation private and commission it separately from the synthetic environment. Do not treat this assessment as a legal opinion, consent for another person or permission for live submissions.

## Data flows and retention

| Information | Necessary purpose and controls | Retention or action |
| --- | --- | --- |
| Local handle, user ID, password, MFA | Use an opaque handle unrelated to names or email. The database stores the handle, a salted Argon2id hash, an encrypted TOTP seed after enrollment and a replay counter. Never submit recovery codes. | Account persists after profile deletion. Changing credentials or revoking sessions invalidates other sessions. |
| Authentication session | The client holds a random HttpOnly cookie. The database stores its digest, a separate CSRF token, timing metadata and any encrypted pending enrollment. The MFA seed appears in the enrollment response and must never be copied into logs or support messages. | The earliest of logout, 30 minutes idle, 12 hours absolute, rotation, revocation or session eviction. Enrollment expires after five minutes. Expired rows may remain until a later sign-in. |
| Display name, identity fields and time periods | Owner-controlled encrypted vault. Discovery use and a list of allowed broker IDs are separate per identifier. Both start disabled for newly added fields. A broker permission alone cannot initiate dispatch. | Until the adult edits or deletes the profile. Editing cannot retract an earlier disclosure or erase historical evidence automatically. |
| Listing, URL, matching and suppression evidence | Status dimensions and timing allow scheduling. Detailed evidence, including URL lists and proposal details, is encrypted with row and profile context. The matcher discards unmatched source fields. | Evidence is subject to profile retention. A dispute clears current listing details, while historical evidence may remain until expiry or profile deletion. Receipts and non-sensitive scheduling metadata can outlive expired evidence. |
| Export files and screenshots | The owner stages selected text tables. Preview may include unmapped columns, so remove unrelated or sensitive data first. Redact screenshots offline before conversion. An import cannot establish that a removal was verified. | Staged mappings expire after 24 hours. Cleanup requires the retention worker. Rollback immediately clears batch content and image while retaining a history entry. Delete original input and conversion files separately. |
| Mail and privacy requests | Dedicated, per-adult alias and configured sender expectations support correlation. The application stores classification results in encrypted payloads and a deduplication digest. Sender headers alone do not establish authenticity. Rights records track dates and status. | Mail summaries, reports, closed requests and completed tasks follow retention. Open requests and active tasks have operational value until closed. The original mailbox has its own retention rules. |
| Monitoring, audit and diagnostics | Event codes, opaque IDs, timestamps, broker IDs, status, job timing and errors support accountability. The database can reveal that a profile interacted with a broker even without decryption. | Profile-specific audit follows routine cleanup where a live profile exists. Account-level entries and orphaned audit IDs can persist. Avoid request or response capture, debug logs and analytics. |
| Agent sessions and leads | An optional agent receives page text and field names. Approved values go only to the confined browser. See [who can see what](agent-disclosure.md). Leads are encrypted case evidence. | Values are dropped when each task ends. Sessions last up to 30 minutes and are excluded from backups. The saved code file remains until `tools/agent.sh forget`, and is useless once the session ends. |
| Backups and local remnants | Encrypted backups and separately protected recovery material are needed for failure recovery. | Backup retention is independent. Remove stale backups, replicas, exports, local screenshots, clipboard contents and browser downloads according to household policy. |

The profile retention setting accepts 1–3,650 days and defaults to 90. Cleanup is asynchronous. Service downtime and processing stops can delay deletion. Review the worker status before relying on expiry. A shorter setting reduces stored history and can remove evidence needed for future comparisons. Document the household's choices.

## Consent and access

- Each adult gets an independent local login. A household password initially permits only enrollment, password change, session status, logout and emergency stop. Enroll a TOTP authenticator to access any household record. A new household profile begins without monitoring consent. Synthetic profiles are labeled and operate only in the separate demonstration database. Do not enter real information in the shared demo.
- Only the owner may load vault fields, edit identifiers, authorize a disclosure, import, manage permissions or erase their profile. The standard household state omits vault values. Loading the vault explicitly adds a view event. A stale identifier edit is rejected if the policy changed since loading. A human administrator has no automatic application access to the other adult's profile. A privileged host operator can read process memory or mounted keys. Use separate hosts if that trust is inappropriate.
- A grant names a specific household account. The recipient sees a display label, preferences, case status, broker names, event types and timing. This reveals potentially sensitive relationships. The recipient cannot see vault fields, matching signals, URLs, detailed evidence, approval tokens, mailbox summaries, imported records or action controls. Revocation takes effect on subsequent checks. Screens already visible, browser memory and screenshots cannot be recalled.
- Saving new discovery or disclosure choices, withdrawing consent or changing suspension increments the policy version. A reviewed action must still satisfy policy at execution. A shared address or surname does not authorize access to another adult's records.
- The completeness estimate measures three enabled signal groups. A name, a personal contact and independent corroboration can improve matching. The estimate is neither a confidence score nor a reason to disclose more. Prefer the least sensitive combination. A full birth date is optional and never required for the score.

## Minimization and withdrawal

1. Review the names, dates and identifiers locally. Use the minimum needed for a legitimate self-request. Add historical years only when relevant. Leave unnecessary broker permissions unselected.
2. Avoid full SSNs, payment card numbers, government documents, recovery codes, verification answers and data about unrelated persons. Input checks catch some obvious formats only. An encrypted field does not make prohibited information safe to store.
3. Revoke delegation and recurring consent where applicable. Suspend monitoring if a match appears wrong. Do not treat suppression, denied access or a failed check as proof of deletion.
4. Remove unnecessary identifiers or erase the profile using the owner's password and a fresh MFA code when enrolled. Erasure deletes the active profile and its dependent records using database cascades, then creates a blank profile without consent under the existing account. This is logical deletion. It does not sanitize disk sectors, database journals, snapshots, prior backups, audit identifiers, the mailbox or third-party systems.
5. After any restore, assume previous grants, old identifiers and pending work may have returned. Keep workers offline until revocations, deletion requests, the emergency stop and session state have been reconciled by the household.

## Residual risks and commissioning limits

Use device locks, a password manager, a separate TOTP device, encrypted volumes and restricted backup access. Exposure to browser extensions, shoulder surfing, malware, compromised operators, hostile documents and malicious upstream updates remains possible. Household MFA cannot be disabled through the API. Recovery from a lost device requires an emergency stop and a trusted operator using the local reset-access command. The operation clears the old factor and all active sessions for that account, resets its password and requires enrollment again. Verify the adult independently before handing off a new password. No commercial AI service, captcha solver or data broker is required for synthetic testing. Optional mailbox polling contacts the configured mail provider, which can observe the account and connection. Do not enable a network feature until its destinations, consent model, logs, credentials and revocation behavior have been independently reviewed. Treat external suppression efficacy, subscription-only visibility and production broker behavior as unknown.
