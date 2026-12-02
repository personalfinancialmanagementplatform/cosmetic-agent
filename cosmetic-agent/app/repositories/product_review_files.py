"""Local catalogue cache and atomic, process-coordinated review decisions.

Locks require the shared local filesystem used on macOS/Linux. Independent
hosts must use a transactional database instead of separate JSON stores.
"""

from __future__ import annotations

from contextlib import contextmanager
from copy import deepcopy
import fcntl
import json
import os
from pathlib import Path
import tempfile
import threading
import time


class ReviewStorageError(RuntimeError):
    """Review data cannot safely be read or updated."""


class ReviewStorageBusy(ReviewStorageError):
    """Another operation owns the catalogue; imports must not auto-retry."""


@contextmanager
def review_file_lock(path: Path, *, timeout: float = 2.0):
    path.parent.mkdir(parents=True, exist_ok=True)
    deadline = time.monotonic() + timeout
    # Lock a stable inode separate from the atomically replaced JSON.
    with path.open("a+b") as lock:
        while True:
            try:
                fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError as error:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise ReviewStorageBusy("Product review is busy") from error
                time.sleep(min(0.01, remaining))
        try:
            yield
        finally:
            fcntl.flock(lock.fileno(), fcntl.LOCK_UN)


def read_decisions(path: Path) -> dict:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as error:
        raise ReviewStorageError("Product review decisions are unreadable") from error
    if not isinstance(payload, dict):
        raise ReviewStorageError("Product review decisions must be an object")
    return payload


def persist_decision(path: Path, key: str, decision: dict) -> None:
    with review_file_lock(path.with_suffix(path.suffix + ".lock")):
        decisions = read_decisions(path)
        decisions[key] = decision
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=path.parent,
                prefix=path.name + ".",
                suffix=".tmp",
                delete=False,
            ) as output:
                temporary = Path(output.name)
                json.dump(
                    decisions, output, ensure_ascii=False, indent=2, allow_nan=False
                )
                output.flush()
                os.fsync(output.fileno())
            os.replace(temporary, path)
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)


def _file_versions(paths) -> tuple:
    versions = []
    for path in paths:
        try:
            stat = path.stat()
            version = (
                stat.st_dev,
                stat.st_ino,
                stat.st_size,
                stat.st_mtime_ns,
                stat.st_ctime_ns,
            )
        except FileNotFoundError:
            version = None
        versions.append((str(path.absolute()), version))
    return tuple(versions)


class CatalogueSnapshot:
    """One bounded snapshot, invalidated by any input file change."""

    def __init__(self):
        self._lock = threading.Lock()
        self._versions = None
        self._products = None

    def get(self, paths, build):
        with self._lock:
            before = _file_versions(paths)
            if before != self._versions or self._products is None:
                products = build()
                if _file_versions(paths) != before:
                    raise ReviewStorageBusy("Catalogue changed while reading")
                self._products = products
                self._versions = before
            return deepcopy(self._products)
