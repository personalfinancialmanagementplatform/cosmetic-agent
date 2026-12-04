"""Check tracked/source additions without importing the app or printing secrets."""

from __future__ import annotations

from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import unquote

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
    ".githooks",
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
    ".md",
    ".txt",
    ".sql",
    ".toml",
    ".ini",
}
# Deliberately narrow, high-confidence credential shapes. This is not a full secret audit.
CREDENTIALS = re.compile(
    r"fc-[A-Za-z0-9_-]{24,}|sk-(?:proj-)?[A-Za-z0-9_-]{32,}|gh[pousr]_[A-Za-z0-9]{30,}"
)


DATABASE_CREDENTIAL_URI = re.compile(
    r"\b(?:mongodb(?:\+srv)?|postgres(?:ql)?|neo4j(?:\+s|\+ssc)?|bolt(?:\+s|\+ssc)?|rediss?)://"
    r"[^\s/:@\"']*:(?P<password>[^\s/@\"']+)@",
    re.IGNORECASE,
)
PRIVATE_KEY = re.compile(
    r"-----BEGIN (?:RSA |EC |DSA |OPENSSH |ENCRYPTED )?PRIVATE KEY-----"
)


def contains_credential_literal(line: str) -> bool:
    if CREDENTIALS.search(line) or PRIVATE_KEY.search(line):
        return True
    for match in DATABASE_CREDENTIAL_URI.finditer(line):
        password = unquote(match.group("password"))
        # Only explicit placeholders are exempt, not weak real passwords.
        if not re.fullmatch(
            r"<[^<>]+>|\$\{[A-Za-z_][A-Za-z0-9_]*\}|\$[A-Za-z_][A-Za-z0-9_]*", password
        ):
            return True
    return False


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
            if contains_credential_literal(line):
                problems.append(
                    f"Credential-shaped literal (value withheld): {name}:{number}"
                )
    return problems


def inspect_staged(root: Path) -> list[str]:
    """Read the index, not the worktree: partially staged secrets must fail."""
    names = (
        subprocess.check_output(
            ["git", "diff", "--cached", "--name-only", "--diff-filter=ACMR", "-z"],
            cwd=root,
        )
        .decode()
        .split("\0")
    )
    problems = []
    for name in filter(None, names):
        if Path(name).name.startswith(".env") and Path(name).name != ".env.example":
            problems.append(f"Private environment file must not be committed: {name}")
        raw = subprocess.check_output(["git", "show", ":" + name], cwd=root)
        try:
            content = raw.decode("utf-8")
        except UnicodeError:
            continue
        for number, line in enumerate(content.splitlines(), 1):
            if contains_credential_literal(line):
                problems.append(
                    f"Credential-shaped literal (value withheld): {name}:{number}"
                )
    return problems


def main() -> int:
    if sys.argv[1:] == ["--staged"]:
        problems = inspect_staged(ROOT)
        if problems:
            print("\n".join(problems), file=sys.stderr)
            return 1
        print("Staged credential check passed.")
        return 0
    if sys.argv[1:]:
        raise SystemExit("Usage: check_repository_layout.py [--staged]")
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
