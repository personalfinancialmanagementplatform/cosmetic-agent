#!/usr/bin/env bash
set -Eeuo pipefail

target="${1:?usage: verify-backup.sh <inventory-directory|source-archive.tar.gz>}"

if [[ -d "$target" ]]; then
  (cd "$target" && sha256sum -c SHA256SUMS)
  if find "$target" -type f \( -name '.env' -o -name '.env.*' -o -name '*.pem' -o -name '*.key' -o -path '*/cloudflared/token' \) | grep -q .; then
    echo "[FAIL] backup contains a forbidden secret-like filename" >&2
    exit 2
  fi
  echo "[PASS] inventory directory is readable and checksums match"
  exit 0
fi

[[ -f "$target" && -f "$target.sha256" ]] || {
  echo "[FAIL] archive or sidecar checksum is missing" >&2
  exit 2
}
archive_dir="$(cd "$(dirname "$target")" && pwd)"
archive_name="$(basename "$target")"
(cd "$archive_dir" && sha256sum -c "$archive_name.sha256")
if tar -tzf "$target" | grep -Ei '(^|/)(\.env($|\.)|.*(\.pem$|\.key$)|cloudflared/token$)'; then
  echo "[FAIL] source archive contains a forbidden secret-like path" >&2
  exit 2
fi
tar -tzf "$target" >/dev/null
echo "[PASS] source archive is readable and excludes secret-like paths"
