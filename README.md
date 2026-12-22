<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/hero-dark.webp">
  <img src="docs/images/hero-light.webp" alt="Family Privacy. Take your family off the data broker lists." width="100%">
</picture>

<br><br>

[![CI](https://github.com/loganmwilcox/Free-Family-Privacy/actions/workflows/ci.yml/badge.svg)](https://github.com/loganmwilcox/Free-Family-Privacy/actions/workflows/ci.yml)
![Catalog entries with routes](https://img.shields.io/badge/entries_with_routes-1%2C345-104ef7)
![Self-hosted](https://img.shields.io/badge/self--hosted-Docker-104ef7)
[![License](https://img.shields.io/badge/license-free_for_noncommercial_use-104ef7)](LICENSE.md)
![Telemetry](https://img.shields.io/badge/telemetry-none-0a8f63)

**[Install](#install)** · **[How it works](#how-it-works)** · **[Coverage](#coverage)** · **[Privacy](#your-data-stays-yours)** · **[FAQ](#faq)**

</div>

Data brokers collect your name, address, phone number and relatives, then sell them. Family Privacy asks them to stop, keeps track of who answered, and asks again when it is time.

It runs on a computer you own. There is no account to create with us and no subscription.

> [!NOTE]
> **Early release.** The full cycle is tested against a local mail server, not yet against live brokers at scale. If you pay for a removal service today, keep it until you have compared results.

## What it does

Open **Overview** for active exposures, unresolved checks, reported returns and independent verification. Use **Brokers** for private search checklists, rechecks and custom websites. Save monthly or quarterly reports locally in **Reports**. Public searches, index refreshes and form submissions require the adult. Automatic discovery and independent verification are currently demonstrated only with fictional listings.

**Upgrading an existing installation** requires a fresh mail approval. Back up before migrating. Read [household privacy operations](docs/operations/privacy-operations.md) for evidence retention, approval changes, the optional local MCP service and acceptance testing.

| | |
| --- | --- |
| 🚀 **Approve once** | Read the exact letter, optionally cite your state or regional privacy law (20 US states + EU/UK GDPR + Canada), and start. Requests go out from your own email address with automatic warm-up. |
| 📬 **Reads replies — even when subjects change** | Answers are sorted into done, no record, waiting, or needs you across Inbox and Spam, with plain-English summaries, your deadlines, and links to the broker's own site. |
| ✨ **Optional AI boost (off by default)** | Connect local Ollama or bring your own API key for Google Gemini, ChatGPT (OpenAI), or Claude to summarize tricky replies. Saved personal details are removed locally before cloud calls, as far as they can be recognized. |
| 🔔 **Alerts when you are needed** | Optional alerts to your everyday email or phone (ntfy, Pushover, Discord, Slack, or webhook). They contain counts only, never personal or broker details. |
| 🔁 **Keeps going** | Automatic reminders after the statutory window (30–45 days), 1-click follow-up/appeal drafts, and a fresh round every six months because brokers buy data again. |
| ✅ **Handles the holdouts** | People-search sites with web forms are ranked with a quick-copy bar and an optional [browser helper](extension/README.md) that fills the form while you stay in charge, plus a tracker for free official opt-outs (Google Results About You, OptOutPrescreen, LexisNexis, Acxiom, Do Not Call). |
| 👨‍👩‍👧 **Made for a household** | Each adult gets a separate, encrypted profile. Nobody can open another person's details, not even the administrator. |

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/requests-dark.webp">
  <img src="docs/images/requests-light.webp" alt="A list of requests. Each broker is marked done, no record, received, sent or needs you." width="100%">
</picture>

<sub>Screenshots show the built-in demo, with invented people and brokers.</sub>

## Install

You need [Docker](https://docs.docker.com/get-docker/) on Linux, macOS, or Windows with WSL 2. Pick a computer that is on most days.

```sh
git clone https://github.com/loganmwilcox/Free-Family-Privacy.git
cd Free-Family-Privacy
./setup.sh
```

The script builds the app, creates your encryption keys, starts everything and asks for a username and password. Then open **http://127.0.0.1:3101**.

**Finish in the app:**

1. **Sign in** and scan the QR code with an authenticator app.
2. **Open Autopilot** and enter your name, city and state.
3. **Connect an email address** with an app password. A free address used only for this keeps your inbox quiet.
4. **Read the letter and approve it.** You can close the tab.

After that, review the 19 priority web-form sites. You can split it up, and the app remembers where you stopped.

> [!IMPORTANT]
> Copy the `.private` folder somewhere safe and offline. Backups cannot be opened without it.

<details>
<summary><b>Which email providers work?</b></summary>

<br>

| Provider | Works | App password |
| --- | :---: | --- |
| Gmail, Google Workspace | ✅ | [Create one](https://myaccount.google.com/apppasswords) after turning on 2-Step Verification |
| iCloud Mail | ✅ | [Apple Account](https://account.apple.com) → Sign-In and Security |
| Yahoo, AOL, Fastmail, Zoho | ✅ | In the provider's security settings |
| Any other IMAP and SMTP host | ✅ | Choose **Other** and enter the server names |
| Outlook.com, Hotmail, Proton | ❌ | These do not accept app passwords from other programs |

</details>

<details>
<summary><b>Just want to look around?</b></summary>

<br>

```sh
./tools/demo.sh
```

This opens a made-up household at http://127.0.0.1:3101. It cannot send anything. Do not enter real details, because anyone using the computer can open it.

</details>

<details>
<summary><b>Everyday commands</b></summary>

<br>

| To | Run |
| --- | --- |
| Update (makes a backup first) | `./update.sh` |
| Add another adult | `docker compose exec api python -m app.cli create-user NAME` |
| Check that everything is healthy | `docker compose exec api python -m app.cli check` |
| Stop, keeping your data | `docker compose down` |
| Start again | `./setup.sh` |
| Use it from other devices | [Set up HTTPS](docs/deployment/install.md#use-it-from-other-devices) |

</details>

## How it works

```mermaid
flowchart LR
  you([You]) -- approve once --> app[Family Privacy]
  app -- one letter each --> brokers[Data brokers]
  brokers -- replies --> app
  app -- no answer in 45 days --> brokers
  app -- new round every 6 months --> brokers
  app -. only when needed .-> you
```

Your approval covers one exact letter. If you change a detail that is in it, sending stops until you approve the new version. If a delivery might have gone through, it is never sent twice in the same round.

<div align="center">
<img src="docs/images/approve.webp" alt="The approval window shows the full letter and the number of recipients before anything is sent." width="460">
</div>

## Coverage

| Route | Reach | On by default |
| --- | ---: | :---: |
| **Registered brokers.** Uses the privacy contact each broker filed with the California regulator | 493 contacts | ✅ |
| **Corroborated brokers.** Privacy mailbox on the broker's own domain, found in two directories | 47 contacts | ✅ |
| **Extended reach.** Privacy mailbox on the broker's own domain, found in one directory | 356 contacts | ✅ |
| **European brokers** | 81 contacts | Your choice |
| **Guided web forms.** 19 priority sites plus a longer list | 246 sites | Checklist |
| **California DROP.** The state's own service for California residents, linked in the app | 600+ brokers | Link |

One contact often covers several brands. The catalog has **2,161 entries**. Of these, **1,345** have a mail route or guided reference. Actual removal outcomes are unmeasured. See the [maturity matrix](docs/brokers/assisted-coverage.md). [Suggest one.](https://github.com/loganmwilcox/Free-Family-Privacy/issues)

## Your data stays yours

- **Encrypted at rest.** Names, addresses, passwords and history are sealed with a key that only your computer has.
- **One way out.** The app and database have no internet access. A separate mail process does, and its code connects only to your mail provider and to an AI or alert service you turn on.
- **You choose what is shared.** Phone numbers and street addresses stay out of the letter unless you tick them.
- **Nobody is watching.** No telemetry, no analytics. AI is off by default; if you opt in with a cloud API key (Gemini, OpenAI, or Claude), your saved details are removed from each reply before it is sent. This is best effort, so a nickname or a relative's name can get through.
- **Replies are treated as hostile.** Links are never opened and attachments are never read.
- **A stop button that works.** Pause one person, one broker or everything.

Read the [threat model](docs/security/threat-model.md) for the details and the remaining risks.

## FAQ

<details>
<summary><b>Does "done" mean my data is gone?</b></summary>
<br>
It means the broker said so. The app cannot look inside a broker's database. For people-search sites, search for yourself a few weeks later.
</details>

<details>
<summary><b>Could this give my details to brokers who did not have them?</b></summary>
<br>
Yes, some will not have a record of you. That is true of any removal service that writes to brokers. The letter shares only what you tick and asks them to use it for nothing else.
</details>

<details>
<summary><b>Why can't it submit the web forms for me?</b></summary>
<br>
Most of those sites use a CAPTCHA to block automation, and several forbid it in their terms. The app takes you to the right page and reminds you when to check again. The optional [browser helper](extension/README.md) types your details. You solve the CAPTCHA and submit.
</details>

<details>
<summary><b>Do brokers have to comply?</b></summary>
<br>
It depends on where you live. Many US states and the EU give you deletion or opt-out rights. Elsewhere the request is voluntary. This project does not give legal advice.
</details>

<details>
<summary><b>Does my computer have to stay on?</b></summary>
<br>
No. It picks up where it left off. Requests only go out and replies are only read while it is running.
</details>

<details>
<summary><b>Can I use it for my children or parents?</b></summary>
<br>
Each adult should have their own account and approve their own letter. The app does not support requests on someone else's behalf yet.
</details>

## Documentation

| Topic | Read |
| --- | --- |
| Setting up | [Installation](docs/deployment/install.md) · [Autopilot](docs/operations/autopilot.md) · [Backup, restore and troubleshooting](docs/operations/recovery.md) |
| Coming from Optery | [Import and compare your report](docs/migration/optery.md) |
| Security | [Report a problem](SECURITY.md) · [Threat model](docs/security/threat-model.md) · [Privacy impact](docs/privacy/impact.md) |
| Brokers | [How contacts qualify](docs/brokers/coverage.md) · [Data sources](app/catalog/README.md) |
| Development | [Architecture](docs/architecture/system.md) · [Tests](docs/testing/validation.md) · [Status and roadmap](docs/implementation-ledger.md) · [Changes](CHANGELOG.md) |

## Contributing

The most useful contribution is a better route: a broker we miss, a contact that bounced, or an opt-out page that moved. Open an issue with the broker's name and a public link. Leave out your own details and any replies you received.

## License

Free to use, change and share for any noncommercial purpose, under the [PolyForm Noncommercial License](LICENSE.md). Selling it, or a service built on it, is not allowed. Contributions are accepted under the same license. The broker data keeps the terms listed below.

## Credits

Broker data comes from the [California Privacy Protection Agency registry](https://cppa.ca.gov/data_broker_registry/), the [Optery directory](https://github.com/optery/optery-data-brokers-directory) (CC BY-NC-SA 4.0, noncommercial) and [Delistd](https://github.com/drumandbytes/delistd) (MIT). See the [third-party notices](THIRD_PARTY_NOTICES.md). This project is not affiliated with any of them.
