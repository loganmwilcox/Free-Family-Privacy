# Standalone removal planner

Use the static archive for a voluntary draft for one service. It requires no
account, application database, Docker, mailbox connection or AI. The planner
uses the release’s mail route book and voluntary letter. Its two region groups
describe the catalog, not your eligibility under any law.

1. Extract the archive into its own folder. Open `index.html` if your browser
   supports local files. For offline installation use a dedicated loopback
   origin. With Python 3 installed, run the following **inside the extracted
   folder only** and visit `http://127.0.0.1:3278/index.html`.

   ```sh
   python3 -m http.server 3278 --bind 127.0.0.1
   ```

2. Choose **Install** or **Add to home screen** if your browser offers it.
   Let the first page finish loading. The offline cache holds only the public
   shell, icons, styles, code, licenses and catalog. Reopen offline to check it.
   Never put the planner under the authenticated app’s origin.
3. Search by service or domain and select a single product. Enter your own
   name and reply address. Verify the contact independently. **Copy request**
   places personal information on your clipboard. **Calendar reminder** saves a
   generic all-day check-in for seven days from now. This is not a legal deadline.
4. To save a local copy, use a strong unique passphrase of at least 14
   characters. Keep it separately. Reopen the encrypted file here with the
   same passphrase to preview the draft using the current catalog. No approval
   transfers. To preview it in the full app, sign in to your own profile,
   choose **Brokers → Open offline plan**, select the file and enter its
   passphrase. **Preview draft** uses the installed public catalog. Check the
   service, current contact and letter before selecting **Open broker record**.
   This clears the draft and opens the ordinary broker details. It imports
   no identity data, consent, approval, task or delivery history. Use
   **Discard preview** to leave without opening a record.
5. **Clear all** removes inputs and the preview. Clear the clipboard and
   remove unwanted downloads separately. Check browser autofill and sync
   settings on shared devices. The planner has no automatic refresh. Replace
   an old build with a reviewed one before relying on it.

The file holds a service ID, name and email protected by Web Crypto AES-256-GCM
with a random 12-byte IV and a key derived using PBKDF2-SHA256 with 600,000
iterations and a random 16-byte salt. The version is authenticated as associated
data. The browser must support Web Crypto. Losing the passphrase loses access.

## Rebuild locally

From the source checkout with pinned development dependencies, run
`python -m tools.build_planner` to produce `dist/planner.zip`. The builder
projects only the bundled public data. Keep the included attribution and
noncommercial licensing terms with any copy. Test with
`python web/tests/planner.py` after installing the web dependencies.
