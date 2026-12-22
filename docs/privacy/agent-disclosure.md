# What an agent, its provider and each site can see

This covers [browser tasks](../operations/browser-tasks.md). Email requests and AI reply summaries have [their own rules](../operations/autopilot.md).

| Who | Sees | Never sees from this app |
| --- | --- | --- |
| Your agent and its model provider | Which site is open, the kind of task, field **names**, the page's text and boxes before anything is typed, the result | Your name, email, city, listing address, birth details, password, codes, other adults, dependents, other tasks |
| The private browser on your computer | One approved value at a time, for one task. Forgotten when the task ends | Your vault, other profiles, the database |
| The site | The details you approved, your internet address and an ordinary browser visit | Anything you did not approve |
| Other people in your household | The case status, if you chose to share it | Agent tasks, leads and values |
| Alerts, digests and reports | Counts | Sites, names, results |
| Logs and audit history | Event codes, opaque IDs, times and broker IDs | Values, page text, listing addresses, codes |
| Backups | Finished task results | Agent sessions and codes |

**Before you use a hosted model**, know that its provider learns which people-search sites you are asking about and may keep it. A page can print your own details back before the app types anything, for example if you open a listing in that agent. The review screen asks you to name and accept the provider separately. A model on your own computer avoids this.

**What the app cannot control**

- A site keeps what it receives. Revoking cannot recall a sent request.
- Whatever you type to the agent yourself, or let it reach with other tools, is outside this app.
- Other programs running under your account can read the same files you can.

## What gives permission

| Step | Your decision | Limits |
| --- | --- | --- |
| Start a list | Exact sites, exact details, method and time, approved with password and authenticator code | One list per adult, 16 sites, 30 minutes. Ends if you sign out, stop, pause or change a detail |
| Search | The same approval. Tells each site your name, city and state | Leads only |
| Confirm a listing | You say which of your details the page shows | The usual matching rules decide |
| Send a request | **Allow once** per request, until two have arrived | One request per task. Consent, pauses and overlapping mail are checked again at that moment |
| Record a removal | Nobody can declare it | Only the ordinary recheck rules can support it |

An agent, a site or an administrator can never add a site, a detail, a recipient, more time or another person. Agent access is refused when saved birth details show, or cannot rule out, someone under 18. [Dependent records](dependents.md) are never offered to any agent. A guardian declaration does not change that.

## Optional built-in execution under development

The optional public form check reveals the network address and the selected
site to the relay and provider. It sends no listing, email, cookies or account
credentials. The owner completes any request in a separate browser. All
submission and follow-up examples below use invented sites.

The new controlled executor needs neither a model nor an agent. A paired
coordinator receives a fixed status only. A separately authorized link lets
the courier read matching messages in the connected inbox and lets the browser
open one removal URL. The site sees the token and visit. A monitoring approval
lets it see later requests for that exact original address. Both may run after
sign-out until their separate limits. Revoke them in Action Center.

The app seals the listing, receipt, workflow, timestamps and observations for
the adult. Encrypted backups exclude usable link handles. A restored copy
cannot continue a follow-up. The [offline planner](../operations/planner.md)
keeps inputs in memory and offers explicit clipboard and file exports.

One built-in approval can cover up to 32 selected removals split into two
sessions of at most 16. Both end by the deadline shown on the plan. Under
**Needs you**, a private human check opens the reviewed verification address
in your own browser. The site can see the check reference, IP address and
its own cookies. Your browser may save the visit. Your answer stays with
that site. The worker sends the same reference on up to six read-only
status checks, 30 seconds apart, after you open the check. Only matching
success and a fresh review of the approved form allow resumption. The app
keeps the reference in the encrypted session, excluded from backups,
general task summaries and agent responses. No real broker has been
qualified for this flow.

An adult can open their encrypted planner file in **Brokers**. Decryption
runs in the browser. The signed-in app sends a request for the full public
projection with the current profile ID. No draft, passphrase, recipient or
chosen service goes with it. Choosing to open the broker record then requests
the ordinary service details from the app. The draft is cleared.
