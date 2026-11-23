#!/usr/bin/env bash
set -Eeuo pipefail

ROOT="${ROOT:-/var/lib/jenkins/tomod}"
fail=0

check() {
  local label="$1"; shift
  if "$@"; then
    echo "[PASS] $label"
  else
    echo "[FAIL] $label" >&2
    fail=1
  fi
}

check "ROCm installation" test -x /opt/rocm/bin/rocminfo
check "backend environment" /opt/venv-backend/bin/python -c 'import fastapi,uvicorn,psycopg,redis,neo4j'
check "embedding environment" /opt/venv-embedding/bin/python -c 'import torch,sentence_transformers; assert torch.version.hip'
check "vLLM environment" /opt/venv-llm/bin/python -c 'import torch,vllm; assert torch.version.hip'
check "application source" test -f "$ROOT/cosmetic-agent/api/api_server.py"
check "production launcher" test -x "$ROOT/ops/runtime/start-production.sh"

if command -v rocminfo >/dev/null 2>&1 && [[ -e /dev/kfd ]]; then
  check "MI300X gfx942 visible" bash -c 'rocminfo 2>/dev/null | grep -q gfx942'
else
  echo "[SKIP] GPU device verification (build host has no /dev/kfd)"
fi

exit "$fail"
