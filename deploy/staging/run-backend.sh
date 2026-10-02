#!/usr/bin/env bash
set -Eeuo pipefail

ROOT_DIR="/var/lib/jenkins/tomod/cosmetic-agent"
PYTHON_BIN="/var/lib/jenkins/tomod/ops/staging/backend-venv/bin/python"

export APP_ENV="${APP_ENV:-staging}"
export STAGING_HOST="${STAGING_HOST:-127.0.0.1}"
export STAGING_PORT="${STAGING_PORT:-18110}"
export CHAT_ADMISSION_REQUIRE_REDIS=1
export CHAT_JOB_STORE_REQUIRE_REDIS=1
export APP_RELEASE_REQUIRED=1
export METRICS_ALLOW_LOOPBACK=0

case "${STAGING_WORKERS:-}" in
  1|2|4) ;;
  *) echo "[FAIL] STAGING_WORKERS must be 1, 2, or 4" >&2; exit 1 ;;
esac

if [[ ! -x "$PYTHON_BIN" ]]; then
  echo "[FAIL] staging Python environment is missing" >&2
  exit 1
fi

cd "$ROOT_DIR"
"$PYTHON_BIN" scripts/verify_backend_runtime.py --packages-only
"$PYTHON_BIN" scripts/verify_staging_isolation.py

exec "$PYTHON_BIN" -m uvicorn api.api_server:app \
  --host "$STAGING_HOST" \
  --port "$STAGING_PORT" \
  --workers "$STAGING_WORKERS" \
  --timeout-keep-alive 15 \
  --no-access-log
