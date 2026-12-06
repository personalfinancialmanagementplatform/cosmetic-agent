"""Stage the exact approved wheels. Never install packages or import models.

Explicit --download is required. One sequential attempt per artifact, no retries.
Only a newly reserved preparation directory is written; reuse copies are hashed.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import signal
import time
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from install_training_py311_rocm64 import PROFILE_DIR, ROOT, load_profile, require, sha

ALLOWED_HOSTS = {"files.pythonhosted.org", "download.pytorch.org", "download-r2.pytorch.org"}
REUSE_ROOTS = (ROOT / "data/training/wheels", ROOT / "data/training/photo-native-py311-rocm64", ROOT / "blink-runtime/data")


def approved_url(url):
    parsed = urlsplit(url)
    require(parsed.scheme == "https" and parsed.hostname in ALLOWED_HOSTS
            and not (parsed.username or parsed.password), "Unapproved download destination")


class OfficialRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        approved_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preparation-root", type=Path, required=True)
    parser.add_argument("--download", action="store_true")
    args = parser.parse_args()
    profile, records, _ = load_profile()
    base = args.preparation_root.absolute()
    require(base.resolve() == base and base.is_relative_to(ROOT / "blink-runtime/src"), "Use a dedicated persistent preparation directory")
    cache = base / "wheelhouse"
    require(cache.is_dir() and not cache.is_symlink() and not any(cache.iterdir()), "Require an empty, reserved wheelhouse")
    require(args.download, "Download requires explicit --download; nothing was changed")
    staging = base / "download-staging"
    staging.mkdir(mode=0o700)  # Existing attempts are not silently resumed or overwritten.
    manifest = {}
    for line in (PROFILE_DIR / "sources.lock").read_text().splitlines():
        if line and not line.startswith(("#", "--")):
            name, _, url, _ = line.split()
            approved_url(url)
            manifest[name] = url
    candidates = {}
    wanted = {r["filename"] for r in records.values()}
    for root in REUSE_ROOTS:
        if not root.is_dir():
            continue
        seen = 0
        for folder, dirs, files in os.walk(root, followlinks=False):
            if len(Path(folder).relative_to(root).parts) >= 3:
                dirs[:] = []
            dirs[:] = [n for n in dirs if not n.startswith(".")]
            for name in files:
                seen += 1
                if name in wanted:
                    path = Path(folder) / name
                    if not path.is_symlink():
                        candidates.setdefault(name, path)
            if seen > 4000:
                break
    opener = build_opener(OfficialRedirects())
    journal = {"profile": profile["profile"], "started_unix": time.time(), "status": "running", "artifacts": [],
               "installation_performed": False, "gpu_probed": False, "automatic_retries": 0}
    def save():
        path = base / "download-result.json.tmp"
        path.write_text(json.dumps(journal, indent=2) + "\n")
        path.replace(base / "download-result.json")
    def timeout(*_):
        raise TimeoutError("One artifact exceeded its 20 minute deadline; no retry")
    signal.signal(signal.SIGALRM, timeout)
    try:
        for number, (name, record) in enumerate(records.items(), 1):
            signal.alarm(1200)
            filename = record["filename"]
            partial = staging / (filename + ".part")
            source = candidates.get(filename)
            # A same-named cache file is not trusted until its bytes match.
            if source is not None and sha(source) != record["sha256"]:
                raise ValueError(f"Existing named wheel has wrong hash: {name}; stop for review")
            print(f"START {number}/48 {name} {'copy' if source else 'https'}", flush=True)
            digest, size, start = hashlib.sha256(), 0, time.monotonic()
            stream = source.open("rb") if source else opener.open(Request(manifest[name]), timeout=30)
            with stream, partial.open("xb") as output:
                while True:
                    chunk = stream.read(4 * 1024 * 1024)
                    if not chunk:
                        break
                    digest.update(chunk); output.write(chunk); size += len(chunk)
                output.flush(); os.fsync(output.fileno())
            require(digest.hexdigest() == record["sha256"], f"Downloaded/copied hash mismatch: {name}")
            require(not os.path.lexists(cache / filename), "Refuse wheel overwrite")
            partial.rename(cache / filename)
            journal["artifacts"].append({"name": name, "filename": filename, "sha256": digest.hexdigest(),
                                         "bytes": size, "source": str(source) if source else manifest[name],
                                         "seconds": round(time.monotonic() - start, 2)})
            save(); signal.alarm(0)
            print(f"VERIFIED {number}/48 {name} bytes={size}", flush=True)
        journal["status"] = "all_48_artifact_hashes_verified_not_installed"
        save(); print("ALL_48_VERIFIED_NOT_INSTALLED", flush=True)
    except Exception as exc:
        signal.alarm(0)
        journal.update(status="stopped_no_retry", error_type=type(exc).__name__, error=str(exc))
        save(); raise


if __name__ == "__main__":
    main()
