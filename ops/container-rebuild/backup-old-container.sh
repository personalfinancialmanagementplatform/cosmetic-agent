#!/usr/bin/env bash
# Run inside the old container while it is still readable. This script records
# reproducible inventories only; it never copies secrets, databases, or weights.
set -Eeuo pipefail

ROOT="${ROOT:-/var/lib/jenkins/tomod}"
PERSIST_ROOT="${PERSIST_ROOT:-/data/blink}"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
DEST="${1:-$PERSIST_ROOT/recovery/container-inventory-$STAMP}"
umask 077
mkdir -p "$DEST/files"

{
  echo "created_utc=$STAMP"
  echo "hostname=$(hostname)"
  echo "kernel=$(uname -srmo)"
  echo "root=$ROOT"
  echo "persist_root=$PERSIST_ROOT"
} > "$DEST/metadata.txt"

env | sed 's/=.*//' | LC_ALL=C sort -u > "$DEST/environment-variable-names.txt"
dpkg-query -W -f='${binary:Package}\t${Version}\n' 2>/dev/null | LC_ALL=C sort > "$DEST/dpkg-packages.tsv" || true
conda env list 2>/dev/null > "$DEST/conda-envs.txt" || true
for spec in \
  "backend:${BACKEND_ENV:-/opt/venv-backend}" \
  "embedding:${EMBED_ENV:-/opt/venv-embedding}" \
  "vllm:${VLLM_ENV:-/opt/venv-llm}"; do
  name="${spec%%:*}"; path="${spec#*:}"
  [[ -x "$path/bin/python" ]] && "$path/bin/python" -m pip freeze --all > "$DEST/pip-$name.txt" || true
done

findmnt -R / > "$DEST/mounts.txt" 2>/dev/null || mount > "$DEST/mounts.txt"
df -hT > "$DEST/filesystems.txt" 2>&1 || true
ps -eo pid=,ppid=,comm= --sort=pid > "$DEST/processes-no-arguments.txt" 2>/dev/null || true
ss -H -ltnp > "$DEST/listeners.txt" 2>/dev/null || true

# Allowlisted operational files only. .env files and cloudflared tokens are not copied.
for path in \
  "$ROOT/ops/runtime" \
  "$ROOT/supervisor/supervisord.conf" \
  "$ROOT/start_all.sh" \
  "$ROOT/restart-backend-prod.sh"; do
  [[ -e "$path" ]] || continue
  rel="${path#$ROOT/}"
  mkdir -p "$DEST/files/$(dirname "$rel")"
  cp -a "$path" "$DEST/files/$rel"
done
find "$DEST/files" -type f \( -name '.env' -o -name '.env.*' -o -iname '*token*' -o -iname '*secret*' -o -iname '*credential*' \) -delete

# Record storage contents without duplicating the PVC. Full model hashing is opt-in.
for dir in "$PERSIST_ROOT/models" "$PERSIST_ROOT/postgres" "$PERSIST_ROOT/redis"; do
  [[ -e "$dir" ]] || continue
  du -sh "$dir" >> "$DEST/persistent-storage-sizes.txt" 2>&1 || true
  find "$dir" -maxdepth 2 -type f -printf '%P\t%s\n' 2>/dev/null | LC_ALL=C sort \
    > "$DEST/$(basename "$dir")-file-inventory.tsv" || true
done
find "$PERSIST_ROOT/models" -maxdepth 3 -type f \
  \( -name 'config.json' -o -name 'tokenizer_config.json' -o -name 'generation_config.json' \) \
  -print0 2>/dev/null | sort -z | xargs -0 -r sha256sum > "$DEST/model-config-sha256.txt"
if [[ "${FULL_MODEL_CHECKSUM:-0}" == "1" ]]; then
  find "$PERSIST_ROOT/models" -type f -print0 2>/dev/null | sort -z | xargs -0 -r sha256sum \
    > "$DEST/model-full-sha256.txt"
fi

(cd "$DEST" && find . -type f ! -name SHA256SUMS -print0 | sort -z | xargs -0 sha256sum > SHA256SUMS)
(cd "$DEST" && sha256sum -c SHA256SUMS)
echo "BACKUP_INVENTORY_OK=$DEST"
