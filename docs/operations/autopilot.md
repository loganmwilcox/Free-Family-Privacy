# Autopilot

## Mailbox setup

Start with a dedicated Gmail account where app passwords are available.
Enable two-step verification at Google, create an app password for this
installation, then enter it only in **Start setup → Connect a mailbox**.
Choose the provider and enter your address. The courier signs in to outgoing
mail, then opens the inbox read-only. It sends no test letter. One transient
connection failure retries after two minutes. A rejected credential needs a
new connection. The dashboard distinguishes outgoing, incoming and unsupported
inbox checks. Check junk folders and provider limits after an authorized send.

Choose **Supervised pilot** for a first session. Pick one to three relevant
filed recipients. Review the exact letter, scope and disclosures, confirm
any legal basis and approve. A separate recurring plan can handle later
rounds and reminders. No AI is needed. A provider accepting a letter cannot
prove delivery or deletion. A structured delivery failure for the correct
recipient still needs a trusted delivery-service identity. No live issuer is
qualified for automatic release yet. Ambiguous, delayed and reminder notices
cannot release the original hold. An uncertain send needs reconciliation.
Removing the mailbox stops new use. Also revoke the credential at the provider.

**Outlook.com is experimental.** The operator must register a public client
for personal Microsoft accounts with public client flows enabled. Add
delegated Exchange Online IMAP.AccessAsUser.All and SMTP.Send permissions.
Set only the public application ID in `FP_MICROSOFT_CLIENT_ID` in the
installation's private `.env`, then rerun setup. No client secret. Choose
Outlook.com in setup and use the displayed short-lived code at Microsoft's
device login only if you initiated it. Check the application, permissions and
your exact account. Enable IMAP in Outlook. The courier requests offline
access, renews tokens and uses XOAUTH2 on ports 993 and 587 with TLS.
Disconnect removes local tokens. Revoke consent at Microsoft as well.
No live grant or Outlook sender-verdict format has been validated. Reference
correlation does not give this provider automatic link authority.

Gmail, iCloud, Yahoo, AOL, Fastmail and Zoho have password presets. Other
public servers must support TLS on IMAP 993 and SMTP 465 or STARTTLS 587.
A custom host cannot declare its own trusted authentication results.
[Proton Bridge](https://proton.me/support/bridge-ssl-connection-issue)
uses a local endpoint and local certificates. It is unsupported. Do not
expose the bridge, relax address checks or disable certificate verification.
All provider results here are controlled. See the [trial report](../wave-3-results.md).

Autopilot emails removal requests, reads the replies and repeats. The isolated courier also handles separately configured AI and alert providers.

## Turn it on

`./setup.sh` enables it for new installations. On an older installation set these in `.env`, then run `./setup.sh` again.

```sh
FP_EMAIL=true
COMPOSE_PROFILES=autopilot,backup
```

Sending a broker request requires an adult to connect a mailbox and approve a letter in the app.

An owner can [authorize another adult](household.md#authorize-an-adult-to-send-a-plan)
to start that exact plan. Each adult confirms with their own password and
authenticator. The owner chooses the jurisdiction, mailbox, wording, schedule
and contacts. Only the named agent can accept. The courier rechecks both
accounts, the grant, expiry and the approved plan when claiming work and
again before delivery. A reminder keeps the original sender's authority.
If a send is uncertain, check the sent folder before taking any further action.

[Shared inboxes](household.md#share-an-inbox-with-distinct-addresses) require
a unique plus address for each adult. Check for unrecognized replies yourself.
An agent permission never authorizes future contacts or unreviewed forms.

**After upgrading**, review older grants that lack a mailbox connection revision. Those grants and replacement connections need new approval, even with the same email address. Unchanged current grants keep their authority. For recurring requests the review shows the repeat interval and whether future contacts can join. Future additions default to off. Even with that permission, changed contacts for known brands and changed membership are held. An unsent legacy retry requires a current approval for the same destination and brands.

The courier records intent, checks the current approval again after SMTP login and checks before sending message data. A lost acknowledgment, crash after intent or unexpected acceptance code blocks automatic repeats, including overlapping addresses. Check older cycles in **Needs you** and reconcile the original with your sent mailbox before marking it handled. Attempted, resolved and broker-reported counts never establish public absence. Discovery and monitoring tasks cannot enroll an adult in email. See [privacy operations](privacy-operations.md).

## Supervised pilot

Start with [guided setup](../privacy/onboarding.md). Choose up to three regulator-filed contacts yourself and inspect the actual letter for each. A pilot permits one initial removal and opt-out request per selected contact. Automatic reminders, repeat rounds, monthly summaries and new contacts are excluded. Review delivery and replies before choosing **Change** and authorizing any recurring coverage.

## What happens with recurring coverage

California residents who have filed through DROP can [record the filing and
exclude registered contacts](household.md#record-a-california-drop-filing).
Check the preview before approving. The exclusion applies to first messages,
repeats, reminders, new contacts and fallback email to registered addresses.
A changed filing requires fresh approval for a plan using that filing.
Separate web work and supervised pilots have their own approvals.

| When | What |
| --- | --- |
| Approval | One request per broker contact is queued, people-search sites first. You can optionally cite your state or regional privacy law. |
| Every day | Up to 40 requests by default, a few minutes apart. A new mailbox starts lower for the first days |
| Every 15 minutes | New replies are read, matched, sorted and summarized |
| 30 to 90 days without an outcome | One reminder in the same thread (30 days for EU, UK and Canada, 90 for Iowa, 45 otherwise) |
| On `Needs you` | An optional alert with a count only |
| Every 30 days | An optional summary to your own address, with counts only |
| 180 days after sending | A new request |

## How replies are matched

An email fallback must appear in the combined preview with its recipient
and products. The mail route must include the requested site, remain inside
its approved group and have separately reviewed evidence of the same action.
An old approval, changed contact, sibling-only route or a possible web send
cannot activate it. No bundled removal meets the qualification today. Changes
to the mail budget alone preserve unchanged visit authority.

A reply is matched by its `FP-` reference. If a ticketing system removed the reference, the app accepts the broker's own domain only when your mail provider recorded a DMARC or DKIM pass for it. Spam is matched by reference only. Mail that matches nothing is ignored.

If a reply was sorted wrongly, choose **Not settled** on a finished request. It waits for an answer again.

Partial replies and claims covering an unclear product at a shared mailbox
go to **Needs you**. Check the original message and record the result for
the named listing only. Keep siblings open. A portal referral or a question
does not authorize an additional send. For uncertain browser attempts follow
the [reconciliation procedure](one-adult-pilot.md#reconcile-before-retrying).

## Alerts

In **Autopilot → Alerts**, choose your everyday email, ntfy, Pushover, Discord, Slack or a webhook. Alerts are off until you choose and test a destination. The courier sends an immediate generic test when you save. The selected provider sees delivery metadata, timing and aggregate counts. A personal email destination is visible to your mail service. Never use a public topic.

- Everyday email goes out through the connected mailbox, only to the address you selected from your details. Editing or removing that address stops this channel. Recheck and test the address after upgrading from an older version, which bound only the field ID. Email cannot tell you that its own mailbox stopped working.
- Choose immediate reply alerts, a daily or weekly digest, or both. The digest is off by default. It counts open items due for this profile, including browser tasks waiting for you, needing attention or awaiting delivery reconciliation. It uses no broker names, personal details, task labels, agent output or links. Even in a shared household it excludes another adult's work.
- The first digest is due 24 hours or seven days after saving. Empty periods are skipped. The next interval runs from the last successful delivery or empty check. The courier sends at most one current digest after downtime. This schedule is separate from monthly Autopilot mail.
- Optional quiet hours use the time zone you confirm and can span midnight. The next digest time and quiet hours are encrypted with the owner's notification settings. Database operators can still see the provider, last attempt time, pending count and urgency flag. Routine alerts and digests wait for quiet hours to end. You may explicitly allow high-priority alerts for expiring confirmations during this period. Email text can be deceptive. Inspect the original message and sender before acting.
- Routine delivery attempts are at least 15 minutes apart. Failures keep the pending count or digest due for a later try. A lost acknowledgment can cause a duplicate generic alert. Profile and global stops, consent, configuration revision and the current channel must still allow delivery. A sent alert cannot be recalled. Replacing or removing the configuration discards queued alerts and digest timing. After restoring a backup, reconnect and confirm your choices.

## Browser helper

The [extension](../../extension/README.md) fills web forms that Autopilot cannot reach by email. You load it yourself. It works only when you click it.

## Optional AI reply assistant

Disabled by default. In **Autopilot → Optional AI reply assistant**, you can enable either a local **Ollama** model (nothing leaves your computer) or bring your own API key for **Google Gemini**, **OpenAI / ChatGPT**, or **Anthropic Claude**.

- Enabling a cloud provider requires explicit acknowledgment.
- Your name, email, phone number, and street address are removed before reply text is sent to a cloud model, along with links, dates and long numbers. This is best effort. A nickname or a relative's name can get through.
- AI sees only replies matched to one of your requests. It sorts them and writes a one-sentence summary. It cannot supply links or settle a request that local rules say needs you. It can never send mail, change disclosures, or bypass your stops. If the provider is unreachable, Family Privacy falls back automatically to local rules.
- Providers retire models. If yours stops working, type a current model name in the settings.
- Ollama runs outside the container. Start it with `OLLAMA_HOST=0.0.0.0` and block its port 11434 on your firewall for other devices, then use `http://host.docker.internal:11434`.

## What each status means

| Status | Meaning |
| --- | --- |
| Received | The broker acknowledged the request |
| Broker reported done | The reply says the data was deleted or suppressed. This is the broker's claim, not proof |
| No record found | The broker says it has nothing under your details |
| Needs you | The broker asks for something, such as a confirmation click or web portal submission |
| Declined | The reply says no. Use **Draft follow-up** to copy a formal appeal and find the right regulator |
| Undeliverable | The address is dead. You can manually **Retry** if you believe it was temporary |
| Delivery unknown | The connection dropped while sending. It is not resent in this round |

Replies are sorted automatically, so open the original in your mailbox before you rely on one. Search for the reference that starts with `FP-`.

## When it stops by itself

- You edited a detail that the letter uses. Review and approve again.
- Your provider refused the app password. Create a new one and reconnect.
- Your provider's daily limit was reached. Sending resumes after a day.
- You restored a backup. Reconnect mailbox, AI, and alert settings and approve again, because requests sent after that backup are unknown.

## Limits

- Links in replies are never opened automatically. The app shows one only if it leads to the broker's own site or a known privacy portal. Check the address before you click.
- An app password usually opens the whole mailbox. A separate address limits what it can reach.
- No live mail provider, cloud AI API, or broker was contacted during development. Automated tests use a local TLS mail server and mock provider transports.
- Autopilot approval is separate from the per-broker permissions on the Family page. Those apply to case workflows only.
