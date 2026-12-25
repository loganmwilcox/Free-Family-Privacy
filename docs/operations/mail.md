# Private correspondence

For normal household onboarding use [Autopilot mailbox setup](autopilot.md#mailbox-setup). This page describes the separate operator-configured case reader. Its file settings do not apply to the dashboard connection.

This page covers replies to manual cases. Automatic requests and replies are described in [Autopilot](autopilot.md), which uses its own mailbox connection.

## Local workflow

Open a case as its owner and choose **Correspondence**. Preview generates a voluntary inquiry, local case reference and threading ID. The household draft has no prefilled recipient and includes no vault identifiers. Never paste identifiers into an unsolicited message. Check the controller's official instructions independently. Unverified directory contacts are unsuitable for dispatch.

For local review, choose an exported RFC 5322 message in `.eml` format. Keep the original in the dedicated mailbox. Upload only correspondence about your case. The service reads a bounded message, classifies the subject and supported plain text locally, and creates an owner task. It stores an encrypted summary and SHA-256 digest for deduplication. It omits the original subject, addresses, free-form body and attachments. Identical bytes for the same profile and case create one review task while the digest remains stored. Re-encoded copies may differ.

- **Correlated unverified** means the alias, expected sender, case reference and active workflow state agreed. It does not establish delivery, authenticity, deletion or suppression. A sender can forge headers.
- **Quarantined** covers unsupported relationships, mismatched headers, missing sender configuration and attachments. Verify the original independently. Absence of an item does not indicate a successful removal.
- A confirmation request can create a timed review task. The date and an explicit hour window in the message provide an estimate. A claimed expiration, a missing time zone or a misleading timestamp always warrants manual review. Never provide identification documents, verification answers, passwords, payment or recovery codes through the application.
- The parser never follows a URL, renders HTML, executes an attachment or approves disclosure. A manual task cannot itself confirm removal. No SMTP delivery, automatic confirmation, OAuth sign-in or incoming sender authentication service is enabled.

The synthetic demo accepts local fixtures only. Its fictional email workflow uses `privacy@beacon.test` and `avery@example.test`. There is no live mailbox.

## Optional IMAP polling

The supplied Compose worker is on an internal network. It has no configured mailbox or path to public mail services. Leave that isolation in place during development. A separate household commissioning review is necessary before granting the worker narrowly restricted outbound access. Do not give the worker unrestricted egress. The following is the supported configuration contract for an independently controlled deployment.

1. Obtain explicit consent from the affected adult. Use a dedicated account per adult when available. Separate aliases on one account reduce mix-ups but may give the underlying credential access to multiple adults' mail. The application selects the inbox read-only. Provider-side access restrictions and credential rotation remain the operator's responsibility.
2. Use an operator-owned JSON secret outside the repository. Limit read access to the worker account and the administrator. Give the worker the mounted path through `FP_MAIL_FILE`. Do not place mailbox passwords in environment variables, CLI arguments, application configuration checked into Git, chat or support bundles. Leave `FP_EMAIL` and `FP_CONFIRMATIONS` disabled. Those flags concern outbound actions.
3. Use one top-level object keyed by each owner's **profile UUID**, separate from their account ID. Obtain this from the owner's own authenticated profile response, without copying the full response. Do not use display names or bearer tokens. Each value has the fields below.
4. If a reviewed deployment supports the connection, confine egress to the chosen mail service over implicit TLS on TCP 993 and necessary DNS resolution. The configured hostname must resolve exclusively to globally routable unicast addresses. The client connects to a resolved address and validates the certificate against the configured name. IP literals and private servers are unsupported. A provider must support standard IMAP LOGIN over TLS with an appropriate dedicated credential.
5. Restart the worker after configuration changes and inspect Monitoring. Keep the API separate from the mailbox credential. Without access to the mapping, manual uploads in the API remain quarantined. Removing the configuration or revoking provider access stops polling. Revoke delegated access separately when appropriate.

| Field | Accepted value |
| --- | --- |
| `host` | Operator-reviewed public DNS hostname without a scheme, path or port |
| `username` | Dedicated ASCII login, without spaces, quotes or control characters |
| `password` | Printable ASCII app credential stored in the protected file |
| `alias` | One distinct ASCII recipient address per profile. No display name, quoting, wildcard or multiple addresses. |
| `senders` | Object mapping each reviewed broker ID to one exact expected sender address. Missing mappings disable polling for those brokers. |

## Processing and limitations

A configured worker schedules inbox checks every 15 minutes. Before connecting, it verifies installation mode, global stop, owner consent, suspension, broker pause and at least one active configured case. Eligible cases are submitted or awaiting verification. A connection in flight can finish after a stop. The worker checks authority again before fetching a body and before storing a result.

Search is limited to the selected alias, the profile's retention window and either the case tag `[FP-<case UUID>]` or a reply to the exact draft Message-ID. The provider can observe the login, alias, search conditions, timestamps and network address. Blocks of up to 25 recent matches are inspected header-first. Full messages require an exact alias and unambiguous active case. Sender, Reply-To and Sender-header mismatches lead to quarantine. HTML-only content, unusual encodings, missing tags and high-volume mailboxes may need manual handling. There is no durable IMAP cursor. Older results can fall outside the latest batch.

The limits are 512 KiB per message, 16 KiB of headers and 25 MIME parts. The worker stops starting retrievals after a 90-second budget. Individual socket waits use an eight-second timeout. Provider behavior, DNS delays and currently running calls can extend wall time. A mailbox outage enters the scheduler's retry and quarantine path. Check connectivity and permission changes before retrying. Never send another request solely because a reply was missing.

`tests/test_mail.py` exercises local messages, scoped aliases, nested content, expiration, deduplication, privacy controls, a simulated outage and recovery through an IMAP test double. The suite blocks actual network calls. No live provider, mailbox or broker has been validated.
