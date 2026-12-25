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

### **[Set it up](#set-it-up)** · **[What runs by itself](#what-runs-by-itself)** · **[How it works](#how-it-works)** · **[Is it safe?](#your-data-stays-yours)** · **[Questions](#questions)**

</div>

**Technical preview · Functional public beta on hold.** Free Family Privacy is a
self-hosted tool for sending privacy requests and tracking what happens next.
Start with one to three contacts. You choose the data, recipients and wording.
With separate recurring approval, the service can pace mail, sort replies,
send a reminder and schedule later rounds while the dashboard is closed.

The application runs on your computer. There is no subscription, hosted account
or required AI service. The [PolyForm Noncommercial license](LICENSE.md)
permits noncommercial use. This is source-available software.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/autopilot-dark.webp">
  <img src="docs/images/autopilot-light.webp" alt="The Autopilot page shows how many requests were attempted, settled, waiting or need you, with a checklist of quick opt-outs." width="100%">
</picture>

<sub>All pictures show the built-in demo, with invented people.</sub>

> [!NOTE]
> **Zero live-qualified removals and zero independently verified real removals.** Mail and browser journeys used fictional records and local services. Real provider delivery is unverified. Keep any existing service until you can compare outcomes.

## What runs by itself

| Job | Who | Your part |
| --- | :---: | --- |
| Paced email to selected eligible addresses from 493 filed contacts and optional directory groups | 🟢 App | Approve once |
| Sort replies, send one reminder, repeat every six months | 🟢 App | Approve recurring work, review exceptions |
| Remind you to check a site again | 🟢 App | Look, then record what you see |
| Click a confirmation link a broker emails you | 🟡 You | Usually one click. The app shows the message under **Needs you** |
| Check 12 public pages, with six form comparisons | 🟢 App | Start a dry run or opt into weekly checks |
| Request an opt-out on PeopleFinders or Spokeo | 🟡 Shared | Confirm your exact listing. Handle any unresolved challenge and check your email |

**Try it privately.** After setup and MFA, enable processing in your account.
Choose **Action Center → Browser tasks → Check public pages**. You can
close the tab. Sending a request takes separate approval. See the
[one-session guide](docs/operations/one-adult-pilot.md), [broker matrix](docs/brokers/wave-3.md)
and [measured results](docs/wave-3-results.md).

Of 2,161 catalog entries, 1,110 map to 977 potential email recipients. Shared
addresses are grouped. The count of distinct real products is unknown.
Two experimental web pilots can attempt the first request. PeopleConnect
only starts sign-in. No released browser recipe can complete a removal.

## What you get

| | |
| --- | --- |
| 🚀 **Approve once** | Read the exact letter, choose what it shares, and press start. The courier sends individually from your own address within the approved limits. |
| 📬 **Answers, sorted** | Replies become *done*, *no record*, *waiting* or *needs you*. |
| 🔁 **It keeps asking** | One reminder if nobody answers, then a new round every six months. |
| ✅ **Help with the stubborn sites** | Some people-search sites only accept their own web form. You get a short list with direct links and your details ready to paste. |
| 👀 **Watch for returns** | Record what you find on a site. If a listing comes back later, the app tells you. |
| 👨‍👩‍👧 **Made for a household** | Each adult has a private profile. Other adults need your permission in the app. Trust the computer operator, who controls the keys. |

<details>
<summary><b>More, if you want it</b></summary>

<br>

- **Alerts** by email, ntfy, Pushover, Discord, Slack or webhook. Choose daily or weekly counts, quiet hours and optional urgent alerts.
- **Saved listing checks** compare an authorized CSV or JSON-LD file locally for 16 priority products. You confirm any leads.
- **[Guardian reviews](docs/privacy/dependents.md)** keep concerns local and separate from adult mail and agent access.
- **[Browser tasks](docs/brokers/live.md)** use an isolated local browser by default. Your own MCP agent sees field names unless you share their values. A cloud browser sees all details in its packet. The two listing pilots run only in the isolated local browser.
- **[Chrome extension](extension/README.md)** for a visible approved visit or a single email fill. The extension can click Continue during an approved visit. The toolbar flow remains unverified.
- **Your legal rights**, cited in the letter if you choose. Covers 20 US states, the EU, the UK and Canada.
- **Search engines and other websites**, with checklists, drafts and deadlines.
- **Reports** for one or three months as a PDF, with counts only.
- **Optional AI summaries** of confusing replies, with a local model or your own key. Off unless you turn it on.
- **Local assistant connection (MCP)** that can read counts and nothing more. Off unless you turn it on.

</details>

## Set it up

You need a computer that is on most days and an authenticator app on your phone, such as Google Authenticator or 1Password. A dedicated email address is optional for local monitoring.

### Step 1 · Install Docker

Docker runs the services on your computer. Check the Docker Desktop terms for your use.

<details>
<summary><b>🪟 Windows</b></summary>

<br>

1. Click **Start**, type `PowerShell`, right-click it and choose **Run as administrator**. Paste this, press Enter and restart when asked.

   ```sh
   wsl --install
   ```

2. After the restart a window named **Ubuntu** opens. Choose a username and password for it. The password stays invisible while you type.
3. Install [Docker Desktop](https://docs.docker.com/desktop/setup/install/windows-install/) and open it.
4. In Docker Desktop, open **Settings → Resources → WSL integration**, turn on **Ubuntu** and choose **Apply**.
5. Use the **Ubuntu** window, not PowerShell, for everything below.

</details>

<details>
<summary><b>🍎 Mac</b></summary>

<br>

1. Install [Docker Desktop](https://docs.docker.com/desktop/setup/install/mac-install/). Choose **Apple silicon** or **Intel** to match your Mac. The Apple menu → **About This Mac** tells you which.
2. Open Docker Desktop and wait until it says it is running.
3. Press **⌘ + Space**, type `Terminal` and press Enter. Use this window for everything below.

If your Mac offers to install *command line developer tools*, accept, wait for it to finish and run the command again.

</details>

<details>
<summary><b>🐧 Linux</b></summary>

<br>

1. Install [Docker Engine](https://docs.docker.com/engine/install/) with the Compose plugin, and `git`.
2. [Let your user run Docker without sudo](https://docs.docker.com/engine/install/linux-postinstall/), then sign out and in again.

</details>

### Step 2 · Install Family Privacy

For this preview use the matching source checkout below. The previous main image installer lacks the preview changes. Each update to main rebuilds both Linux image bundles and their installer.
[Download a matching build or refresh it on demand](docs/deployment/install.md#refresh-images-and-installer-together).

If you downloaded a source archive and its matching prebuilt images, unpack
the source and follow the [archive instructions](docs/deployment/install.md#prebuilt-images).
The [Synology and Raspberry Pi guide](docs/deployment/nas-and-pi.md) covers
both processor families. For a source checkout, use the commands below.

Copy these lines one at a time, paste each into the window and press Enter.

```sh
git clone --branch codex/wave-three-qualification --single-branch https://github.com/loganmwilcox/Free-Family-Privacy.git
```
```sh
cd Free-Family-Privacy
```
```sh
./setup.sh
```

The first time takes a few minutes. Then it asks for a username and a passphrase of at least 12 characters. The passphrase stays invisible while you type.

When you see **Ready**, open **<http://127.0.0.1:3101>** in your browser.

### Step 3 · Turn it on

1. **Sign in** with the account you just made. Scan the square code with your authenticator app and type the code it shows.
2. Choose **Start setup** and add the details brokers may have about you. You can stop here and use only the local tools.
3. **Connect a mailbox** with an app password from your email provider. A separate address for this is a good idea. The table below shows which providers work.
4. **Choose how to start:**

   | Choose | What happens |
   | --- | --- |
   | **Recurring requests** | Set and forget. Requests, reminders and repeats run by themselves. Tick more broker groups for wider reach, and **Include new brokers** to cover ones added later |
   | **Supervised pilot** | One letter each to one to three brokers you pick. Nothing repeats. Good for a first look |

5. **Read the letter and approve it.** That's it. You can close the page.

To hear when something needs you, open **Autopilot → Alerts** and pick your everyday email or phone.

More detail is in the [walkthrough](docs/privacy/onboarding.md). Upgrading from an older version? Read [recovery](docs/operations/recovery.md) first, because you will need to approve your letter again.

> [!IMPORTANT]
> **Copy the `.private` folder to a USB stick and keep it somewhere safe.** It holds your keys. Without it, nobody can open your backups, including you.
>
> To find it, run `explorer.exe .` on Windows or `open .` on a Mac. On a Mac, press **⌘ + Shift + .** to show hidden folders.

<details>
<summary><b>Which email providers work?</b></summary>

<br>

| Provider | Works | App password |
| --- | :---: | --- |
| Gmail, Google Workspace | ✅ | [Create one](https://myaccount.google.com/apppasswords) after turning on 2-Step Verification |
| iCloud Mail | ✅ | [Apple Account](https://account.apple.com) → Sign-In and Security |
| Yahoo, AOL, Fastmail, Zoho | ✅ | In the provider's security settings |
| Public IMAP and SMTP servers | Conditional | Requires verified TLS, supported ports and password sign-in |
| Outlook.com and Hotmail | Experimental | [Operator-configured Microsoft sign-in](docs/operations/autopilot.md#mailbox-setup) for personal accounts |
| Proton Mail Bridge | Unavailable | The local bridge cannot be reached safely by the isolated courier |

</details>

<details>
<summary><b>Just want to look around?</b></summary>

<br>

```sh
./tools/demo.sh
```

This opens a made-up household at http://127.0.0.1:3101. It cannot send anything. Do not enter real details, because anyone using the computer can open it. It needs Python 3, and it uses the same address as the real app, so run one at a time.

</details>

<details>
<summary><b>Something went wrong?</b></summary>

<br>

| You see | Do this |
| --- | --- |
| `Docker is not running` | Open Docker Desktop, wait a minute, then run `./setup.sh` again |
| `git: command not found` | On Ubuntu run `sudo apt update && sudo apt install -y git` |
| `Run this as your normal user` | Leave out `sudo` |
| `port is already allocated` | Another program, or the demo, uses that address. Close it and run `./setup.sh` again |
| The page does not open | Type `http://`, not `https://`. Check that Docker Desktop is running |
| The email password is refused | Use an app password, not your normal one |
| The sign-in code is refused | Set the clock on your phone and computer to automatic |

`./setup.sh` is safe to run as often as you like. It never deletes your data. Still stuck? [Read the full guide](docs/deployment/install.md) or [ask for help](https://github.com/loganmwilcox/Free-Family-Privacy/issues). Leave out personal details, because issues are public.

</details>

<details>
<summary><b>Everyday commands</b></summary>

<br>

Open the same window as during setup and type `cd Free-Family-Privacy` first.

| To | Run |
| --- | --- |
| Update (makes a backup first) | `./update.sh` |
| Add another adult | [Invite an adult from Settings](docs/operations/household.md) |
| Let someone send an approved plan | [Authorize an adult and save a private stop code](docs/operations/household.md#authorize-an-adult-to-send-a-plan) |
| Check service health and backups | `./tools/doctor.sh` |
| Check the app from inside the container | `docker compose exec api python -m app.cli check` |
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

Every request stays in one list, so you can always see who answered.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/requests-dark.webp">
  <img src="docs/images/requests-light.webp" alt="A list of requests. Each broker is marked done, no record, received, sent or needs you." width="100%">
</picture>

## Coverage

| Route | Reach | On by default |
| --- | ---: | :---: |
| **Registered brokers.** Uses the privacy contact each broker filed with the California regulator | 493 contacts | ✅ |
| **Corroborated brokers.** Privacy mailbox on the broker's own domain, found in two directories | 47 contacts | Your choice |
| **Extended reach.** Privacy mailbox on the broker's own domain, found in one directory | 356 contacts | Your choice |
| **European brokers** | 81 contacts | Your choice |
| **Guided web forms.** 19 priority sites plus a longer list | 246 rows, 179 distinct URLs | Checklist |
| **California DROP.** California residents file with the state and can [record the date](docs/operations/household.md#record-a-california-drop-filing) | Registered brokers | Reminders and optional email exclusions |

One contact often covers several brands. The catalog has **2,161 entries**, and **1,345** of them have an email contact or a guided form. None has been tried live yet, so there are no success rates to show. See [what each number rests on](docs/brokers/coverage.md). Missing a broker? [Suggest one.](https://github.com/loganmwilcox/Free-Family-Privacy/issues)

## Your data stays yours

- **Encrypted at rest.** Names, addresses, passwords and history are sealed with a key that stays on your computer. Someone who controls that computer could still read them, so turn on disk encryption.
- **One way out.** The app and database have no internet access. A separate mail service does, and its code connects only to your mail provider and to an AI or alert service you turn on. The isolated browser uses a separate HTTPS relay for approved hosts. The renderer itself has no network interface beyond loopback. The local assistant connection has no tool that sends anything.
- **You choose what is shared.** Phone numbers and street addresses stay out of the letter unless you tick them.
- **Nobody is watching.** No telemetry, no analytics. AI is off by default. If you turn on a cloud service (Gemini, OpenAI or Claude), your saved details are removed from each reply before it is sent. This is best effort, so a nickname or a relative's name can get through.
- **Replies are treated as hostile.** General mail links stay with you and attachments are ignored. A qualified removal recipe can open one narrowly matched confirmation. No shipped recipe has this permission yet.
- **A stop button that works.** Pause one person, one broker or everything.

Read the [threat model](docs/security/threat-model.md) for the details and the remaining risks.

## Questions

<details>
<summary><b>Does "done" mean my data is gone?</b></summary>
<br>
It means the broker said so. The app cannot look inside a broker's database. For people-search sites, search for yourself a few weeks later and record what you see under <b>Brokers</b>. If the listing is still there, the case opens again.
</details>

<details>
<summary><b>Could this give my details to brokers who did not have them?</b></summary>
<br>
Yes, some will not have a record of you. That is true of any removal service that writes to brokers. The letter shares only what you tick and asks them to use it for nothing else.
</details>

<details>
<summary><b>Why can't it submit the web forms for me?</b></summary>
<br>
Many of those sites use a CAPTCHA to block automation, and each form has to be checked before the app can be trusted to send it. That work is under way, but no real site has passed yet. Until then the app takes you to the right page and reminds you when to check again. The optional <a href="extension/README.md">browser helper</a> can type your approved email for you.
</details>

<details>
<summary><b>Does it search the internet for me?</b></summary>
<br>
No. Most people-search sites block automated visits. The app prepares a private checklist, you look, and it remembers the result and tells you when to look again.
</details>

<details>
<summary><b>What does it cost?</b></summary>
<br>
Nothing. If you connect a paid AI service, that company bills you directly.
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
Each adult keeps a separate account. They can [share a checklist](docs/operations/household.md) or [authorize someone to send one exact plan](docs/operations/household.md#authorize-an-adult-to-send-a-plan) for up to a year. Both adults must confirm the sending plan. The owner can revoke either permission without signing in. Parents and legal guardians can prepare a [local draft](docs/privacy/dependents.md) for a confirmed public listing about a minor. The app sends nothing on a dependent’s behalf.
</details>

## Documentation

| Topic | Read |
| --- | --- |
| Setting up | [Installation](docs/deployment/install.md) · [Autopilot](docs/operations/autopilot.md) · [Backup, restore and troubleshooting](docs/operations/recovery.md) |
| Switching or comparing | [Import a report from another service](docs/migration/importing.md) |
| Web forms | [Browser tasks and AI agents](docs/operations/browser-tasks.md) · [Built-in browser](docs/operations/reviewed-removals.md) · [Offline planner](docs/operations/planner.md) |
| Using it | [Checks, reports and the local assistant](docs/operations/privacy-operations.md) |
| Security | [Report a problem](SECURITY.md) · [Threat model](docs/security/threat-model.md) · [Privacy impact](docs/privacy/impact.md) |
| Brokers | [How contacts qualify](docs/brokers/coverage.md) · [Data sources](app/catalog/README.md) |
| Development | [Architecture](docs/architecture/system.md) · [Tests](docs/testing/validation.md) · [What is proven](docs/release-qualification.md) · [Status and next steps](docs/implementation-ledger.md) · [Development report](docs/post-05-report.md) · [Changes](CHANGELOG.md) |

## Contributing

The most useful contribution is a better route: a broker we miss, a contact that bounced, or an opt-out page that moved. Open an issue with the broker's name and a public link. Leave out your own details and any replies you received.

## License

Free to use, change and share for any noncommercial purpose, under the [PolyForm Noncommercial License](LICENSE.md). Selling it, or a service built on it, is not allowed. Contributions are accepted under the same license. The broker data keeps the terms listed below.

## Credits

Broker data comes from the [California Privacy Protection Agency registry](https://cppa.ca.gov/data_broker_registry/), the [Optery directory](https://github.com/optery/optery-data-brokers-directory) (CC BY-NC-SA 4.0, noncommercial) and [Delistd](https://github.com/drumandbytes/delistd) (MIT). See the [third-party notices](THIRD_PARTY_NOTICES.md). This project is not affiliated with any of them.
