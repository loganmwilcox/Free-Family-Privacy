# Browser helper

Fills people-search opt-out forms with details you choose. You check the form, solve any challenge and submit.

## Install

Chrome, Edge or Brave: open `chrome://extensions`, turn on **Developer mode**, choose **Load unpacked** and pick this folder.

Firefox: open `about:debugging#/runtime/this-firefox`, choose **Load Temporary Add-on** and pick `manifest.json`. Firefox removes it when it closes.

## Use

1. In Family Privacy, open **Autopilot → Quick opt-outs** and choose **Copy for browser helper**.
2. Click the helper's icon, paste and choose **Load**.
3. Choose **Next site**, open the icon again on the page, review the ticked details and choose **Fill this page**.
4. Finish the form yourself. Tick the site off in Family Privacy.

## What it can and cannot do

- It works only on the page where you click its icon, and only if that site is on your opt-out list.
- It makes no network requests and does not talk to your Family Privacy server.
- Your details stay in session memory and are gone when the browser closes. **Forget my details** removes them at once.
- It never submits a form, ticks a consent box, answers a CAPTCHA, or fills password, payment or government ID fields.
- Phone, street address and birth date start unticked.
- It was tested on synthetic forms, not on the live sites. Some sites will need typing.
