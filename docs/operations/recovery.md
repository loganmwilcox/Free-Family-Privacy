# Operations and recovery

## Wave 3 preview

Keep the pre-upgrade source revision, matched images, archive and recovery
material. Migration `f507c0de0005` adds resumable public checks. A restart
keeps the queue. A fresh restore excludes checks, browser sessions and
credentials for Autopilot. Earlier archives may still contain sensitive
credentials. After restore verify processing is stopped, compare outstanding
delivery holds, reconnect the mailbox and review your permissions. Restart
a dry run separately. A changed recipe cannot reuse a previous approval.
Roll back only by restoring the prior archive under the matching prior
version in a separate empty project. Do not point an old image at a newer
database. A local status cannot recall an external send.

Run these commands from the project root with the intended Compose project and files. For household mode use the default `compose.yaml`. For the local simulator, use a separate shell with `export COMPOSE_FILE=compose.yaml:compose.demo.yaml COMPOSE_PROJECT_NAME=family-privacy-demo`. Avoid commands that delete volumes.

## Upgrading to 0.5.0

1. Revoke browser and assistant sessions, stop processing, save the current image tag and revision and keep a fresh encrypted archive with both recovery keys protected separately. Never copy private materials into source control.
2. Follow the upgrade procedure below. After the 0.4.0 merge revision `e8b2f6a9c4d3`, `f501a1b2c3d4` adds guardian reviews and `f502e6a12bd3` adds browser grants and task details. Run `alembic check` through the migration service. Keep the pre-upgrade image and archive for rollback to a new project.
3. Recheck emergency stops, profiles and broker pauses. Existing mail approvals lack the connection revision. Review outstanding requests and approve again. Select the everyday email alert destination again and run a new test. Other channels and agent access require their own approvals. Both agent switches, `FP_AGENTS` and `FP_AGENT_FORMS`, default to off. Load fresh browser helper packages. Older formats no longer work.
4. Logical snapshots omit web sessions, assistant and browser grants and dependent records. An old snapshot can predate a request. Compare provider history before restarting any sending. Restore disables processing, discards guardian reminders and marks interrupted browser work for attention. Any admitted task stays held as uncertain. Check the actual result and reconcile it in Action Center. A replacement client never extends the original deadline. Re-enroll dependents only after confirming current authority.
5. To roll back, restore the pre-upgrade archive with its original image. A downgrade drops new records. Never run a previous version against the upgraded database or assume older authorizations remain valid.

## Routine checks

```sh
docker compose ps -a
docker compose exec -T api python -m app.cli check
docker compose exec -T worker python -m app.cli worker-health
docker compose run --rm -T --no-deps migrate alembic current
./tools/support.sh
```

The support command writes a private JSON file with version, mode, database family, control flags, stop status, worker availability and job-state counts. No IDs, destinations, URLs, raw exceptions, headers or vault records. Inspect it before sharing. There is no automatic upload. HTTP `/healthz` uses the configured Host and checks database access and worker freshness. A worker heartbeat older than 120 seconds is stale.

Review failures and deadlines daily. Reconcile uncertainty manually before retrying. Re-evaluate routes and stale contacts monthly from attributed sources. Refresh offline snapshots only after reviewing changes and licensing. Frequency preferences and stop semantics are documented in [architecture](../architecture/system.md). Rotate sensitive data by approved migration. Do not replace a key and expect an existing database to decrypt.

## Stop and account recovery

An adult can stop the household in the app. An operator with physical host control can also run

```sh
docker compose exec -T api python -m app.cli stop
```

Stop all containers and block egress first if the host is compromised. On a trusted recovery host, independently establish the adult's identity and authority. Keep the gateway private and other sessions closed. While the installation is stopped the operator can run

```sh
docker compose run --rm --no-deps api python -m app.cli reset-access adult-one
```

The adult enters a new passphrase at the terminal. Old sessions and the old TOTP seed are removed. Reset also invalidates invitations issued by this account and any checklist or sending permissions it gave or received. The action is audited. Re-enroll immediately while controlling physical access. Only a fully enrolled administrator can resume in the UI. A processing stop pauses jobs and external handling, including routine retention. It is not a lock on reading local records, erasure or encrypted backup creation.

## Back up

```sh
./tools/backup.sh
```

The optional Compose backup process also takes a snapshot at startup and every 24 hours. Its default retention is 14 days for scheduled archives. It requires an encrypted filesystem supporting atomic hard links. The backup mount is `./backups` or `./backups/demo` for the lab. Protect storage, test backups quarterly and copy archives to private offline media. Keys and operator configuration are deliberately excluded. Both the original vault key and the independent backup key are needed for recovery.

The app uses a transactionally consistent logical snapshot, bounded to roughly 100 MiB of serialized rows. PostgreSQL uses repeatable read. The archive includes account hashes, TOTP envelopes, encrypted DROP filings and review reminders. It excludes browser sessions, unused invitations, checklist grants, pending and accepted sending permissions, and dependent records. Restore keeps dispatch stopped. Recheck the filing and remaining recipient groups before approving email again. The entire archive is authenticated and encrypted. A size error requires a separately managed encrypted native PostgreSQL backup. Do not log or write plaintext dumps as a workaround. Keep a release version and dataset revision with every archive.

After restoring, reconnect each mailbox. Both parties must confirm a new
[delegated plan](household.md#authorize-an-adult-to-send-a-plan) before it can
send. Old stop codes and printed slips cannot reactivate a plan. Downgrading
migration `f506c0de0004` disables affected mail grants and halts linked browser
work or holds possible submissions for reconciliation. Check the sent folder
and any outstanding visits before authorizing a replacement.

## Restore without overwriting a database

1. On an isolated recovery host check out the exact archived release. Rebuild its image. Supply the matching vault and backup keys and a private operator configuration. To provision fresh database passwords, put only the two original key files with mode 0600 into an operator-owned 0700 secret directory and run `python3 -m app.bootstrap --recover` (add `--directory .private/demo` for a synthetic drill). This option is for a fresh database only. A local rehearsal can also use a separate project with the existing complete secret set. Use the correct household or demo mode. Place the archive in the appropriate restricted backup mount. Review the release and keys before opening data.
2. Choose a unique new project. The script refuses existing containers, retained project volumes and alternative database mounts before migrations. Keep the project under exclusive control throughout the restore. It starts only the database, runs migrations without commissioning, then restores only to empty application tables. Never run the normal startup before restoring.

```sh
COMPOSE_PROJECT_NAME=fp-restore-drill ./tools/restore.sh manual-YYYYMMDDTHHMMSSZ.fpb
```

3. Confirm the reported key and database checks pass and processing is stopped. The application drops delegations and session recovery, increments profile policy versions, disables consent, suspends every subject and flags interrupted jobs for review. Old passwords and authenticator seeds are present in the archive. Reset affected accounts offline if unsure about old credentials. Review erased profiles, imported claims and old permissions with each adult.
4. Keep the original database unchanged. If this is a drill, stop the drill database with `COMPOSE_PROJECT_NAME=fp-restore-drill docker compose stop db` and dispose of the dedicated recovery volume under the household storage policy. For a cutover, stop the original stack, explicitly select the restored project, start the restored services, re-enroll if needed, and obtain new consent per adult. Reconcile pending work before an administrator resumes. **Letters sent after the backup was made are shown as queued.** Before approving Autopilot again, compare them with the Sent folder of the connected mailbox. Mark the ones already sent as handled, or a broker gets the same letter twice. Never run two active copies of a household database.

## Upgrade and rollback

Record `git rev-parse HEAD`, current Alembic revision, image tag and configuration. Verify a fresh encrypted backup and review both dependency locks, migrations, notices and the changelog. Stop processing and workers. Test the candidate build on a separate synthetic installation first. Use an immutable `FP_TAG` per release, preserve secret files, rebuild and run `docker compose up --no-build -d --wait`. Verify migration exit, login, worker health, authorization and reports before resuming. Restore into a matching schema by default. Archives made by 0.3.0 and 0.4.0 can be restored with this release. Missing tables stay empty and missing columns get their defaults. For a breaking schema change restore the previous archive to a new database using the previous image. Do not downgrade a live database or copy old consent blindly. From `b4c9d2e8f1a3` (0.3.0) the history splits into `c5d1a7f3e920` and `d47014d4c1ab`. `e8b2f6a9c4d3` joins them, so an installation on any of the three upgrades to the same schema. On PostgreSQL a failed migration rolls back as a whole. Fix the cause and run it again. `./update.sh` makes a backup, and `./setup.sh` stops the services that write before it migrates. Run the complete migration service including `python -m app.cli commission` with processing stopped. Commission and restore use the vault key to date old owner references, remove ambiguous cumulative URLs and preserve workflow states and deadlines. A missing history prefix can require recording a listing again. A first recheck seeds the matching-field baseline. Downgrading drops the new tables and cannot recover expired references. Reapprove email after the upgrade. Assistant grants and sessions are excluded from snapshots.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| Unexpected host or origin | Match `FP_ORIGIN` exactly, including nonstandard ports. Preserve Host through both proxies. The demo uses 127.0.0.1 explicitly. |
| Login fails | Check clock synchronization, new TOTP interval and temporary throttle. Protect first enrollment. Reset locally only after identity verification. |
| Invalid vault or database | Verify mode, service file access and original keys. Stop immediately if a data volume appears to be the wrong installation. |
| Worker offline | Check database health, migration exit and worker health command. Restart the worker after resolving configuration. A stale lease expires in 180 seconds. |
| Quarantined integration | Review the last good observation and failure cause. A paused or failed check cannot establish a successful outcome. Retry a dead local job only after resolving the cause. |
| Catalog checksum mismatch | Restore reviewed source files and matching pins together. Do not disable validation. |
| Report upload rejected | Reduce the file to the minimum supported fields and type. Use the separate offline converter for redacted documents. |
| No website is searched automatically | Expected. Public checks are done by the adult. See [household operations](privacy-operations.md). |
