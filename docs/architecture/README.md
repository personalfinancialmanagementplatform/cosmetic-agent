# Architecture documentation index

Status: **Canonical**  
Verified: **2026-09-25**

Read in this order:

1. [../../ARCHITECTURE.md](../../ARCHITECTURE.md) — operational source of truth.
2. [SYSTEM_ARCHITECTURE_AND_OPERATIONS.md](SYSTEM_ARCHITECTURE_AND_OPERATIONS.md) — complete architecture, feature guide, ports, restart procedures, and troubleshooting.
3. [PROJECT_REFACTOR_COMPLETION_REPORT.md](PROJECT_REFACTOR_COMPLETION_REPORT.md) — completed changes, validation, failures, open risks, and deployment status.
4. [API_ROUTE_INVENTORY.md](API_ROUTE_INVENTORY.md) — live API inventory, frontend evidence, protected routes, and retirement gates.
5. [PERFORMANCE_AND_CONCURRENCY_REPORT.md](PERFORMANCE_AND_CONCURRENCY_REPORT.md) — measured latency, concurrency, GPU, and monitoring findings.
6. [STAGING_PRODUCTION_ROLLOUT.md](STAGING_PRODUCTION_ROLLOUT.md) — Redis safety gates, staging worker matrix, and canary/rolling procedure.
7. [STAGING_TEAM_HANDOFF.md](STAGING_TEAM_HANDOFF.md) — exact assignments, forbidden actions, report format, and acceptance gates for the five team-owned tasks.
8. [SYSTEM_ARCHITECTURE.md](SYSTEM_ARCHITECTURE.md) — deployed services and data flow.
9. [DEPENDENCY_MAP.md](DEPENDENCY_MAP.md) — code and infrastructure dependencies.
10. [BACKEND_MIGRATION_PLAN.md](BACKEND_MIGRATION_PLAN.md) — safe path from the monolith.
11. [ARCHIVE_POLICY.md](ARCHIVE_POLICY.md) — what may be archived and how to restore it.
12. [DEAD_CODE_ARCHIVE_REPORT.md](DEAD_CODE_ARCHIVE_REPORT.md) — latest executed cleanup.
13. [REFACTOR_LOG.md](REFACTOR_LOG.md) — chronological failures, fixes, and verification results.

Supporting feature documents:

- [DATA_OWNERSHIP.md](DATA_OWNERSHIP.md) — data ownership boundaries.
- [KNOWLEDGE_AGENT_ARCHITECTURE.md](KNOWLEDGE_AGENT_ARCHITECTURE.md) — knowledge-agent-specific design.
- [TEMPORAL_FRESHNESS_ROUTING.md](TEMPORAL_FRESHNESS_ROUTING.md) — low-latency live/historical/versioned-data routing and provider gates.

## Document authority

- Files listed above describe the current architecture.
- Dated inventory documents outside this directory are snapshots, not authority.
- Feature documents remain useful within their feature scope, but must not override the production topology here.
- If code and documentation disagree, verify the runtime scripts and running process first, then update this documentation in the same change.
- AI-Stack remains externally administered; port 8200 is experimental/unmanaged and outside the managed production lifecycle.
