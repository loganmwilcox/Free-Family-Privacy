# Family Privacy

A private, self-hosted workspace for two adults to review exposed information, plan privacy requests and keep evidence. Phase 1 includes an offline simulator and an owner-controlled household mode. No subscription, commercial AI, third-party scraping service or hosted database is required.

**No live broker integration is commissioned.** The catalog contains 2,141 candidates, including the reconstructed 648 standard and 303 custom targets. Forty have individually researched review guidance. Zero have demonstrated live discovery, dispatch or independent verification. Keep the existing subscription during side-by-side validation.

## Try it locally

Use a non-root Linux account with Docker Compose v2, Python 3.12 and about 4 CPUs, 8 GB of RAM and 40 GB of encrypted storage. From a fresh checkout run

```sh
./tools/demo.sh
```

Open [the local demo](http://127.0.0.1:3101). It automatically opens the shared **synthetic** household. Anyone with local access can use the demo. Never enter real data, credentials, messages or exports in it. The sample uses separate keys, a separate PostgreSQL volume and reserved test domains.

1. Select **Run scan**, then open **Exposures** and search for *Atlas Search*.
2. Inspect the matched signals, exact destination and two proposed fields. Choose whether to allow repeat removal, approve, simulate submission and process confirmation.
3. Check for absence twice, at least one second apart in this accelerated lab. Each check reads the original URL and a fresh search. Only the second can establish verified public absence.
4. Simulate reappearance. With recurring approval, the replacement URL opens another submission. Without it, review the new proposal. No request leaves the simulator.
5. Try an ambiguous match, a paid result and a human challenge. Switch to Jordan to see the limits of a read-only grant. Reports separates the real catalog from simulated activity.

To stop the demo and preserve its database, run

```sh
docker compose -p family-privacy-demo -f compose.yaml -f compose.demo.yaml down
```

## Household evaluation

Follow the [installation and commissioning guide](docs/deployment/install.md) and [household walkthrough](docs/privacy/onboarding.md). Use only synthetic records during development. Household mode requires an exact private HTTPS origin, two separately provisioned accounts and authenticator enrollment. It starts with empty profiles and no monitoring consent. Leave network access restricted.

The household build can reconcile reports, record owner observations, flag uncertain matches, track multiple visibility surfaces, maintain private URL targets, draft voluntary and Tennessee requests, review local replies, schedule follow-ups and export minimized aggregate reports. It cannot search a real broker, file a request or prove suppression on a real site. The optional read-only IMAP client needs separate network review. No personal information is sent to AI.

## Engineering reference

| Area | Start here |
| --- | --- |
| Design and storage | [Architecture](docs/architecture/system.md) · [Cases and verification](docs/architecture/cases.md) |
| Security | [Disclosure](SECURITY.md) · [Threat model](docs/security/threat-model.md) · [Impact assessment](docs/privacy/impact.md) · [Independent review](docs/security/independent-review.md) · [Account audit](docs/security/auth-review.md) |
| Research | [Upstream implementations and SHAs](docs/research/upstream-project-assessment.md) · [Comparison](docs/research/capability-comparison.md) · [Reuse decision](docs/research/reuse-decisions.md) · [Licenses](docs/research/license-inventory.md) |
| Coverage | [Source reconciliation](docs/research/broker-source-assessment.md) · [Matrix](docs/brokers/coverage.md) · [Adapter guide](docs/brokers/adapter-development.md) |
| Workflows | [Migration](docs/migration/optery.md) · [Tennessee](docs/privacy/tennessee.md) · [Mail](docs/operations/mail.md) |
| Operations | [Recovery, updates and troubleshooting](docs/operations/recovery.md) · [Test suite and local development](docs/testing/validation.md) |
| Delivery | [Engineering report](docs/engineering-report.md) · [Requirements ledger](docs/implementation-ledger.md) · [Release notes](CHANGELOG.md) · [Future engineering rules](AGENTS.md) |

This repository includes separately licensed directory adaptations. Respect [third-party notices](THIRD_PARTY_NOTICES.md) and the noncommercial share-alike terms for the applicable [dataset](app/catalog/README.md). No rights in a broker's service are implied.
