"""Prepare photo wheels only. Sequential copies/downloads; never install or probe GPU.

Writes only a previously reserved private preparation root. No retries or resume.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import time
from urllib.request import Request, build_opener

import install_photo_py311_rocm71 as photo
from prepare_training_py311_wheels import OfficialRedirects, approved_url

PREP_ROOT = photo.common.ROOT / 'blink-runtime/src/photo-py311-rocm71-prep-20261206'
REUSE_ROOTS = (
    photo.common.ROOT / 'blink-runtime/src/training-py311-rocm64-prep-20261206/wheelhouse',
    photo.common.ROOT / 'data/training/wheels',
    photo.common.ROOT / 'data/training/photo-native-py311-rocm64',
    photo.common.ROOT / 'blink-runtime/data',
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--download', action='store_true')
    args = parser.parse_args()
    _, records, _, _ = photo.load_profile()
    photo.require(args.download, 'Explicit --download required; no change made')
    base = PREP_ROOT
    cache = base / 'wheelhouse'
    photo.require(base.resolve() == base and cache.resolve() == cache and base.is_dir()
                  and cache.is_dir() and not any(cache.iterdir()), 'Need reserved empty cache')
    photo.require((base.stat().st_mode & 0o777) == (cache.stat().st_mode & 0o777) == 0o700,
                  'Preparation/cache must be private 0700')
    photo.require(shutil.disk_usage(base).free >= 20 * 1024**3, 'Need at least 20 GiB staging headroom')
    staging = base / 'download-staging'
    staging.mkdir(mode=0o700)
    manifest = {}
    for line in (photo.PROFILE_DIR / 'sources.lock').read_text().splitlines():
        if line and not line.startswith(('#', '--')):
            name, _, url, _ = line.split()
            approved_url(url)
            manifest[name] = url
    candidates = {}
    wanted = {r['filename'] for r in records.values()}
    for root in REUSE_ROOTS:
        if not root.is_dir() or root.is_symlink():
            continue
        seen = 0
        for folder, dirs, files in os.walk(root, followlinks=False):
            dirs[:] = [n for n in dirs if not n.startswith('.')]
            if len(Path(folder).relative_to(root).parts) >= 3:
                dirs[:] = []
            for filename in files:
                seen += 1
                path = Path(folder) / filename
                if filename in wanted and path.is_file() and not path.is_symlink():
                    candidates.setdefault(filename, path)
            if seen > 4000:
                break
    opener = build_opener(OfficialRedirects())
    journal = {'profile': photo.PROFILE_ID, 'status': 'running', 'artifacts': [],
               'automatic_retries': 0, 'installation_performed': False, 'gpu_probed': False}
    def save():
        tmp = base / 'download-result.json.tmp'
        tmp.write_text(json.dumps(journal, indent=2)+'\n')
        tmp.replace(base / 'download-result.json')
    def timeout(*_):
        raise TimeoutError('20 minute artifact limit reached; no retry')
    signal.signal(signal.SIGALRM, timeout)
    try:
        for number, (name, r) in enumerate(records.items(), 1):
            signal.alarm(1200)
            source = candidates.get(r['filename'])
            print(f'START {number}/45 {name} {"copy" if source else "https"}', flush=True)
            stream = source.open('rb') if source else opener.open(Request(manifest[name]), timeout=30)
            digest, size, start = hashlib.sha256(), 0, time.monotonic()
            partial = staging / (r['filename']+'.part')
            with stream, partial.open('xb') as output:
                while True:
                    block = stream.read(4 * 1024**2)
                    if not block:
                        break
                    size += len(block)
                    photo.require(size <= 16 * 1024**3, 'Artifact exceeds 16 GiB bound')
                    digest.update(block)
                    output.write(block)
                output.flush()
                os.fsync(output.fileno())
            photo.require(digest.hexdigest() == r['sha256'], f'Artifact hash mismatch: {name}; stop')
            photo.require(not os.path.lexists(cache / r['filename']), 'Refuse overwrite')
            partial.rename(cache / r['filename'])
            journal['artifacts'].append({'name': name, 'filename': r['filename'], 'sha256': digest.hexdigest(),
                                         'bytes': size, 'source': str(source) if source else manifest[name],
                                         'seconds': round(time.monotonic()-start, 2)})
            save()
            signal.alarm(0)
            print(f'VERIFIED {number}/45 {name} bytes={size}', flush=True)
        journal['status'] = 'all_45_hashes_verified_not_installed'
        save()
        print('ALL_45_VERIFIED_NOT_INSTALLED', flush=True)
    except Exception as exc:
        signal.alarm(0)
        journal.update(status='stopped_no_retry', error_type=type(exc).__name__, error=str(exc))
        save()
        raise


if __name__ == '__main__':
    main()
