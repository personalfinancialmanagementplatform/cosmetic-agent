# Chat turn runtime delivery

`core.turn_data` is project source, not a PyPI dependency. It gives each chat
request its own cache and opens/closes the adapter's request boundary. Previously,
the orchestrator imported this module but it was absent from the tracked source.

The delivered dependency chain includes:

- `core/turn_data.py` and the matching `ZepMemoryAdapter.start_request/end_request`.
- Forwarding `request_id` and the already-read history through API and stream
  wrappers. A retry retains its request ID; an independent turn gets a new one.
- Durable chat state, the Zep outbox repository and worker, and migration `0003`.
- The shared PostgreSQL pool and bounded connection implementation, including
  their locked `psycopg` / `psycopg-pool` dependencies and error handlers.

## Check a fresh download

Use Python 3.12 and install `cosmetic-agent/requirements-full.lock` into an isolated
virtual environment with `pip install --require-hashes -r ...`. No GPU packages
are required for this backend. From the repository root, run these named suites
once with that environment's Python:

```sh
python -I cosmetic-agent/scripts/verify_turn_runtime_offline.py runtime
python -I cosmetic-agent/scripts/verify_turn_runtime_offline.py snapshot
python -I cosmetic-agent/scripts/verify_turn_runtime_offline.py pool-cleanup
python -I cosmetic-agent/scripts/verify_turn_runtime_offline.py pool-deadlines
```

Each process has a deadline of at most 30 seconds. The runner clears inherited
configuration, disables `.env` loading, and blocks sockets, subprocesses, worker
startup and model framework imports. The runtime suite imports the real FastAPI
entrypoint without executing its lifespan. Internal modules must resolve inside
this checkout. Other cases use fake storage/providers, not real service calls.
CI runs these checks independently of optional live/capacity validation.

This verifies source delivery and offline contracts, not actual account login,
database migration correctness, model responses or the 15-second latency target.
Those still require separately configured services and authorized acceptance.

## Existing deployments

Private credentials belong only in the deployment's ignored `cosmetic-agent/.env`.
Never copy that file into Git, a test fixture or the frontend. Downloading source
does not supply database, OAuth, SMTP or model credentials.

`ZEP_SYNC_OUTBOX_ENABLED` defaults to `0`; import does not open a database pool or
start a worker. Before explicitly enabling it on a new deployment, apply the
existing baseline migrations and then
`database/postgres/migrations/0003_chat_memory_outbox.sql` using the established
deployment procedure. `ops/runtime/chat-memory-outbox.py` provides explicit
schema/status/requeue operations; it is a maintenance command, not an offline
test. Do not reapply migrations or restart an existing deployment just to run
these checks.
