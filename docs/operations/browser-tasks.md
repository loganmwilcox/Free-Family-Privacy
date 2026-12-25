# Browser tasks and your own AI agent

Start with [Check public pages](one-adult-pilot.md). This local dry run and the two first-request pilots require no external agent or extension. The options below describe other channels.

Some sites only take requests through their own web form. **Action Center → Set up browser tasks** turns that work into a short list. You can do it yourself, or let your own AI agent do the repetitive part.

> [!IMPORTANT]
> Every test used invented people and local pages. No real broker form and no real AI model has completed a task. Form work by an agent is off until the operator turns it on. Start with the [owner trial](#owner-trial).

## Who does what

| Choice | What it does | What you do |
| --- | --- | --- |
| **Me, with an optional form helper** | Opens each approved page in order. The [browser helper](../../extension/README.md) can type your email | Fill in the rest, solve any CAPTCHA, submit |
| **My AI agent, in a private browser** | Looks for your listings, fills approved forms and sends them. Records what happened | Approve the list, confirm which listings are yours, handle exceptions |
| **Copy instructions for an assistant** | Gives you a prompt with public instructions only | Paste it, then record the result |

A site that needs a CAPTCHA, a login, a payment, a new agreement or more details always comes back to you. The app never tries to get around it, and the rest of the list carries on.

## How the private browser works

Your agent never holds your details. It says *"put the email in box 3"*. A separate program on your computer types the value.

1. The agent asks for the next task. The private browser opens the one approved address.
2. The agent sees that page's text and numbered boxes, and matches them to field names.
3. Before any value is released, the browser drops every connection. The page cannot send what is typed.
4. The app checks your approval, pauses and limits again. Only then can one request leave, to that site alone.
5. The browser records *submitted* only if the site accepted that one request and asked for nothing more. Otherwise it records *delivery uncertain* and never retries.

See [what each party can see](../privacy/agent-disclosure.md) and the [threat model](../security/threat-model.md#confined-browser-for-a-personal-agent-050-qualification).

## Set it up

You need Family Privacy running on this computer, Python 3.12 and an agent client that can start a local MCP server.

**1. Turn it on.** In `.env`, set `FP_AGENTS=true` and `FP_AGENT_FORMS=true`. Then recreate the API:

```bash
docker compose up -d --no-build api
```

With only `FP_AGENTS=true`, an agent can read public instructions but cannot use any of your details.

**2. Install the private browser** in its own folder under `.private`:

```bash
bash tools/agent.sh install
```

**3. Add it to your agent.** This prints the settings most clients accept:

```bash
bash tools/agent.sh config
```

**4. Hand over a list.** In Action Center choose **My AI agent, in a private browser**, then what to do. Read the sites and exact details, and approve with your password and authenticator code. Then paste the one-time code here:

```bash
bash tools/agent.sh connect
```

**5. Ask your agent** to "work through my Family Privacy tasks".

Keep the approving window signed in. Signing out, stopping, pausing or changing your details ends the session. If the agent restarts, it picks up where it was until the time limit. Remove the saved code at any time with `bash tools/agent.sh forget`.

> [!WARNING]
> Give this agent **no shell, file or browser tools of its own**. A program running as you can read the installation's keys, whatever this app does. Never give any agent your password, authenticator code or recovery key.

For example, Claude Code can run with only this server and none of its built-in tools:

```bash
bash tools/agent.sh config > .private/agent-client.json && claude --strict-mcp-config --mcp-config .private/agent-client.json --tools ""
```

## The usual order

1. **Look for my listings.** The agent searches up to 14 people-search sites for your name, city and state. Searching tells each site those details. It returns links as leads and never decides that a listing is you.
2. **Confirm.** Open each lead, tick what the page shows and choose **This is me**. A namesake or relative fails the same matching rules as any other finding.
3. **Send removal requests.** At first the agent waits for **Allow once** before each request.
4. **Did the request arrive?** Check your email for a receipt or confirmation link. After two confirmed arrivals you can approve a whole list at once.
5. **Open the emailed confirmation link** yourself when a site sends one. The Action Center reminds you.
6. **Check again** when reminded. A sent request is never counted as a removal.

## When something goes wrong

| You see | Meaning |
| --- | --- |
| Human required, missing information | Finish on the site yourself. Then choose **I sent it myself** or let the agent try again |
| Form changed | The page differs from our notes. Read it before sharing anything |
| Delivery uncertain | A request may have gone out. Nothing more is sent until you check and settle it |
| Session ended | Start a new one. Anything not approved was not sent |
| Agent refused repeatedly | 40 refused steps end the session. Check the agent before starting again |

An agent that hangs, crashes or misbehaves holds one task for at most three minutes. Autopilot mail, monitoring and other adults are unaffected.

## Compatibility

Checked on 2026-12-22 with invented data. *Connected* means the client started the private browser and completed the MCP handshake. It says nothing about how well a model does the work.

| Client | Result | Notes |
| --- | --- | --- |
| Included test agent | Full journey | Search, approval, removal, batch, crash and resume. Follows a script. Not a model |
| Official Python MCP SDK 2.4.0 | Completed a two-task batch | A script, not a model |
| MCP Inspector (command line) | Listed tools repeatedly | |
| Claude Code 2.1.354 | Connected | No model run. Page text goes to the model provider |
| Gemini CLI 0.74.1 | Connected | Needs a trusted folder. No model run. Page text goes to the model provider |
| Codex CLI 0.179.0 | Accepted the settings | Connection not tested |
| Local model with any stdio MCP client | Expected to work | Not tested |
| ChatGPT, Claude and Gemini websites and phone apps | **Not supported** | They need a server reachable from the internet. This app does not open one. Use the copied instructions |

## Owner trial

Nothing here has been tried on a real site. One consenting adult can find out safely:

1. Take a backup. Update the local browser and API together. Review the site’s current instructions and applicable requirements. A preference for manual entry alone does not disable a search. The app rechecks your authorization immediately before sending search details.
2. Connect the agent in the [demo](../testing/validation.md) first and finish one task there.
3. In the household, choose **one** site you have already confirmed by hand, and one attempt. Run `bash tools/agent.sh serve --headed` as the server command if you want to watch.
4. Compare the review screen with the form. Approve the single request.
5. Look for the site's receipt or email. Answer **Did the request arrive?** honestly. A wrong *yes* unlocks lists.
6. Check the listing again after the site's stated delay, and once more a week later.
7. Repeat with a second site. Stop at the first surprise and set `FP_AGENT_FORMS=false`.

Keep notes outside this repository. A trial shows how one site behaved on one day.

## For implementers

Two separate programs speak [MCP over standard input and output](https://modelcontextprotocol.io/specification/2025-11-25/basic/transports), one JSON message per line.

**What an agent connects to** is [`tools/privacy_browser.py`](../../tools/privacy_browser.py):

| Tool | Purpose |
| --- | --- |
| `next` | Open the next task. Returns `task`, `waiting` or `finished` |
| `look` | Read the page text and numbered controls again |
| `fill` | Put one named field into one control. Never returns the value |
| `choose` | Tick a required box, or pick the opt-out or deletion option |
| `submit` | Send once. Returns `waiting_for_owner` until approved |
| `finish` | Give the task back with a reason. It cannot say *submitted* or *verified* |

**What that program connects to** is [`app/agent.py`](../../app/agent.py), inside the API container: `browser_claim`, `browser_field`, `browser_admit`, `browser_search`, `browser_candidate` and `browser_result`. Each step must carry the current grant, task, address and a proof that changes every time. One task is leased for three minutes. Limits are 120 calls a minute, 30 minutes, 16 sites and three attempts. Do not connect a model directly to this pipe. The launcher now provisions a fresh per-process secret on the private channel. Declaring `confined` alone gives no field tools. This assumes control of the launcher, Docker and process environment stays with the trusted operator. It does not attest the browser binary. Upgrade the launcher and API together.

For the separate built-in and opaque coordination experiments, see [controlled removals](reviewed-removals.md).

The one-time code is used up by the first tool call, not by listing tools, so clients that start a server twice still work. After that a resume code changes with every use and stays in a file only you can read.

`tools/browser_client.py` is a small reference reader for public instructions.
