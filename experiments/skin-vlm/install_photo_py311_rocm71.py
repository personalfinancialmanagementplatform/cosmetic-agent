"""Check the independent photo profile by default; installation is explicit opt-in.

No downloads, GPU probes, target package imports, warmup, service activation,
restart or automatic retries. Does not write runtime-ready.json.
"""
from __future__ import annotations

import argparse
from email import message_from_bytes
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import unquote, urlsplit
import zipfile

# Reuse the existing isolation/check/staging engine. Its training profile loader
# and CLI are never invoked or monkeypatched by this entrypoint.
import install_training_py311_rocm64 as common

HERE = Path(__file__).resolve().parent
PROFILE_DIR = HERE / 'photo-profiles/py311-rocm71-filelock433'
PROFILE_ID = 'photo-py311-rocm71-filelock433'
PYTHON_VERSION = '3.11.18'
TARGET = common.ENV_PARENT / 'qwen3-vl-photo-secure-t213-r71-filelock433'
LOCK_HASHES = {
    'requirements.lock': 'f251ac49524cec75115716b4b6cccbe6e74b1a357fd174f5e0c54ff5af624015',
    'sources.lock': 'efb34835874328f9017d14c4bc2d18a89b08301b2bb9f642e6fb989e92ea18dd',
    'dependency-metadata.json': '4237322f775b8c5a5517051c02fa78573f6cf2e0f3871509b4e00cb132d93215',
}
NATIVE = {'torch': '2.13.0+rocm7.1', 'torchvision': '0.28.0+rocm7.1', 'triton-rocm': '3.7.1'}
require = common.require


def load_profile(folder: Path = PROFILE_DIR):
    profile = json.loads((folder / 'profile.json').read_text())
    require(profile['profile'] == PROFILE_ID and profile['schema_version'] == 1, 'Wrong photo profile')
    require(profile['python'] == '3.11' and profile['platform'] == 'linux_x86_64', 'Wrong platform')
    require(profile['native_versions'] == NATIVE and profile['target_directory_name'] == TARGET.name,
            'Wrong native versions or target')
    for filename, digest in LOCK_HASHES.items():
        require(common.sha(folder / filename) == digest and profile['files'][filename] == digest,
                f'Approved photo lock changed: {filename}')
    pins, sources = {}, {}
    for filename, destination, pattern in (
        ('requirements.lock', pins, r'([a-z0-9-]+)==(\S+) --hash=sha256:([a-f0-9]{64})'),
        ('sources.lock', sources, r'([a-z0-9-]+) @ (https://\S+) --hash=sha256:([a-f0-9]{64})'),
    ):
        for line in (folder / filename).read_text().splitlines():
            if not line or line.startswith(('#', '--')):
                continue
            match = re.fullmatch(pattern, line)
            require(match is not None, 'Invalid locked entry')
            name, value, digest = match.groups()
            require(name not in destination, 'Duplicate locked entry')
            destination[name] = (value, digest)
    require(len(pins) == 45 and set(pins) == set(sources), 'Incomplete photo profile')
    records = {}
    for name, (version, digest) in pins.items():
        url, expected = sources[name]
        parsed = urlsplit(url)
        require(parsed.scheme == 'https' and parsed.hostname in {
            'files.pythonhosted.org', 'download.pytorch.org', 'download-r2.pytorch.org'
        } and not any((parsed.username, parsed.password, parsed.query, parsed.fragment)), 'Unapproved source')
        filename = unquote(parsed.path.rsplit('/', 1)[-1])
        require('/' not in filename and '\\' not in filename and filename.endswith('.whl'), 'Invalid wheel')
        parts = filename[:-4].split('-')
        require(len(parts) in (5, 6) and common.normalize(parts[0]) == name
                and parts[1] == version and digest == expected, 'Source identity mismatch')
        records[name] = {'version': version, 'sha256': digest, 'filename': filename}
    require(all(records[name]['version'] == version for name, version in NATIVE.items()), 'Native lock mismatch')
    require(records['pillow']['version'] == '13.0.0' and records['filelock']['version'] == '4.3.3',
            'Missing security patch')
    evidence = json.loads((folder / 'dependency-metadata.json').read_text())
    require(evidence['profile'] == PROFILE_ID and evidence['python'] == PYTHON_VERSION
            and set(evidence['packages']) == set(records), 'Wrong dependency evidence')
    Requirement, SpecifierSet, _ = common.packaging_helpers()
    env = {'python_version': '3.11', 'python_full_version': PYTHON_VERSION,
           'implementation_version': PYTHON_VERSION, 'implementation_name': 'cpython',
           'os_name': 'posix', 'sys_platform': 'linux', 'platform_machine': 'x86_64',
           'platform_system': 'Linux', 'platform_python_implementation': 'CPython',
           'platform_release': '', 'platform_version': '', 'extra': ''}
    active = 0
    for name, metadata in evidence['packages'].items():
        require(metadata['version'] == records[name]['version'], 'Metadata version mismatch')
        require(PYTHON_VERSION in SpecifierSet(metadata.get('requires_python') or ''), 'Requires-Python mismatch')
        for raw in metadata['requires_dist']:
            dependency = Requirement(raw)
            if dependency.marker and not dependency.marker.evaluate(env):
                continue
            selected = records.get(common.normalize(dependency.name))
            require(not dependency.url and not dependency.extras and selected is not None
                    and selected['version'] in dependency.specifier, f'Unresolved metadata dependency: {name}: {raw}')
            active += 1
    require(active == evidence['active_constraints'] == 71, 'Dependency evidence count mismatch')
    return profile, records, (folder / 'requirements.lock').read_bytes(), evidence


def check_native_binding(cache: Path, records: dict, evidence: dict):
    """After full wheel hashing, bind collected native metadata to exact artifacts."""
    for name in NATIVE:
        with zipfile.ZipFile(cache / records[name]['filename']) as wheel:
            members = [i for i in wheel.infolist() if i.filename.count('/') == 1
                       and i.filename.endswith('.dist-info/METADATA')]
            require(len(members) == 1 and members[0].file_size <= 1024 * 1024, 'Invalid native METADATA')
            raw = wheel.read(members[0])
        expected = evidence['packages'][name]
        require(hashlib.sha256(raw).hexdigest() == expected['metadata_sha256'],
                f'Native metadata differs from reviewed evidence: {name}')
        msg = message_from_bytes(raw)
        require(msg.get('Requires-Python') == expected['requires_python']
                and msg.get_all('Requires-Dist', []) == expected['requires_dist'],
                f'Native dependency declarations changed: {name}')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--wheelhouse', type=Path, help='Already downloaded complete private wheelhouse; never downloads')
    parser.add_argument('--check-host', action='store_true', help='Also read host identity/mount; no GPU or writes')
    parser.add_argument('--python-version', help='Reviewed full Python version; this profile requires 3.11.18')
    parser.add_argument('--nfs-owner-evidence', type=Path, help='Fresh receipt bound to this photo profile and cache')
    parser.add_argument('--install', action='store_true', help='Future explicit opt-in only; default is check-only')
    parser.add_argument('--confirm-profile')
    parser.add_argument('--host-reviewed', action='store_true', help='Separate OS/C++/ROCm/base identity review completed')
    args = parser.parse_args(argv)
    profile, records, lock, evidence = load_profile()
    require(args.python_version in (None, PYTHON_VERSION), 'Photo profile requires reviewed Python 3.11.18')
    if args.install:
        require(args.confirm_profile == PROFILE_ID and args.host_reviewed,
                'Install requires exact --confirm-profile and --host-reviewed')
    host = None
    if args.check_host or args.install:
        require(args.wheelhouse is not None and args.python_version == PYTHON_VERSION,
                'Host/install requires explicit complete --wheelhouse and --python-version 3.11.18')
        # The fixed fresh target can never be the original photo/backend environment.
        host = common.check_host(PYTHON_VERSION, args.wheelhouse, TARGET, args.nfs_owner_evidence,
                                 profile_id=PROFILE_ID)
    verified = []
    if args.wheelhouse:
        verified = common.check_cache(args.wheelhouse, records, PYTHON_VERSION, bool(host))
        check_native_binding(args.wheelhouse, records, evidence)
    if args.install:
        common.install_fresh(TARGET, args.wheelhouse, records, lock, host, profile_id=PROFILE_ID,
                             lock_hashes=LOCK_HASHES, installer_path=Path(__file__))
    print(json.dumps({'profile': profile['profile'], 'mode': 'installed' if args.install else 'check_only',
                      'configuration_valid': True, 'packages': len(records), 'active_dependency_constraints': 71,
                      'verified_cached_wheels': len(verified), 'native_wheel_binding_verified': bool(verified),
                      'host_checked': host is not None, 'installation_performed': args.install,
                      'gpu_probed': False, 'runtime_validated': False, 'service_activated': False,
                      'remaining': ['photo-specific CPU acceptance', 'separately authorized model acceptance/cutover']
                      if args.install else ['explicit install authorization', 'current host/base identity review',
                                            'complete verified private wheelhouse and native metadata binding',
                                            'photo-specific runtime acceptance and separate cutover']}, indent=2))
    return 0


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except (ValueError, OSError, KeyError, subprocess.SubprocessError, zipfile.BadZipFile) as exc:
        print(f'STOP: {exc}', file=sys.stderr)
        raise SystemExit(2)
