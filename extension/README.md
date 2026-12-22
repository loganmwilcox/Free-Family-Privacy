# Browser helper

The extension can run a pinned visit in your own Chrome profile or fill one
email for a manual task. A website can read a field as soon as it is filled.
Only PeopleConnect's email verification request has a page-checked recipe.
Completing that request leaves suppression to you.

## Install locally

Open `chrome://extensions`, enable **Developer mode**, choose **Load unpacked**
and select this folder. Use a separate private profile. Only local browser tests
with synthetic data have run. Unpacked installation was blocked by administrator
policy on the development machine. Toolbar behavior and Firefox remain untested.

## Controller ownership

Only one controller may review or run a visit at a time. Finish or stop it
before opening another. If a controller tab closes abruptly, the next review
in that browser session cleans up its visit tab, temporary rules and newly
requested permissions before pairing. Check the dashboard before retrying
an interrupted submission. After an abrupt browser exit, review any remaining
site access in Chrome's extension settings.

## Run an approved visit

1. Sign in to your household dashboard. In **Action Center → Browser tasks**,
   select **My Chrome extension**. Review your details, hosts, terms and purpose.
   Approve the 15-minute visit and copy its Chrome code.
2. On the dashboard tab, open the extension and choose **Run an approved visit
   from this dashboard**. Verify your dashboard address, paste the code into
   the controller and choose **Review visit**. Clear the clipboard.
3. Check the named hosts and choose **Allow this site and run once**.
   Keep both tabs open. A visible third tab can enter approved details, accept
   the displayed terms and submit. Handle challenges there.
4. Choose **Stop visit** in the controller or **Stop active visit** in the popup.
   If interrupted, also revoke in Browser tasks and remove any remaining host
   permissions in Chrome. Check your inbox before retrying.

The controller uses active-tab access to the signed-in dashboard. It checks a
bundled digest and obtains a new ticket for each step. Chrome requests optional
permissions for that recipe and applies temporary network rules to the visit tab.
An existing extension, browser sync or another tab can still see or retain data.
An external result never qualifies a recipe.

## Fill a single email manually

1. Confirm your own original listing in **Exposures**. In **Family**, allow one current email for discovery. Resolve overlapping mail first. Open **Action Center → Set up browser tasks**, keep **Me, with an optional form helper** and choose **Send removal requests**. Select the sites, review the destinations and details and authorize the session.
2. Select **Start next task**. When ready, release the email for this form. Open the approved page and choose **Copy for browser helper**. If you cannot proceed, record the uncertainty and check what happened before retrying.
3. Open the extension on that exact page. Paste and choose **Load**. Clear the clipboard, including any history or synchronization. Check the selected email. Choose **Fill this page** once. If the page has moved, needs sign-in, uses a different form destination or asks for additional information, stop and review it yourself.
4. Check every field, including outlined fields. In this mode the helper never submits, consents or solves a challenge. Record the outcome in Action Center. Use **Delivery uncertain** if a request might have gone through. Continue with the next task. A reported submission schedules another check and never proves deletion.

## Boundaries

The current package carries one email, one exact HTTPS URL and at most three minutes of use. A visible empty field must belong to a single same-destination POST form. Password prompts and form overrides prevent filling. The extension checks the URL again inside the active tab. This action uses only the active page and a copied package. It cannot authenticate pasted text or detect a stop after copying. Accept packages only from your own signed-in app.

A successful fill clears the stored package. Expiry is checked on use. **Forget my details** clears it immediately. Other copies may remain on the clipboard, on the page or in browser history. Closing the browser ends session storage. Older package formats no longer load.
