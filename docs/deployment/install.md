# Installation

**Wave 3 preview.** Use [the matching branch or source archive](../operations/one-adult-pilot.md)
for this trial. The generic commands below install main. Do not mix a main
installer, preview checkout and other prebuilt images. Keep the default
loopback binding. Do not forward the port. For a new unsigned source archive
verify its digest against the supplied checksum, extract it and run
`./setup.sh` in that directory. It builds the three components together.
A digest checks consistency. Only a trusted signed release authenticates
the publisher. No Wave 3 release has been signed.

**Installation diagnostics.** A build-time certificate error on an inspected
network may require the operator's trusted CA below. This changes build
trust only. For a failed public check, run `./tools/doctor.sh` and check
`docker compose ps`. DNS, denied addresses, TCP connection, TLS certificate,
HTTP, relay and renderer failures have separate codes. Keep the firewall
and certificate checks in place. A redirect, challenge or 429 gives no
removal evidence. On Docker's VFS storage driver, replacing Chromium can
temporarily require more than 30 GB. Check free space before upgrading.
After making space, rerun setup in the same directory. Never remove database
volumes or replace keys to fix a failed build.

## Before you start

- A computer that is on most days. Budget about 2 CPU cores, 4 GB of free memory and 20 GB of free disk. These are estimates. Allow extra space for backups, upgrades and Docker storage drivers such as VFS that copy entire layers.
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
| `--images FILE` | Import the matching prebuilt application, renderer and relay |
| `--pull` | Verify a signed release and pull all three images by digest |
| `--build` | Build locally and clear previous image selections |

Copy `.private` to offline storage. It holds the encryption keys and database passwords. Keep it apart from `backups`, because together they open everything.

Set `FP_BUILD_CA=/path/to/ca.crt` before running the script if your network inspects TLS.

Run `./tools/doctor.sh` from this directory to check services, secret file
permissions, time and backup activity. See [what each result means](../operations/household.md#check-your-installation).

## Prebuilt images

Use the installer and image archives from the same build. A Git checkout has
no image checksums and rejects `--images`. Extract the installer,
open the directory containing `setup.sh`, and keep the image tar file intact.
Choose the archive for the **Docker server**, including when Docker runs in a
Linux VM. See the [NAS and Pi guide](nas-and-pi.md) for setup on a headless host.

```sh
docker info --format '{{.Architecture}}'
# x86_64 or amd64
./setup.sh --images ../family-privacy-linux-amd64.tar
# For aarch64 or arm64, use this command instead
./setup.sh --images ../family-privacy-linux-arm64.tar
```

The installer checks the archive against `deploy/prebuilt.sha256` before
importing it, checks each image platform and saves the selected tags in
`.env`. Later runs of `./setup.sh` reuse them. PostgreSQL and nginx are separate
pinned images. Docker downloads them if they are missing. The local tar files
are unsigned. Their checksums detect mismatches and corruption. Obtain the
source and checksums from a trusted channel.

A tagged release built by the release workflow includes a separate
`deploy/images.lock`. The release page carries that installer as
`family-privacy-release.tar.gz` once its images can be pulled publicly.
With the lock, `./setup.sh` defaults to `--pull`. It uses
[Cosign](https://docs.sigstore.dev/cosign/system_config/installation/) if
installed, otherwise a digest-pinned Cosign container. It verifies all three signed GHCR index digests, the versioned workflow identity,
source revision and component before pulling. A missing or mismatched signature
stops installation. An ordinary checkout without a lock or imported images
builds locally. Use `--build` explicitly to return to a source build.

For an archive upgrade, [back up first](../operations/recovery.md#back-up).
Keep the original project name, `.env`, `.private`, backups and database
volume. Replace the source with a matching version and run setup with the
new archive or release lock. The installer stops if the saved bundle tag
no longer matches the checksums. `update.sh` is for Git checkouts.

### Refresh images and installer together

Each push to `main` runs **Actions → Refresh installer and images**. To
refresh on demand, choose **Run workflow** and select the desired branch.
After the build and amd64 installation test pass, download the artifact
for your processor from that run. Artifacts expire after seven days.
The commit in the artifact name must match `deploy/source-revision` inside
the installer. These unsigned builds are separate from signed version tags.

Unzip the artifact into a private directory and open a terminal there.
For a new amd64 installation use the following commands. Substitute
`arm64` for `amd64` on an Arm server.

```sh
mkdir Free-Family-Privacy
cd Free-Family-Privacy
tar xzf ../installer.tar.gz
./setup.sh --images ../family-privacy-linux-amd64.tar
```

For an existing archive installation, back up first and extract the
installer into the existing folder, preserving configuration and keys.
Run setup with the new image tar. Git installations can use `./update.sh`
to back up, fast-forward and rebuild locally.

To generate both archives locally on Linux, commit your changes, select a
Buildx builder supporting both platforms and run `./tools/refresh-images.sh`
with Python 3.12 installed. It packages only HEAD and writes to
`dist/images-<commit>/`. Pass a new output directory to repeat a build.
The installer contains the matching checksums. No version tag is created.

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

Each person chooses a passphrase and pairs a personal authenticator. [Sending permission and shared inboxes](../operations/household.md#authorize-an-adult-to-send-a-plan) are optional and separate from invitations.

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
