# One private qualification session

**25 December 2026 · Experimental.** Use a private computer and your own
adult profile. No real submission is authorized by downloading the software.
For a fresh checkout of this PR, run the following once in a terminal with
Docker and Compose available. An existing installation needs the
[upgrade and backup procedure](recovery.md) first.

```sh
git clone --branch codex/wave-three-qualification --single-branch https://github.com/loganmwilcox/Free-Family-Privacy.git
cd Free-Family-Privacy
./setup.sh
```

1. Create a local account at the prompt. Open the printed loopback address
   on that computer, sign in and pair your authenticator. Select **Start setup**
   and enable processing. Keep the recovery keys offline apart from backups.
2. In **Action Center → Browser tasks**, expand **Sites and results** to
   review destinations. Choose **Check public pages**. Weekly repetition for
   one year is optional and off by default. Public pages and listed script
   hosts can see your internet address. The check sends no listing or contact
   details. Leave Docker running. You may sign out and return later.
3. Only to send a real request, save one first name, last name, city,
   two-letter state and email in **Family**. A connected, tested individual
   mailbox can supply the email if none is saved. Within 24 hours of a
   matching inspection, choose **Review eligible requests**. Add up to four
   exact listings that you have privately checked are yours and have no
   outstanding request. Confirm each and review the sites, scripts and fields.
   Enter your password and a fresh authenticator code once. **Approve and send
   selected requests** queues the whole selection for the isolated browser.
   No terminal command per site is needed.
4. Return to the same panel for any human check. Completing a supported
   step resumes that case. Only a listing address, email and the approved
   site's own form tokens can be submitted. A form or network change may
   stop the pilot before dispatch. Sign-in at PeopleConnect is separate.
   These two pilots cannot yet handle a real verification email. Check your
   inbox privately. Use **Report a matching receipt** only with evidence for
   that exact request. It closes a reminder and preserves the hold.

PeopleFinders needs an original `/products/name` address with firstName,
lastName, city, state and a G-number id. Spokeo needs its
`/First-Last/City/ST/pNUMBER` shape. Never edit a URL to fit. If no candidate
matches, the visit ends safely. No site-by-site investigations are required.
A separate [email pilot](autopilot.md) is available for general privacy
requests. Never use it to repeat an uncertain browser request.

**Dispatched** means a transport response. **Uncertain** means a write
may already have happened. Neither means acceptance or deletion. Resolve
uncertainty privately before another attempt. **Stop checks and related
pilots** withdraws future work in the session. It cannot recall a request.
A stopped check can restart after the 15-minute spacing period.

**Download redacted results** saves only product codes, manifest and workflow
digests, observations and attempt outcomes. It reveals which sites were tried.
Review before sharing. Never attach listing links, messages, logs, codes,
screenshots or credentials. There is no automatic upload.

[Mobile dry run](../images/qualification-mobile.png) · [Desktop queue](../images/qualification-desktop.png)
· [Current evidence and exact limits](../brokers/wave-3.md)

The remaining sections are for maintainers evaluating a *future* full
workflow. No shipped product has passed these prerequisites.

## Qualify a complete recurring workflow

This requires a separate reviewed revision and the following evidence.

### Before any full-workflow effect

1. Back up the intended installation with `./tools/backup.sh`. Protect the
   archive and both keys separately. Rehearse [restoration](recovery.md) in a
   fresh isolated project with processing stopped. Record the image, software
   revision and backup time. The backup cannot recall a request.
2. Obtain explicit authorization for **one adult, one product, one exact
   listing, one attempt**. Use that adult's MFA-protected account. Confirm
   control of the mailbox and the listing with corroborating identifiers.
   Resolve namesakes, other household members and previous attempts locally.
   Exclude dependents, related products, recurring work and alternate sends.
   A conflicting case or missing evidence stops this pilot.
3. Independently review the current controller, product, jurisdiction, policy
   source and date, purpose, controls, scripts, networks, positive and negative
   receipt semantics, and the dated workflow revision. Establish the exact
   request method, path, field names, issuer, authenticated sender address,
   subject, message instructions, verification host/path, lifetime and final
   success signal. Obtain a separate review of any second form. A directory
   contact or a mock receipt cannot establish these facts. Check the provider
   strips forged authentication headers. A preference for manual entry alone
   changes nothing.
4. Rehearse the exact reviewed contract with synthetic data over local TLS,
   including denial, ambiguous mail, drift, expired authority, a dropped response
   and revocation. Verify [renderer isolation](reviewed-removals.md), certificate
   checks and the emergency stop. Record the recipe digest, review expiry and
   rollback image. Confirm a second reviewer agrees with the intended operation.
   No fixture definition belongs in the installation.
5. Only after separate approval, review the following effects in **Action
   Center → Browser tasks**. Compare the screen with the reviewed contract and
   the exact listing. Choose the isolated local browser. Keep optional cloud,
   challenge assistance and other clients off for this trial. Never type a
   password, telephone code or identity proof into a removal form.

| Effect | Expected disclosure and evidence to check |
| --- | --- |
| Open the reviewed page | Public network address, user agent and only reviewed site resources. Confirm all script origins that may see entered values. |
| Resolve the check | Allow the site's normal automatic pass. If a real human step remains, the adult handles only that step on the trusted page. Stop on a new attestation or access requirement. |
| One removal POST | For the candidate, the exact listing URL and contact email only. Check the final destination and method. A submitted request remains pending if verification is required. |
| Check the dedicated mailbox | Use the approved connection and recipient. Require one in-window, authenticated, unambiguous removal message for this visit. A login, reset or code stays with the owner. |
| Follow up once | The reviewed host sees a one-use token and any same-grant site state. Only a separately reviewed, previewed form may post again. Unexpected form or redirect means stop. |
| Record the result | Confirm the exact terminal response, the covered listing and the product. Separate a broker claim from an independently observed result. |

## Run only after the prerequisites pass

Read the field-by-host preview, terms and deadline. Approve one owner test
with MFA. This arms the visit for up to 24 hours. A trusted operator then runs
`./tools/qualify.sh SITE` **once** with the reviewed site ID, on that installation.
This command can send a real request. Never substitute the sign-in recipe,
an example, a draft or a guide. Watch the qualification and keep the approved
mailbox available. The command waits up to 30 minutes. Its timeout does not
cancel work or renew the grant. Check the original step and the shorter of
the message and grant deadlines before any action.

Use **Stop and revoke** for the visit or the emergency stop for the whole
installation. Pause the broker before investigating a changed destination,
identity demand, unexpected receipt, or ambiguous result. Never route around
that stop. The next effect must fail its authority check. A request already
released can still arrive. A client holding an exported packet would also
need to be stopped separately.

## Reconcile before retrying

Keep a possible send on hold. Check the original request time, the correct
product and listing, mailbox receipt and the provider's own status privately.
A lost receipt, a used link, a closed tab, a scanner visit or a worker restart
does not justify a new POST or opening the link again. Leave unresolved cases
held, including after restoring from backup. If evidence proves no dispatch,
review a new narrowly scoped attempt separately. Never edit the database to
clear a hold. There is no general automatic resolution for an uncertain v2 visit.

In a private local record, use an opaque case reference and separate UTC entries
for approval and expiry, outbound field **names** and recipients, dispatch,
actual response and affected product, human step and active seconds, mail
authentication and correlation, link use, final confirmation, exceptions and
stop or revocation. Record original URL observations on two healthy visits at
least 48 hours apart. Require fresh independent discovery as well before
claiming broader absence. A search miss, challenge, outage or ambiguous page
is inconclusive. Keep paid visibility unknown. Record returns separately.

## Promotion and rollback

Review the private outcome with the adult. A local result under `evidence/`
contains only fixed codes. Check that the site, qualification mode, digest,
step count and terminal signal match exactly. For an email continuation require
`confirmed`. Never publish household material. Only promote the proven operation
and exact revision through a separate reviewed release, with its review and
expiry dates. No automatic remote installation. A different recipient,
disclosure or recipe needs new evidence and current authority.

To withdraw a revision immediately, pause the broker and revoke the visit.
For a maintained build add the site-specific `app/catalog/web/SITE.disabled`
marker or remove the qualified result and rebuild through normal review.
The marker blocks qualification as well as standing work. After review expiry
the revision is ineligible. Restore the last known good image with processing
stopped, reconcile effects since the backup and verify isolation before
resuming unaffected work. No success-rate inference follows from one pilot.
