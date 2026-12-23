# Invite an adult, share a checklist or authorize sending

## Invite someone

1. Sign in as the household administrator. Open **Settings → Invite an adult**.
   Enter your password and a fresh authenticator code. Wait for the next code
   if you just signed in.
2. Give the one-time code directly to the intended adult. The QR contains
   the code itself. Nobody receives an email. Anyone holding that code
   can claim an independent account for 24 hours. Revoke unused invitations
   in Settings, including any you may have exposed.
3. The invited adult opens this installation in a signed-out browser,
   chooses **Join with an invitation**, and enters the code and a local
   username. They set their own passphrase and pair their own authenticator.
   Pairing expires in five minutes. Restart pairing if needed. The invitation
   is consumed only when the account is created with a valid authenticator code.

Use separate browser profiles on shared machines. Keep the installation on
loopback or use [private HTTPS](../deployment/install.md) for other devices.
The invitation grants no access to other adults. The existing interactive
`docker compose exec api python -m app.cli create-user NAME` also works.

## Give someone a checklist

On your own active profile, choose **Family → Checklist managers → Share
checklist**. Confirm the recipient's exact local username and enter your
password and a new authenticator code. Save the private stop code separately.
You can see the recipient and expiry in Family. Codes appear only once.

The recipient can open **My household → Manage checklist** for your username.
They see the sites, completion dates and next checks. They can mark quick
opt-outs done or reopen them. Agree on what happened before recording it.
A check reflects a person's report. It cannot verify removal. The hints on
the cards come from existing guide notes and may change at the site.
Watch for paid report offers and subscription prompts.

This permission lasts 365 days at most. It cannot open the vault, official
filings, dependent records, mail, cases or browsers, or approve actions.
Read-only case sharing is controlled separately. Each adult approves their own
requests. The installation administrator receives no automatic access.

* Choose **Revoke checklist access** in Family or **Stop checklist sharing
  with a code or revoke sending** on the sign-in page. The signed-out form never confirms which
  codes exist. Check Family to confirm revocation. The next server request
  from an already-open tab is checked again. Previously displayed information
  cannot be recalled.
* A temporary pause suspends updates. Withdrawal of processing consent
  revokes outgoing checklist grants. A stop code ends just one permission.
  Use the existing pause or emergency stop to halt your own approved work.
* Resetting access removes the affected account's pending invitations and
  incoming and outgoing checklist grants. Backups omit both tables. After
  [recovery](recovery.md), issue new invitations and permissions as needed.

For a minor's confirmed public listing, use the separate
[guardian review](../privacy/dependents.md). No bulk requests are available.

## Authorize an adult to send a plan

Both adults need their own active profile and authenticator. Choose someone
you trust with the contents of the letter, your sending address and the list
of recipients. Check whether each recipient accepts an agent and what proof
it needs. A printable permission slip is available for you to sign and share
yourself if needed. The app does not verify legal authority or attach the slip.

1. **As the owner**, connect your mailbox and pause any active mail plan.
   In **Autopilot**, select **Authorize another adult to send this plan**.
   Enter the other adult's exact local username and their name for the letter.
   Choose a pilot or recurring plan. Review the wording, your jurisdiction,
   personal details, recipients and timing. A delegated plan cannot add future
   recipients or use automated challenge assistance.
2. Confirm with your own password and a fresh authenticator code. **Grant
   sending permission** replaces any previous offer. Save the private stop
   code now. It appears only once and stays off the printed slip. The named
   adult can now read the plan. Delivery waits for their acceptance.
3. **As the named adult**, open **Family → Authorized agents → Review sending
   plan** in your own account. Check the letter, recipients and your name.
   If anything is wrong, have the owner revoke and replace the plan. To accept,
   confirm your identity with your password and a fresh authenticator code,
   then choose **Accept and start sending**. The courier can now deliver
   through the owner's mailbox while both adults are signed out.

This permission lasts up to 365 days from the owner's grant. It gives no
access to the vault, mailbox credentials, reply history, dependent records
or California filings. The owner handles replies. Each letter identifies
the agent and consent date. Changing approved details or reconnecting a
mailbox can require both adults to review again. No live web form is
currently qualified for an authorized agent.

**To stop sending**, the owner can use **Family → Authorized agents → Revoke
sending**, even for a pending offer. Without signing in, open **Stop checklist
sharing with a code or revoke sending** and use the sending code. Check Family
after signing in to verify the result. The checklist has its own stop code.
The courier checks authority before delivery. Mail already handed to the
server cannot be recalled. Reconcile any uncertain attempt before retrying.

### Share an inbox with distinct addresses

Separate mailboxes give each adult more privacy. Anyone with access to a
shared mailbox can read all its mail outside the app. Only use this option
if your provider accepts plus addresses for both sending and receiving.

Each adult selects **Use a shared household inbox** when connecting mail.
Use a different alias for each person, such as `house+one@example.org` and
`house+two@example.org`. Both log in to the provider as `house@example.org`.
Each profile stores its connection separately. A reply needs the exact
recipient alias and the matching request reference. Letters set Reply-To to
the alias, since some providers rewrite the sender to the login address. Check the inbox manually
for replies that omit either one. Shared inboxes cannot confirm web visits.

## Record a California DROP filing

File through [California DROP](https://privacy.ca.gov/drop/) yourself if
eligible. In **Autopilot**, choose **Record filing** and confirm the date.
The reference is optional. Never enter an access credential or ID document.
The app encrypts the date and reference locally and includes them in encrypted
backups. The timing of reminders can reveal the approximate date. There is
no automatic lookup or filing with the state.

* The Action Center prompts you to check status 45 calendar days later and
  review listings at 90 days, at 9 a.m. Pacific time. These are personal
  reminders. A filing alone proves neither deletion nor a deadline violation.
  Review the [official service](https://privacy.ca.gov/drop/) and California
  Civil Code § 1798.99.86 for the applicable rules.
* To exclude registered email contacts, choose recurring coverage and
  California in the approval form. Select the DROP option, review the
  remaining contacts, and approve the revised plan. Select another group if
  you want to keep sending email. The exclusion also applies to new registered
  contacts, reminders and fallback mail. It leaves separate web visits and
  guided checks alone. It does not apply to a supervised pilot.
* Saving a filing leaves ordinary mail approvals unchanged. Changing or
  deleting a filing blocks a plan that uses that record until you approve
  a new plan. Removing the local record clears the reminders. Your request
  with the state is unaffected.
* After day 90, use **Draft a complaint** only if you have checked that the
  listing is still visible at a listed registered broker. Review and complete
  the draft yourself. The regulator decides coverage. Nothing is submitted.

## Check your installation

From the installation directory run `./tools/doctor.sh`. It checks ownership
and modes of the secret files, host clock synchronization when available,
and Compose health for the database, API, worker, courier, renderer and relay.
It then calls `docker compose exec -T api python -m app.cli doctor` to check
configuration, migrations, worker heartbeat, database clock agreement,
application disk space and recent backup activity.

A FAIL returns a nonzero exit code. Check the named component first. For
migration problems, keep the original keys and follow the
[recovery guide](recovery.md). Do not create replacement keys for an existing
database. A WARN may reflect a disabled optional service or a host that does
not report time synchronization. Check automatic time on the host and phone
if authenticator codes fail. An audit entry in the past 48 hours shows that
a backup ran. Verify an archive with a separate restore drill. Disk checks
cover the application filesystem, which may differ from the backup volume.
