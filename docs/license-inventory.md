# Third-party license inventory

The 0.5.0 gateway uses the existing runtime dependencies. The optional agent browser installs Playwright (Apache-2.0), greenlet (MIT and PSF-2.0) and typing-extensions (PSF-2.0) from the hashed `requirements-agent.txt`, and downloads Playwright's Chromium build (BSD-3-Clause and bundled third-party terms) to the owner's computer. None of it is redistributed here. The import adapters interpret a small schema.org vocabulary locally. No additional dataset, third-party code, SDK, model or remote context was bundled. Existing source attribution, data licenses and checksums remain in effect.


Engineering record, 2026-12-21. This is a source and redistribution checklist, not a legal opinion. Source revisions and digests are in the [catalog notes](../app/catalog/README.md). See [third-party notices](../THIRD_PARTY_NOTICES.md) for packaged materials. Never infer that a repository license grants rights to access a broker's site, send a request, process another person's records or reuse third-party content merely linked by that repository.

## Data included in this application

| Source | Terms and scope | Provenance and treatment |
|---|---|---|
| Optery, Inc. © 2025 | [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/legalcode) | Directory `data/data-brokers.json` at `34c52409dea9accbc9bbcc0d929c534101ce3ca9` and comparison data at `bc8c0e49e53af4555d07cb345f65515e63dcb9d3`. The reduced current snapshot and derived change records remain under the same license. Preserve attribution, original source, license link and change descriptions. Noncommercial use only. Do not add conflicting restrictions or technical controls to redistribution. |
| Delistd © 2026 digisamroc and Drumandbytes OÜ | MIT under the upstream root license | Selected fields from `data/brokers.yaml` at `18f936031c0c7d7feab9c65a9603d9efac87250a`. Preserve the complete copyright and permission notice including disclaimer. Treat any independently protected third-party material according to its own terms. |

The sanitized source projections in [app/catalog](../app/catalog/) are separate files. Their [Optery license](../app/catalog/OPTERY-LICENSE.md) and [Delistd license](../app/catalog/DELISTD-LICENSE.txt) accompany them. [The projection utility](../tools/registry_snapshot.py) records expected upstream revisions and byte digests. Transformations include field selection, website hostname normalization, filtering candidate links and role addresses, classifying Expanded Reach separately and omitting descriptions, notes and personal contacts. The change history compares selected fields.

Keep source attribution with any exported data. Do not distribute a combined adapted directory under the application license. Review share-alike, attribution, database rights and noncommercial restrictions before sharing any combined export outside the household. Do not include household evidence in a public reproduction bundle. No ongoing access to an Optery account is needed to read these snapshots.

## Local software dependencies

The following summarizes metadata read from the installed Python distributions and npm lock during implementation. The locks control actual selected versions. Preserve dependency license files and bundled native-library notices. This list is not an SBOM for a Docker base image, a vulnerability scan or proof of compatible redistribution for future versions.

| Component | Declared terms in reviewed package metadata |
|---|---|
| FastAPI, SQLAlchemy, Alembic, Pydantic, Pydantic Core, Argon2-CFFI, PyOTP | MIT |
| Starlette, Uvicorn | BSD-3-Clause |
| cryptography | Apache-2.0 OR BSD-3-Clause |
| python-multipart | Apache-2.0 |
| psycopg and psycopg-binary | LGPL-3.0-only. Keep separable, retain license, permit replacement and preserve source access and applicable notices when redistributing binaries. Inspect bundled native components independently. |
| React, React DOM, scheduler | MIT |
| Lucide React | ISC plus MIT for the indicated Feather-derived icons. Keep the entire bundled license. |
| Inter via Fontsource | SIL OFL-1.1. Preserve copyright and license with distributed font files, including any subsets. Respect reserved names when modifying. |
| Vite, Prettier, pytest and Ruff | MIT |
| TypeScript and Playwright | Apache-2.0 |
| HTTPX, pypdf | BSD-3-Clause |
| Pillow | MIT-CMU |

Other transitive notices in this environment include MPL-2.0, PSF-2.0 and BSD variants. Inspect `requirements.txt`, `requirements-dev.txt`, `web/package-lock.json` and installed distribution license directories for the release being shipped. Check browser and operating system licenses independently. On dependency changes, regenerate and inspect package and image inventories before distributing a prebuilt release.
