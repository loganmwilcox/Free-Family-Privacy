# Architecture decision · original household core

Accepted 2026-12-21 for Phase 1. [Review record](upstream-project-assessment.md) · [Quantitative comparison](capability-comparison.md) · [Source and licensing constraints](license-inventory.md).

## Decision

Use one original modular application with an explicit adult owner for each profile. Use FastAPI, SQLAlchemy and migrations for a shared case store, PostgreSQL in the household deployment and SQLite for isolated development where supported. Expose one local React application. Use a separate process for persistent scheduling. Restrict browser execution to isolated, tightly scoped work. The user interface, import system, scheduler and workers must respect the same deterministic authorization rules.

Selectively reuse data from Optery and Delistd, with separate files, notices and provenance. Never treat the existence of a route as permission to contact a broker. Use established libraries from the lockfiles for transport, cryptography, hashing, persistence and rendering. No upstream broker application, selector library, prose template or plugin runtime is incorporated.

## Alternatives evaluated against the same criteria

| Criterion | Fork OpenOptOut | Connect existing applications or engines | Original core and selected data |
|---|---|---|---|
| Per-adult isolation and consent | Replace cross-family privileges and several sharing assumptions | Replicate authorization in each engine and state store | One policy boundary and one subject per operation |
| Minimal disclosure and destination review | Change exhaustive email, ambiguity policy and confirmation defaults | Mediate separate templates, provider rules and side effects | Bind exact fields, purpose and destination to a reviewed action |
| Evidence and reappearance | Replace single-verdict confirmation and adapt resend logic | Reconcile incompatible concepts of sent, confirmed and absent | Keep observation, request, reply, verification and health distinct |
| Broker reach | Immediate access to a mature interpreter and 80 bundled specs, 38 manual | More lead lists and workflow examples with extensive overlap | Faster inventory import, slower independently validated live reach |
| Deployment and ongoing cost | Broad surface including plugins, optional search, fleet and SSO | Mixed ecosystems, duplicate stores, independent upgrade schedules | Fewer operational dependencies and one migration path |
| License and maintenance | AGPL obligations and per-component lineage review | Per-project update, data and combined-work review | Explicitly isolated third-party snapshots and library dependencies |

OpenOptOut was the strongest full application candidate. Starting from it would accelerate UI, mail and interpreter work. The features most important to this household would require coordinated changes in actor permissions, matching, form compilation, mail generation, confirmation handling, verification and scheduling. A superficial wrapper would leave alternative execution paths. The same privacy-sensitive rewrites would be needed for independent engines. The original approach costs more up front and deliberately leaves real broker automation unproven.

## Engineering contracts derived from the review

These are design constraints and regression criteria. Delivery status belongs in the implementation ledger.

| Evidence from source review | Family Privacy rule |
|---|---|
| OpenOptOut explicit profile grants and global privilege scopes | A system administrator has no implicit entitlement to another adult's vault. Revocation is checked at use. |
| OpenOptOut ambiguous names and exhaustive mail | Store identifiers independently. Do not authorize from a name or disclose an entire history. |
| Broker spec dry runs and OptOut assisted steps | Support limited data-only operations, allowlisted parameters and an auditable manual handoff. Reject script expressions, heuristic submission and challenge solving. |
| Market checksum fallback and Delistd updates | Record upstream revision and exact byte digest. Quarantine each new destination and suspend changed grants. |
| Delistd reply handling, journal and approvals | Correlate trusted recipient, sender and thread. Bind action approval to the current preview. Treat uncertain transport as requiring reconciliation. |
| RightOut scoped workers and direct observations | Expired work leases must distinguish a safe retry from a possible external side effect. Require separate valid observations, preserve inconclusive states and check each brand. |
| Gary23w operator groupings | Distinguish legal ownership, contact route, shared suppression scope and separate visible brands. |
| Scrubbr local comparison | Use independent corroboration and conflict detection. A score explains a recommendation and cannot authorize a request. |
| Optery directory and external reports | Preserve source, date and tier. Imported claims must remain distinguishable from independent evidence. |
| Data Takedown model result | No model output may assert verified removal, approve a recipient or override a checkpoint. |

## Reconsideration

Revisit a direct component import only after identifying its exact version, license chain, required data fields, egress, test fixtures, failure behavior and upgrade owner. Require a controlled migration path, proof that the host can cancel every effect and a recovery test for an interrupted submission. A direct integration still requires separate legal and technical validation per provider. No comparison in this decision is grounds to cancel an existing privacy service.
