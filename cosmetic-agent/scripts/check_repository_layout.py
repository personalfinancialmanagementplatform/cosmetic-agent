"""Check tracked/source additions without importing the app or printing secrets."""

from __future__ import annotations

from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
ROOT_FILES = {
    "README.md",
    "AGENTS.md",
    "PLATFORM_README.md",
    ".gitignore",
    ".env.example",
    ".gitattributes",
    "LICENSE",
    "LICENSE.md",
    "LICENSE.txt",
}
ROOT_FOLDERS = {
    ".github",
    ".vscode",
    "frontend",
    "cosmetic-agent",
    "data",
    "experiments",
    "ops",
    "output",
}
TRANSIENT_PARTS = {
    "__pycache__",
    ".pytest_cache",
    ".ipynb_checkpoints",
    "node_modules",
    ".DS_Store",
}
SOURCE_SUFFIXES = {
    ".py",
    ".sh",
    ".ts",
    ".tsx",
    ".js",
    ".mjs",
    ".cjs",
    ".json",
    ".yml",
    ".yaml",
    ".conf",
    ".example",
}
# Deliberately narrow, high-confidence credential shapes. This is not a full secret audit.
CREDENTIALS = re.compile(
    r"fc-[a-fA-F0-9]{24,}|sk-(?:proj-)?[A-Za-z0-9_-]{32,}|gh[pousr]_[A-Za-z0-9]{30,}"
)


def inspect_paths(root: Path, paths: list[str]) -> list[str]:
    problems = []
    for name in sorted(set(paths)):
        relative = Path(name)
        path = root / relative
        if not path.is_file():
            continue  # A staged deletion is not a remaining repository file.
        if len(relative.parts) == 1 and name not in ROOT_FILES:
            problems.append(f"Root file needs an owner directory: {name}")
        elif len(relative.parts) > 1 and relative.parts[0] not in ROOT_FOLDERS:
            problems.append(f"Unknown top-level source directory: {relative.parts[0]}")
        if TRANSIENT_PARTS.intersection(relative.parts) or re.search(
            r"\.(bak|old|orig|save)(?:\.|$)", relative.name
        ):
            problems.append(f"Generated/backup artifact must not be committed: {name}")
        if relative.name.startswith(".env") and relative.name != ".env.example":
            problems.append(f"Private environment file must not be committed: {name}")
        if path.suffix not in SOURCE_SUFFIXES:
            continue
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except UnicodeError:
            continue
        for number, line in enumerate(lines, 1):
            if CREDENTIALS.search(line):
                problems.append(
                    f"Credential-shaped literal (value withheld): {name}:{number}"
                )
    return problems


def main() -> int:
    result = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
        cwd=ROOT,
        check=True,
        capture_output=True,
    )
    paths = result.stdout.decode().split("\0")
    problems = inspect_paths(ROOT, [name for name in paths if name])
    if problems:
        print("\n".join(sorted(set(problems))), file=sys.stderr)
        return 1
    print("Repository layout and targeted credential checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
