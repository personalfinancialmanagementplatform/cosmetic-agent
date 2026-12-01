#!/usr/bin/env bash
# Default is offline. This entry point never performs model inference.
set -Eeuo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
if (( $# > 1 )); then
  echo 'Usage: verify_platform.sh [--offline|--status]' >&2
  exit 64
fi
case "${1:---offline}" in
  --offline)
    # Do not source .env, connect to services, import the app, or load models.
    PY="${BACKEND_PYTHON:-$PROJECT_ROOT/cosmetic-agent/.venv/bin/python}"
    [[ -x "$PY" ]] || PY=python3
    "$PY" "$PROJECT_ROOT/cosmetic-agent/scripts/catalog_source_api.py"
    echo '[完成] 離線原始碼入口索引一致；未連線、未載入模型、未做推論。'
    echo '[未驗收] 線上服務、資料還原、部署版本與模型品質仍需分開驗收。'
    echo '[安全停止] 不自動執行 TAIDE、embedding、GraphRAG 或照片測試。'
    # Do not let an offline-only check certify a deployment as ready.
    exit 2
    ;;
  --status)
    # Explicit status only; this does not start/restart any service.
    exec bash "$SCRIPT_DIR/status-production.sh"
    ;;
  *)
    echo 'Usage: verify_platform.sh [--offline|--status]' >&2
    exit 64
    ;;
esac
