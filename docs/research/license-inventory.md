# Third-party license inventory

Engineering record, 2026-12-21. This is a source and redistribution checklist, not a legal opinion. Revisions, dates and source links are in the [upstream assessment](upstream-project-assessment.md). See [third-party notices](../../THIRD_PARTY_NOTICES.md) for packaged materials. Never infer that a repository license grants rights to access a broker's site, send a request, process another person's records or reuse third-party content merely linked by that repository.

## Data included in this application

| Source | Terms and scope | Provenance and treatment |
|---|---|---|
| Optery, Inc. © 2025 | [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/legalcode) | Directory `data/data-brokers.json` at `34c52409dea9accbc9bbcc0d929c534101ce3ca9` and comparison data at `bc8c0e49e53af4555d07cb345f65515e63dcb9d3`. The reduced current snapshot and derived change records remain under the same license. Preserve attribution, original source, license link and change descriptions. Noncommercial use only. Do not add conflicting restrictions or technical controls to redistribution. |
| Delistd © 2026 digisamroc and Drumandbytes OÜ | MIT under the upstream root license | Selected fields from `data/brokers.yaml` at `18f936031c0c7d7feab9c65a9603d9efac87250a`. Preserve the complete copyright and permission notice including disclaimer. Treat any independently protected third-party material according to its own terms. |

The sanitized source projections in [app/catalog](../../app/catalog/) are separate files. Their [Optery license](../../app/catalog/OPTERY-LICENSE.md) and [Delistd license](../../app/catalog/DELISTD-LICENSE.txt) accompany them. [The projection utility](../../tools/registry_snapshot.py) records expected upstream revisions and byte digests. Transformations include field selection, website hostname normalization, filtering candidate links and role addresses, classifying Expanded Reach separately and omitting descriptions, notes and personal contacts. The change history compares selected fields. The supplied inventory credits Optery under CC BY-NC-SA 4.0. Its ten-row reconciliation projection in `optery-reconciliation.jsonl`, consisting of nine pricing-only leads and one tier discrepancy, retains those terms. The source plan and CSV remain local.

Keep source attribution with any exported data. Do not distribute a combined adapted directory under the application license. Review share-alike, attribution, database rights and noncommercial restrictions before sharing any combined export outside the household. Do not include household evidence in a public reproduction bundle. No ongoing access to an Optery account is needed to read these snapshots.

## Software and catalogs inspected only

| Project | Evidence at reviewed revision | Decision and obligations if reuse changes |
|---|---|---|
| OpenOptOut | `LICENSE` grants AGPL-3.0-or-later. `CREDITS.md` identifies incorporated AGPL-3.0-only portions, MIT notices and third-party CC BY-NC-SA references. | No copy. A modified network-accessible AGPL program would require an appropriate Corresponding Source offer to remote users under §13. Distribution also triggers applicable source and notice terms. Evaluate version restrictions and each dataset separately. |
| OpenOptOut broker definitions | `LICENSE` AGPL-3.0-or-later. Five spec source notes identify OptOut. | No copied definitions, selectors or written instructions. Review embedded provenance before any future use. |
| OpenOptOut market | `LICENSE` MIT © OpenOptOut Contributors | No import. Its license does not relicense referenced packages. Retain MIT notice if code is later used. |
| OptOut | `pyproject.toml` and README specify AGPL-3.0-only. The linked root LICENSE file is absent. | No import. Clarify grant and obtain complete license text before reuse. |
| RightOut | MIT © RightOut contributors, with `THIRD_PARTY_NOTICES.md`, bundled skill notices and package SBOM | Design reference only. Keep notices and review bundled and host dependencies separately if adopted. |
| Data Takedown | No license grant found in the root tree, package metadata or README | No code or data reuse. Public availability alone is insufficient. Its YAML duplicates Eraser. |
| Eraser | README declares MIT, no complete root license file found | No direct reuse. Delistd's full notice identifies both the original author and fork maintainer. |
| Gary23w broker tool | MIT in `LICENSE` and package declaration | Ideas only. Registry and third-party source terms would need separate review. |
| Scrubbr | MIT © jamessk22 | Study only. Preserve license on any future substantial copy. |
| PrivacyBot | No general root grant located. A generated frontend bundle contains component notices. | No import. Bundle notices do not establish rights to the project or service list. |
| DSRHub | Apache-2.0 in `LICENSE` | No import. Retain applicable copyright, license and NOTICE material and indicate modifications if redistributed. |
| Hermes Agent / Unbroker | Root MIT © 2025 Nous Research. Referenced skill metadata also indicates MIT. | Research only. Catalog provenance requires separate review. |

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
