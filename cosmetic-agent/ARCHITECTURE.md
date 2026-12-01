<!-- BLINK_CANONICAL_ARCHITECTURE -->
# BLINK canonical architecture

Status: **Current source of truth**  
Source topology reviewed: **2026-11-28 (Asia/Taipei)**; live readiness not rechecked.

Deployment now splits Mac frontend/backend from school MI300X model services.
See `docs/architecture/RELEASE_AUDIT_2026-11-28.md` for current source evidence,
`docs/architecture/PLATFORM_DELIVERY_PLAN.md` for historical verification, and
`../ops/runtime/SPLIT_DEPLOYMENT.md` for launch instructions. Model APIs reach
the Mac through SSH loopback forwards. Do not restore the old all-in-one topology.

This file is the entry point for architecture decisions. Before changing the
backend, read the documents in [`docs/architecture/`](docs/architecture/README.md).
Dated documents elsewhere in `docs/` are historical or feature-specific unless
the architecture index explicitly promotes them.

## Production control plane

- Control scripts: `ops/runtime/{start,stop,status,restart}-production.sh` from
  the repository root, with the explicit `BLINK_RUNTIME_ROLE=mac|mi300x`.
- Backend environment: `cosmetic-agent/.env` only, relative to the repository root.
- Backend and Auth: port `8010`; port `8011` is not part of the production topology
- Mac frontend `3000`, Redis `6389`; private MI300X embedding `8002`, photo `8025`.
- TAIDE/router/vLLM are optional legacy paths disabled by default. Do not start
  them for progress checks. GPU testing restrictions are in root `AGENTS.md`.
- `verify_platform.sh` defaults to offline evidence only. Its exit 2 explicitly
  means live acceptance remains incomplete, not that GPU inference should be retried.

Do not launch production services with ad-hoc `nohup`, direct `uvicorn`, or an
old root-level restart script. Root-level legacy scripts are compatibility
wrappers that delegate to the runtime control plane.

## Code ownership

| Concern | Canonical location today | Direction |
|---|---|---|
| ASGI compatibility entry point | `api/api_server.py` | Keep thin; migrate registration to `app/main.py` later |
| HTTP routes | `app/api/routes/` plus remaining routes in `api/api_server.py` | Move one route group at a time |
| Cross-request security | `app/security/` | Evolve into middleware/dependencies without duplicating auth |
| Domain orchestration | `agents/` and selected `tools/` modules | Extract reusable business flows to `app/services/` |
| PostgreSQL access | `database/postgres/repositories/` | Canonical repository implementation |
| Database migrations | `database/postgres/migrations/` | Canonical schema history |
| API schemas | `app/api/schemas/` and `schemas/` | Consolidate by compatibility migration |
| Shared runtime concerns | top-level `core/` | Do not create a second `app/core/` yet |
| External/model calls | currently scattered | Centralize in `app/clients/` |

Never use `.bak`, `.old`, `.orig`, Notebook checkpoint, patch, crash dump, or
files under `/var/lib/jenkins/tomod/ops/archive/` as runtime source.
