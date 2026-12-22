# Browser helper

Use this optional extension to enter one approved email on a reviewed opt-out page. The website can read the email immediately. Check the address, form and provider rules before filling anything. You handle verification and submission.

## Install locally

In Chromium, open `chrome://extensions`, turn on **Developer mode**, choose **Load unpacked** and select this folder. In Firefox, open `about:debugging#/runtime/this-firefox`, choose **Load Temporary Add-on** and select `manifest.json`. Firefox removes temporary extensions when it closes. Only Chromium with simulated browser APIs and fictional forms has been tested. Actual toolbar operation, Firefox and live forms remain unqualified.

## One site at a time

1. Confirm your own original listing in **Exposures**. In **Family**, allow the one current email for discovery and the chosen broker. Resolve overlapping mail first. Open **Action Center → Set up browser tasks**, choose your browser and **Prepare a removal**. Select the sites, review the destinations and details and authorize the session.
2. Select **Start next task**. When ready, release the email for this form. Open the approved page and choose **Copy for browser helper**. If you cannot proceed, record the uncertainty and check what happened before retrying.
3. Open the extension on that exact page. Paste and choose **Load**. Clear the clipboard, including any history or synchronization. Check the selected email. Choose **Fill this page** once. If the page has moved, needs sign-in, uses a different form destination or asks for additional information, stop and review it yourself.
4. Check every field, including outlined fields. The helper never submits, consents or solves a challenge. Record the outcome in Action Center. Use **Delivery uncertain** if a request might have gone through. Continue with the next task. A reported submission schedules another check and never proves deletion.

## Boundaries

The current package carries one email, one exact HTTPS URL and at most three minutes of use. A visible empty field must belong to a single same-destination POST form. Password prompts and form overrides prevent filling. The extension checks the URL again inside the active tab. It has no host list, background process, network requests or connection to the app. It cannot authenticate pasted text or detect a stop after copying. Accept packages only from your own signed-in app.

A successful fill clears the stored package. Expiry is checked on use. **Forget my details** clears it immediately. Other copies may remain on the clipboard, on the page or in browser history. Closing the browser ends session storage. Older single-site packages have a short compatibility window after loading and can contain more details. Prefer a fresh reviewed package. Bulk packages are no longer generated.
