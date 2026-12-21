# Installation and commissioning

## Boundaries

Use a private Linux machine with encrypted storage. The planning target is four virtual CPUs, 8 GB RAM and 40 GB free space. This release was exercised with local synthetic records. Sizing is an estimate, not a load-test result. Reserve space for PostgreSQL WAL, backups and image updates. No production deployment is part of development.

Use current Docker Engine with Compose v2 supporting `--wait`, a non-root operator, Python 3.12 for the secret initializer and a clock synchronized for TOTP. Packaging uses locked versions and image digests. Build-time access to package registries is required for a cold build. Never turn off TLS checks. An enterprise trust bundle may be supplied during the build only with `docker build --secret id=build_ca,src=/path/to/trusted-ca-bundle -t family-privacy:local .`.

## Isolated demonstration

Run `./tools/demo.sh` from the project root. On a system with an enterprise package proxy, use `FP_BUILD_CA=/path/to/trusted-ca-bundle ./tools/demo.sh`. Open exactly `http://127.0.0.1:3101` in a local browser. Use SSH forwarding from a trusted computer for a remote machine. If needed, set `FP_PORT` to a free loopback port before launch. Never expose this origin to the LAN or Internet. The demonstration gives every visitor the same synthetic account and an explicit read-only view of a second profile. It has a second database project, a separate key directory and no direct mail or live broker access.

To exercise optional backups set `COMPOSE_FILE=compose.yaml:compose.demo.yaml` and `COMPOSE_PROJECT_NAME=family-privacy-demo` in the shell before using the recovery commands. For a household install start a different shell without those settings. Do not reuse demo volumes or keys. Stop the demo or use a different port.

## Household installation

1. Read [security](../../SECURITY.md), the [threat model](../security/threat-model.md) and [limitations](../implementation-ledger.md). Keep the host patched. Use private DNS, LAN ACLs or a private VPN. No public port forwarding. Keep Docker access limited to trusted operators.
2. From a new checkout on the operator's encrypted volume prepare non-public configuration and strong random keys. Reserve the `synthetic-demo` image tag for the isolated demonstration. Use a new `.env` and a new secret directory for the first boot only. The helper initializes a fresh directory or checks an existing complete set. It refuses partial sets, unsafe file permissions and duplicate secrets. It cannot recognize an entirely lost directory or detect substitution of a well-formed key. On an existing database restore missing secrets from secure recovery media instead of regenerating them.

```sh
umask 077
cp -n .env.example .env
mkdir -p backups
python3 -m app.bootstrap
id -u
id -g
```

3. Set `FP_UID` and `FP_GID` in `.env` to the non-root numeric owner of the private files. Set `FP_ORIGIN` to your exact private HTTPS origin without a trailing slash, path, query or credentials. Leave all external flags false. The default key directory contains vault and backup keys plus three database passwords. The host directory and files should be 0700 and 0600 respectively. The application uses Compose secret mounts. Keep an encrypted offline recovery copy of both encryption keys, separate from archives. Use a separate location for normal backup-key custody when scheduled backup is off.
4. Configure an established TLS terminator on that host. A minimal Caddy example for a private LAN with trusted local CA is below. Configure private DNS and trust the CA on each adult's device. Do not accept browser certificate warnings. The gateway expects the exact public-facing Host and Origin. Disable proxy analytics, access logs, request recording and upload spooling to persistent storage. Keep the upstream on loopback.

```caddyfile
privacy.home.arpa {
    tls internal
    reverse_proxy 127.0.0.1:3101
}
```

5. Validate the configuration, build and start. The migration container runs to completion before the worker or API. Runtime roles cannot create tables. No database port is published. The gateway listens only on `127.0.0.1`.

```sh
docker compose config --quiet
docker compose build api
docker compose --profile backup up --no-build -d --wait
docker compose --profile backup ps -a
docker compose exec api python -m app.cli check
```

The backup profile is optional. Without it, arrange regular encrypted backups using [the recovery guide](../operations/recovery.md). If Docker maps host users differently, check read access inside the non-root container and correct the mount ownership. Never make secret files world-readable.

6. With both adults present, provision each account individually. Use opaque handles instead of names or addresses. Each adult types a distinct long passphrase directly at the interactive prompt. Neither passwords nor TOTP secrets belong in shell history.

```sh
docker compose exec api python -m app.cli create-user adult-one --admin
docker compose exec api python -m app.cli create-user adult-two
```

7. Each adult privately completes the first sign-in, protects the authenticator secret, enters a current code, signs out, and confirms a new login with a fresh code. A pre-enrollment session cannot open household data. Protect this first enrollment against anyone who might know the temporary password. Never share a device session between adults.
8. Use the [walkthrough](../privacy/onboarding.md). Confirm each profile starts empty and unconsented. Rehearse with synthetic entries only. Check isolation before granting read-only access, then verify revocation. Exercise household stop and administrator resume, individual pause, broker pause, a local report, a manual task and a restore drill. Check `app.cli check` again. Its local checks cover number of adults, MFA, administrator, consent, mode, worker and stop state. Independently verify TLS, host storage, backup recoverability and operator access.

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

Load it explicitly using `docker compose -f compose.yaml -f .private/catalog.override.yaml up --no-build -d --wait`. Restart after file replacement. Never point this global overlay at a personal report. Use [profile-scoped migration](../migration/optery.md) instead.

## Control behavior

* `FP_EXTERNAL_REQUESTS`, `FP_EMAIL`, `FP_CONFIRMATIONS` and `FP_UPDATES` are separate disabled settings. Attempting to turn them on fails validation in this release. There is no hidden external send switch.
* `FP_DISCOVERY` and `FP_RECURRING` cannot enable household network behavior. Household mode rejects enabled values. A local scan creates review work. The demo's simulator is available independently of external discovery and enables recurring simulated remediation with explicit approval.
* `FP_CONCURRENCY` allows 1–4 worker threads. Use one for SQLite development. PostgreSQL row locks are the deployment concurrency boundary.
* `FP_AI` and `FP_AI_MODEL` are optional. Only loopback advice from a local Ollama process is supported. Ordinary Compose has no model and the deterministic path is complete. See [architecture](../architecture/system.md).
* `FP_MAIL_FILE` is an advanced worker-only option outside the stock isolated stack. See [mail security](../operations/mail.md). Keep mail transmission and automatic link processing disabled.

Do not commission any real integration until its route and permissions are independently assessed, the household authorizes that use, and the external-effect recovery and egress design is reviewed.
