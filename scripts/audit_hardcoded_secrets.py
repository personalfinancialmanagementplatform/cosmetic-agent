#!/usr/bin/env python3
"""Report likely hard-coded credentials without ever printing their values."""

from __future__ import annotations

import os
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
EXCLUDED_DIRS = {".git", "__pycache__", "node_modules", "venv"}
MAX_BYTES = 5 * 1024 * 1024

OPENAI_KEY = re.compile(r"sk-[A-Za-z0-9_-]{20,}")
SENSITIVE_ENV_DEFAULT = re.compile(
    r"os\.getenv\(\s*['\"](?P<name>[A-Z0-9_]*(?:KEY|TOKEN|SECRET|PASSWORD))['\"]"
    r"\s*,\s*['\"](?P<default>[^'\"]+)['\"]\s*\)"
)
NEO4J_LITERAL = re.compile(
    r"^\s*(?P<name>NEO4J_(?:URI|USER|PASSWORD))\s*=\s*['\"](?P<value>[^'\"]+)['\"]"
)
SAFE_DEFAULTS = {"EMPTY", "DUMMY", "TEST", "TEST-ONLY-PLACEHOLDER"}


def iter_text_files(root: Path):
    for current_root, dirs, files in os.walk(root):
        dirs[:] = [name for name in dirs if name not in EXCLUDED_DIRS]
        for name in files:
            path = Path(current_root, name)
            try:
                if path.stat().st_size > MAX_BYTES:
                    continue
                raw = path.read_bytes()
            except OSError:
                continue
            if b"\0" in raw:
                continue
            try:
                yield path, raw.decode("utf-8")
            except UnicodeDecodeError:
                continue


def main() -> int:
    findings: list[tuple[str, int, str]] = []
    for path, text in iter_text_files(ROOT):
        rel = path.relative_to(ROOT).as_posix()
        for line_number, line in enumerate(text.splitlines(), start=1):
            if OPENAI_KEY.search(line):
                kind = "RUNTIME_SECRET_FILE" if rel == ".env" else "OPENAI_KEY_LITERAL"
                findings.append((rel, line_number, kind))

            default_match = SENSITIVE_ENV_DEFAULT.search(line)
            if default_match:
                default = default_match.group("default").strip().upper()
                if default not in SAFE_DEFAULTS:
                    findings.append(
                        (
                            rel,
                            line_number,
                            f"SENSITIVE_ENV_DEFAULT:{default_match.group('name')}",
                        )
                    )

            neo4j_match = NEO4J_LITERAL.search(line)
            if neo4j_match:
                findings.append(
                    (
                        rel,
                        line_number,
                        f"NEO4J_LITERAL:{neo4j_match.group('name')}",
                    )
                )

    for rel, line_number, kind in sorted(set(findings)):
        print(f"{rel}:{line_number}:{kind}")

    env_path = ROOT / ".env"
    if env_path.exists():
        print(f".env:mode:{oct(env_path.stat().st_mode & 0o777)}")
    print(f"SUMMARY:{len(set(findings))}")
    return 1 if any(kind != "RUNTIME_SECRET_FILE" for _, _, kind in findings) else 0


if __name__ == "__main__":
    raise SystemExit(main())
