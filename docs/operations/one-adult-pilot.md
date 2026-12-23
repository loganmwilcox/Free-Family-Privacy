# One-adult removal pilot

**23 December 2026 · Two limited request pilots. No qualified removal.**
Start with PeopleFinders. Spokeo is a separate alternative for a different
listing. The two contracts have controlled tests through the first write.
Neither can infer acceptance, follow the live email or qualify a full
workflow. The [product matrix](../brokers/wave-2.md) explains why. The
Intelius command requests a sign-in email only.

## Run a public inspection with no household disclosure

On a private Linux host with Docker Compose, from a checkout of this branch,
run `./setup.sh` and follow the local enrollment prompt. Use the existing
installation and its normal [update procedure](../deployment/install.md)
if already enrolled. Confirm `docker compose ps` shows the executor, relay,
renderer, worker and courier running. Use household mode, without a demo
overlay. From the same directory run **one** applicable command.

```sh
./tools/qualify.sh --inspect peoplefinders
./tools/qualify.sh --inspect spokeo
./tools/qualify.sh --inspect fastpeoplesearch
./tools/qualify.sh --inspect usphonebook
./tools/qualify.sh --inspect thatsthem
./tools/qualify.sh --inspect whitepages
```

Each command makes a single public GET through the release relay. The
networkless renderer inspects inert HTML, with no account, owner inputs,
followed redirect or submission. `form_observed` is a static match.
`unreachable`, `redirect`, `inconclusive`, any changed signal or a nonzero
exit means stop that pilot. Check access from the installation, compare the
original first-party controls and review the recipe before any further use.
Never force a form through a failed check.

## Run a single authorized listing request

Only the consenting adult can commission this limited experiment on their
own installation. It can send a real removal request. Review host, script,
terms and disclosure scope, back up, and rule out an earlier request as
described below. No provider, MCP session, extension or app mailbox
credentials are needed for this first write.

1. In the adult's MFA-protected account enable processing. In Family save
   exactly one first name, last name, city, two-letter state and accessible
   email. Resolve any ambiguity first. Keep the broker's exact listing URL
   private. Check the name and location on the record.
2. After a successful inspection open **Action Center → Browser tasks**.
   Use the corresponding product, enter its exact URL once and review the
   recipients. PeopleFinders requires its `/products/name` link with only
   firstName, lastName, city, state and a G-number id. Spokeo requires its
   `/First-Last/City/ST/pNUMBER` form. Unsupported shapes fail closed.
   Never edit a link to make it fit. Confirm the listing and approve one
   owner test. The local checks use name and location. Only the URL and
   email are form disclosures, alongside the site's own tokens.
3. With exactly one armed approval for that site, run **one** of
   `./tools/qualify.sh peoplefinders` or `./tools/qualify.sh spokeo` within
   24 hours. The application loads, checks, populates and submits the
   reviewed form. Watch Browser tasks for a genuine challenge. A changed
   form, provider write outside scope or new attestation stops the attempt.
   The terminal waits up to 30 minutes. A timeout does not cancel a send.
4. Read the fixed-code result in `evidence/SITE.result.json`.
   `dispatched` means the approved write received a transport response.
   Check the actual listing and verification privately. With a matching
   receipt, use **Report a matching receipt** to close only the reminder.
   No result from this pilot authorizes another send. If uncertain, leave
   the hold in place. Do not share correspondence, screenshots, tokens,
   private identifiers or the full URL in an issue or pull request.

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
