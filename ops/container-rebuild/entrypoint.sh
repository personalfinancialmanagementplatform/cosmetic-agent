#!/usr/bin/env bash
set -Eeuo pipefail

ROOT="${ROOT:-/var/lib/jenkins/tomod}"
PERSIST_ROOT="${PERSIST_ROOT:-/data/blink}"

require_persistent_mount() {
  mkdir -p "$PERSIST_ROOT"
  local root_source data_source
  root_source="$(findmnt -n -o SOURCE -T / 2>/dev/null || true)"
  data_source="$(findmnt -n -o SOURCE -T "$PERSIST_ROOT" 2>/dev/null || true)"
  if [[ -z "$data_source" || "$data_source" == "$root_source" ]]; then
    echo "[BLOCKED] $PERSIST_ROOT is not a separate PVC/NFS mount." >&2
    echo "Mount the preserved storage before starting BLINK services." >&2
    return 2
  fi
  test -r "$PERSIST_ROOT" -a -w "$PERSIST_ROOT" || {
    echo "[BLOCKED] $PERSIST_ROOT must be readable and writable." >&2
    return 2
  }
  echo "[OK] persistent storage: $data_source -> $PERSIST_ROOT"
}

verify_runtime() {
  /opt/venv-backend/bin/python -c 'import fastapi, psycopg, redis; print("backend runtime ok")'
  python3 - <<'PY'
import torch
print("torch", torch.__version__, "hip", torch.version.hip)
if not torch.version.hip:
    raise SystemExit("ROCm PyTorch is unavailable")
PY
}

case "${1:-}" in
  verify-image)
    verify_runtime
    exec "$ROOT/ops/container-rebuild/verify-image.sh"
    ;;
  start-production)
    require_persistent_mount
    verify_runtime
    exec "$ROOT/ops/runtime/start-production.sh"
    ;;
esac

if [[ "${BLINK_AUTOSTART:-0}" == "1" ]]; then
  require_persistent_mount
  verify_runtime
  exec "$ROOT/ops/runtime/start-production.sh"
fi

exec "$@"
