# Install on a Synology NAS or Raspberry Pi

Use a 64-bit Linux Docker server with Compose v2. Allow at least two CPU
cores and about 4 GB of free memory for the services, including Chromium.
Budget 20 GB of free disk for the first import and updates. Some Docker
storage drivers need more. Keep encrypted backups on separate storage.
These are estimates. Check CPU, memory and space during your first run.

## Prepare the host

**Synology DSM** — Check that your model supports Container Manager. Install
it from Package Center. Use a private encrypted folder that only the operator
can read. Check inherited permissions in DSM, including access through SMB.
For a terminal, enable SSH on the private network under **Control Panel →
Terminal & SNMP**. Sign in as a trusted operator with Docker access. If the
model only provides the older `docker-compose` command or lacks a 64-bit
Docker engine, use a supported Linux host. Avoid exposing the Docker socket.

**Raspberry Pi 4 or 5** — Use a 64-bit Raspberry Pi OS installation, reliable
power and preferably an SSD. Install [Docker Engine and the Compose
plugin](https://docs.docker.com/engine/install/debian/) for your OS release.
Use a trusted account with Docker access. A 32-bit OS cannot run the Arm
bundle even when the processor supports 64 bits.

In a terminal on the host, run these checks as the normal operator. Docker
access effectively grants control of the host. The installer refuses root.

```sh
docker compose version
docker info --format '{{.OSType}}/{{.Architecture}}'
df -h .
```

| Server reports | Matching archive |
| --- | --- |
| `linux/x86_64` or `linux/amd64` | `family-privacy-linux-amd64.tar` |
| `linux/aarch64` or `linux/arm64` | `family-privacy-linux-arm64.tar` |

## Install and check

Transfer the [matching source and image archives](install.md#prebuilt-images)
to that private folder. Extract only the source, preserving file permissions.
Keep the tar next to the extracted directory. Use a terminal so you can
create the first account interactively. This example uses Arm.

```sh
cd Free-Family-Privacy
./setup.sh --images ../family-privacy-linux-arm64.tar
./tools/doctor.sh
```

On an Intel or AMD NAS, use `../family-privacy-linux-amd64.tar` instead.
Setup verifies the selected tar, imports three images and starts the
services. Docker needs access to the pinned PostgreSQL and nginx images.
Keep the default loopback binding. Avoid publishing ports from DSM.

To reach the sign-in page privately, run this on your **laptop**, replacing
the login and host with your own. Leave the tunnel running while you use it.

```sh
ssh -N -L 127.0.0.1:3101:127.0.0.1:3101 operator@machine.local
```

Open <http://127.0.0.1:3101> and enroll your authenticator. If your host
cannot report time synchronization, verify automatic time in DSM or the
Pi's system settings. Check your phone's time too. For regular access from
another device, configure [private HTTPS](install.md#use-it-from-other-devices).
Close the tunnel and disable SSH if you no longer use it.

Copy `.private` offline, separately from the encrypted archives. Run
`./tools/backup.sh` and [test a restore](../operations/recovery.md) before
upgrading. To restart with the same images, run `./setup.sh` again in the
same folder. If Docker removed a selected image, reload the matching tar.
