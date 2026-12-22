# Local report migration

The importer accepts explicitly mapped tables. An authenticated customer export was unavailable during development. No proprietary schema, field meaning, file authenticity or vendor verification quality has been established. Importing needs no connection to the service that wrote the report. Historical claims never create cases, prove identity, authorize disclosures, change the broker directory or establish household verification.

## Prepare one adult's report

1. Save an encrypted original outside the repository on a trusted device. Work on a minimized copy in a private encrypted directory. Never upload the original to a model, conversion website or bug report. In the demo use **synthetic data only**. Other demo users can see that account.
2. Split by individual before uploading. Remove unrelated people, credentials, authentication information, financial and identification numbers, private notes and unnecessary columns. Use a plain text editor with no active document handling. Keep a separate copy of any redacted evidence.
3. Use UTF-8 comma-separated CSV, tab-separated data or a JSON array of flat objects. A JSON object with exactly one array is also accepted. JSON cells can be strings, integers, booleans or null. Normalize dates to YYYY-MM-DD and distinguish different events with separate rows. Profile links must be HTTPS without credentials, ports, query strings or fragments. Omit tokenized or questionable URLs. The application never visits them.
4. Sign in as the subject. Authorize the profile, resume processing, then open **Reports → Report imports** or **Settings → Report imports**. Choose **Import report**, confirm the named adult and inspect sample rows. Guessed column mappings are suggestions based on generic labels. Only broker name is required. Map each column once. Skip any value you do not understand.
5. Select **Preview reconciliation**. Review recognized, unmatched and duplicate row counts and the first ten distinct records. Check all rows offline before committing. Changed mappings, catalog matches or duplicate results require a new preview. A failed preview commits nothing. To discard an abandoned staging session, use **Rollback** in history.
6. Select **Import report** and review **Report comparison**. Open individual claims to see supplied values and any sanitized screenshot. Audit ambiguous names and domains offline, then roll back the affected batch and reimport a corrected copy. A profile owner can roll back even while processing is paused. Local findings are unaffected.

A synthetic example exercises the demonstration directory. These are generic column names chosen for this example.

```csv
Broker,Status,URL,Date,Verification
Atlas Search,Exposed,https://atlas.test/example,2025-07-01,
Beacon Data,Removed,https://beacon.test/example,2025-07-02,Confirmed
Missing Brand,Pending,,,
```

## Comparison and limits

* Catalog matching requires a unique normalized name or alias. If a URL is supplied, its host must agree with a recorded domain. Merely matching the name does not establish identity or controller relationships. Unresolved names appear as gaps. The comparison counts recognized broker IDs and distinct unresolved labels. Unique entries are catalog IDs absent from the report, including unsupported entries. A demo catalog includes fixture brokers.
* Exposed and removed count distinct historical records using explicit status labels in `app/migration.py`. Unknown statuses are retained and counted separately. Multiple listings and different dates remain distinct. New local exposures count currently confirmed or reappeared brokers missing from prior exposed claims. Conflicts flag opposing public observations and historical labels at the same broker, even if elapsed time could explain a change. Investigate manually.
* Verification gaps count reported removals and positive verification claims of uncertain status without a healthy, independently verified public absence for the same broker and URL on or after the imported date. Missing dates or URLs leave a gap. Even a matching check cannot prove internal deletion or subscriber visibility.
* Exact duplicate keys use broker ID or normalized label, retained URL, date, case-folded status and verification, and screenshot digest when present. An existing claim belongs to its first retained batch. A skipped duplicate does not become a second copy when the earlier batch is rolled back.
* The service caps each file at 4 MiB, 2,500 rows, 64 columns, 75,000 cells and 2,048 characters per cell. Use short status and verification labels up to 100 characters. Each profile allows three staged batches, 100 committed batches and 10,000 active claims. Split larger reports offline. Suspected sensitive headers or numbers and malformed tables may be rejected. Filtering cannot replace human minimization.
* Staging encrypts the complete parsed table locally for review. It expires after 24 hours and is removed during scheduled retention or on rollback. Committing replaces it with mapped, deduplicated fields and provenance. An authenticated owner can inspect source digest and column mapping with `POST /api/import/provenance` and a JSON body containing `profile_id` and `import_id`. File names are discarded. The upload digest identifies bytes. Any source digest declared inside a package is untrusted.
* Rollback drops live encrypted data and keeps an opaque history row with counts until profile retention. Committed imports also age out under that policy. Cleanup may wait for the worker and processing to resume. Old encrypted backups, database logs and original files may still contain prior information. Apply independent backup expiry, and account for deletions after restoring a snapshot.

## Optional isolated PDF and screenshot converter

The web process rejects binary uploads. Build the separate, pinned converter from the repository root before handling files. No credentials, household volumes or database access belong in this container. Build-time package downloads require normal TLS verification.

```sh
docker build -f docs/migration/Dockerfile -t family-privacy-docs:local .
```

Run the following in a private encrypted working directory outside the repository. Standard input carries the document. The output JSON is **plaintext and untrusted**. Use new output names and remove these temporary copies according to your storage policy. The command disables networking, container logs, writable root storage and capabilities. It uses an unprivileged user and limits CPU, memory and processes.

```sh
umask 077
convert_private_document() {
  docker run --rm --network none --read-only --pids-limit 16 --memory 384m \
    --cpus 1 --security-opt=no-new-privileges:true --cap-drop ALL \
    --ulimit cpu=20:25 --log-driver none -i family-privacy-docs:local "$@"
}

convert_private_document pdf --inspect < report.pdf > inspection.json
convert_private_document pdf --delimiter '|' --skip 0 < report.pdf > table.json
convert_private_document png --redacted --broker 'Atlas Search' --status exposed \
  < redacted.png > screenshot.json
```

* Inspect escaped PDF text locally. Only a report whose extracted rows form an explicit delimited table with a header can be converted directly. Choose comma, pipe, semicolon or `tab`. Use `--skip` for preceding nonempty lines. For irregular layouts, manually transcribe only reviewed fields into a clean table. Inspection output is unsuitable for direct import. There is no OCR or support for password-protected PDFs. Text extraction can change layout and row order. Do not follow embedded links.
* Redact every sensitive region irreversibly **before** conversion. The required flag acknowledges your own review. The tool cannot identify people or mask visible text for you. Only one nonanimated PNG up to eight million pixels per conversion is supported. It flattens transparency, discards ancillary metadata and produces a grayscale raster up to 1,024 pixels per side. Specify only the public broker name and `removed`, `exposed` or `unknown`. The server validates byte count and dimensions and generates a fresh PNG only for an explicit owner view.
* Input is limited to 16 MiB, PDF length to 40 pages, and output to 4 MiB. Review the package, then import `table.json` or `screenshot.json` as above. The screenshot becomes its own historical claim. Never mount a Docker socket, home directory, private keys or report folder into this converter. Use a disposable, offline machine when additional containment is needed.

## Validation and next export

Run `pytest tests/test_migration.py tests/test_rights.py` in the development environment. The tests cover schema inspection, malicious inputs, owner and delegate isolation, preview binding, duplicate rows, rollback, claim separation, evidence checks, expiry, CSRF, authenticated multipart requests, statutory conditions and dates. They generate a synthetic text PDF and a PNG with transparent pixels and private metadata, invoke the CLI and check its output. Both isolated Docker commands were also exercised with synthetic input on Linux. The test build temporarily mounted the workspace CA bundle for package installation.

When the first real export becomes available, inspect it locally without committing it. Confirm data types, person assignment, time zone, URL semantics, status vocabulary, screenshots, row counts and overlapping brokers. Create a synthetic schema-equivalent fixture for any parser changes and review it before sharing. Run parallel household checks across multiple monitoring cycles before drawing conclusions about coverage or reliability.
