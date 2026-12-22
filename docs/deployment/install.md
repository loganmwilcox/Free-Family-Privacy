# Installation

## Before you start

- A computer that is on most days, with about 2 CPU cores, 4 GB of free memory and 10 GB of disk. These are estimates, not load-test results.
- Docker with Compose v2, on Linux, macOS, or Windows with WSL 2. Turn on disk encryption.
- A normal user account that can run Docker. The script refuses to run as root.

## Install

```sh
git clone https://github.com/loganmwilcox/Free-Family-Privacy.git
cd Free-Family-Privacy
./setup.sh
```

The script is safe to run again. It keeps your settings and keys, and refuses to create new keys next to an existing database. Options:

| Option | Use |
| --- | --- |
| `--port 3200` | Another port, on first install |
| `--origin https://privacy.home.arpa` | The HTTPS address, if a proxy sits in front |
| `--no-account` | Skip creating the first account |

Copy `.private` to offline storage. It holds the encryption keys and database passwords. Keep it apart from `backups`, because together they open everything.

Set `FP_BUILD_CA=/path/to/ca.crt` before running the script if your network inspects TLS.

Run `./tools/doctor.sh` from this directory to check services, secret file
permissions, time and backup activity. See [what each result means](../operations/household.md#check-your-installation).

## Add another adult

An administrator can choose **Invite an adult** in Settings and share a
single-use code privately. The invited adult chooses **Join with an invitation**
on this installation's sign-in page and pairs an authenticator. The invitation
expires after 24 hours. [Checklist sharing](../operations/household.md) requires
a separate grant from the profile owner.

For local terminal enrollment, run the following command.

```sh
docker compose exec api python -m app.cli create-user NAME
```

Each person types their own passphrase, sets up their own authenticator, and runs their own Autopilot with their own email address.

## Use it from other devices

The app listens only on the computer it runs on. To open it from a phone or laptop, put an HTTPS proxy on the same computer. Never forward a port from the internet to it. A private VPN such as WireGuard or Tailscale is the safe way in from outside.

1. Install on that computer with `./setup.sh --origin https://privacy.home.arpa`. For an existing installation, set `FP_ORIGIN` to that address and `FP_SECURE_COOKIE=true` in `.env`, then run `./setup.sh` again.
2. Point `privacy.home.arpa` at the computer in your router or local DNS.
3. Run [Caddy](https://caddyserver.com) on the computer with this configuration.

```caddyfile
privacy.home.arpa {
    tls internal
    reverse_proxy 127.0.0.1:3101
}
```

4. Install Caddy's local certificate on each device. Do not click through browser warnings.

The address in the browser must match `FP_ORIGIN` exactly. Otherwise the app answers "Unexpected host".

## Demo

`./tools/demo.sh` starts a separate installation with invented people. It has its own database and keys and cannot send mail. Never enter real details in it. It uses port 3101 by default, so set `FP_PORT` to run both.

## Optional catalog overlay

A non-personal broker list is distinct from a customer report. Preview it offline with `python -m app.registry /private/operator/catalog.csv` in the development environment. Mount a reviewed, read-only CSV into the services that use the catalog. A local ignored override can contain

```yaml
services:
  api:
    volumes: ["./.private/catalog.csv:/run/catalog/inventory.csv:ro"]
  worker:
    volumes: ["./.private/catalog.csv:/run/catalog/inventory.csv:ro"]
  migrate:
    volumes: ["./.private/catalog.csv:/run/catalog/inventory.csv:ro"]
```

Load it explicitly using `docker compose -f compose.yaml -f .private/catalog.override.yaml up --no-build -d --wait`. Restart after file replacement. Never point this global overlay at a personal report. Use [profile-scoped migration](../migration/importing.md) instead.

## Settings

| Setting | Effect |
| --- | --- |
| `FP_EMAIL` | Makes [Autopilot](../operations/autopilot.md) available. Each adult still approves separately |
| `COMPOSE_PROFILES` | `autopilot` runs the mail process. `backup` writes an encrypted copy to `backups` every day and keeps 14 days |
| `FP_CONCURRENCY` | 1 to 4 background jobs at once |
| `FP_AI`, `FP_AI_MODEL` | Optional advice from a local Ollama model. Nothing goes to a cloud service |
| `FP_MAIL_FILE` | An older, separate way to read replies to manual cases. See [correspondence](../operations/mail.md) |

`FP_DISCOVERY`, `FP_EXTERNAL_REQUESTS`, `FP_CONFIRMATIONS`, `FP_RECURRING` and `FP_UPDATES` have no implementation in household mode. The app refuses to start if one is on.

## Post-0.5 branch

Back up 0.5.0 before upgrading. Migration `f503c0de0001` adds browser
continuations. Leave `FP_BUILTIN=false` and the separate `reviewed`
Compose profile off. There are no qualified automatic submissions. Upgrade the private
agent launcher with the API. On restrictive development checkouts ensure
the container users can read the public deployment scripts and Nginx
configuration. Never broaden private key or backup permissions.
See [controlled removals](../operations/reviewed-removals.md) and the
[standalone offline planner](../operations/planner.md).
