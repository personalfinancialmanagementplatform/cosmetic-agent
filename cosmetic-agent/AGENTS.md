# BLINK repository instructions

These rules apply to the entire `cosmetic-agent` repository.

1. Read `ARCHITECTURE.md` and `docs/architecture/README.md` before structural work.
2. Treat `api/api_server.py` as the current compatibility ASGI entry point. Do
   not change `uvicorn api.api_server:app` until the staged migration checklist
   has passed.
3. Use only `cosmetic-agent/.env` for Backend/Auth configuration. Never restore
   `backend-8010.env`, `auth-8011.env`, or a separate 8011 service.
4. The only production control scripts are under this checkout's
   `ops/runtime/` (one level above the backend). Do not start model/API processes with
   ad-hoc commands.
5. Follow `../PLATFORM_README.md`: Mac frontend/backend 3000/8010 and Redis
   6389; private MI300X embedding/photo 8002/8025. TAIDE/router are disabled by
   default. Never start port 8200 or legacy models as part of verification.
6. Never create source-adjacent `.bak*`, `.old`, `.orig`, `.save`, `codex_*.patch`,
   or Notebook checkpoint files. Use Git for changes; use
   `/var/lib/jenkins/tomod/ops/archive/` only for recoverable operational archives.
7. Ignore archived and generated artifacts when searching or reasoning about the
   current implementation.
8. Before moving a module, search all imports and runtime launch scripts. Keep a
   compatibility import until callers and tests have migrated.
9. Prefer the existing structure instead of creating a parallel `backend/` tree:
   - routes: `app/api/routes/`
   - services: `app/services/`
   - clients: `app/clients/`
   - repositories: `database/postgres/repositories/`
   - shared runtime: `core/`
10. After backend changes run only relevant, bounded offline syntax/mock checks.
    Root AGENTS.md GPU restrictions take priority. Live status is a separate,
    explicit operation through `ops/runtime/status-production.sh`; it must show
    `/readyz` and version alignment as OK before claiming live readiness.
    Do not run full validation/build/capacity/model suites merely to check progress.
11. Never expose `.env`, OAuth secrets, database credentials, Redis credentials,
    or API keys in logs, documentation, or command output.
