"""Read-only static check of migration manifests. No network/package imports.

Uses only the standard library; does not invoke pip, install or import models.
Run only after related manifest changes, not to recheck running services.
"""
from pathlib import Path
import hashlib
import json
import re
from urllib.parse import urlsplit, unquote

ROOT = Path(__file__).resolve().parent
TRAIN = ROOT / 'training-profiles/py311-rocm64'
PHOTO = ROOT / 'photo-profiles/py311-rocm71-filelock433'


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def normalize(name):
    return re.sub(r'[-_.]+', '-', name).lower()


def pins(path):
    result = {}
    for line in path.read_text().splitlines():
        if not line or line.startswith(('#', '--')):
            continue
        match = re.fullmatch(r'([\w.-]+)==(\S+) --hash=sha256:([a-f0-9]{64})', line)
        assert match, (path.name, 'invalid locked requirement')
        name = normalize(match[1])
        assert name not in result, (path.name, 'duplicate', name)
        result[name] = (match[2], match[3])
    return result


def direct(path, full):
    result = {}
    for line in path.read_text().splitlines():
        if not line or line.startswith('#'):
            continue
        match = re.fullmatch(r'([\w.-]+)==(\S+)', line)
        assert match, (path.name, 'invalid direct requirement')
        name = normalize(match[1])
        assert name not in result and full[name][0] == match[2], name
        result[name] = match[2]
    return result


def sources(path, full):
    seen = set()
    for line in path.read_text().splitlines():
        if not line or line.startswith(('#', '--')):
            continue
        name, separator, url, hashed = line.split()
        name = normalize(name)
        assert separator == '@' and name not in seen
        seen.add(name)
        parsed = urlsplit(url)
        assert parsed.scheme == 'https' and parsed.hostname in {
            'files.pythonhosted.org', 'download.pytorch.org', 'download-r2.pytorch.org'
        }
        assert not parsed.username and not parsed.password and not parsed.fragment
        assert hashed == '--hash=sha256:' + full[name][1]
        wheel = unquote(parsed.path.rsplit('/', 1)[-1])
        parts = wheel.removesuffix('.whl').split('-')
        assert wheel.endswith('.whl') and len(parts) in (5, 6)
        assert normalize(parts[0]) == name and parts[1] == full[name][0]
    assert seen == set(full)


def main():
    full = pins(PHOTO / 'requirements.lock')
    pure = pins(PHOTO / 'python.lock')
    native = pins(PHOTO / 'native.lock')
    baseline = pins(ROOT / 'requirements-photo-linux-py311.lock')
    training = pins(TRAIN / 'requirements.lock')
    assert (len(full), len(pure), len(native), len(training)) == (45, 42, 3, 48)
    assert not pure.keys() & native.keys() and {**pure, **native} == full
    assert pure.keys() == baseline.keys()
    assert {name for name in pure if pure[name] != baseline[name]} == {'filelock'}
    assert pure['filelock'] == training['filelock'] and pure['filelock'][0] == '4.3.3'
    assert pure['pillow'] == baseline['pillow'] and pure['pillow'][0] == '13.0.0'
    assert (PHOTO / 'native-sources.lock').read_bytes() == (
        ROOT / 'requirements-photo-native-rocm71-py311.lock'
    ).read_bytes()
    native_sources = []
    for line in (PHOTO / 'native-sources.lock').read_text().splitlines():
        if line and not line.startswith('#'):
            url, hashed = line.split(' --hash=sha256:')
            parts = unquote(urlsplit(url).path.rsplit('/', 1)[-1]).split('-')
            name = normalize(parts[0])
            assert native[name] == (parts[1], hashed)
            native_sources.append(name)
    assert len(native_sources) == 3 and set(native_sources) == set(native)
    photo_direct = direct(PHOTO / 'requirements.in', full)
    train_direct = direct(TRAIN / 'requirements.in', training)
    assert len(photo_direct) == 12 and len(train_direct) == 13
    sources(PHOTO / 'sources.lock', full)
    sources(TRAIN / 'sources.lock', training)
    profile = json.loads((PHOTO / 'profile.json').read_text())
    for name, expected in profile['files'].items():
        assert digest(PHOTO / name) == expected, name
    for name, expected in profile['baseline'].items():
        assert digest(ROOT / name) == expected, name
    old_profile = json.loads((TRAIN / 'profile.json').read_text())
    for item in old_profile['files'].values():
        assert digest(TRAIN / item['path']) == item['sha256']
    assert profile['state'] == 'prepared_not_installed_not_activated'
    assert profile['validation']['native_metadata_dependencies_verified'] is True
    assert profile['validation']['native_wheel_metadata_binding_verified'] is False
    evidence = json.loads((PHOTO / 'dependency-metadata.json').read_text())
    assert set(evidence['packages']) == set(full)
    assert evidence['active_constraints'] == profile['validation']['active_constraints'] == 71
    for name in ('requirements.lock', 'python.lock', 'native.lock'):
        content = (PHOTO / name).read_text()
        assert all(option in content.splitlines() for option in (
            '--no-index', '--only-binary=:all:', '--require-hashes'
        ))
        assert '://' not in content
    print(json.dumps({
        'status': 'passed', 'scope': 'static manifests only',
        'training_packages': 48, 'photo_packages': 45,
        'photo_only_version_change': 'filelock 4.2.10 -> 4.3.3',
        'training_original_locks_unchanged': True,
        'photo_native_sources_unchanged': True,
        'native_dependency_closure': 'collected_metadata_satisfied; full wheel binding pending',
        'network_install_model_or_gpu_actions': False,
    }, indent=2))


if __name__ == '__main__':
    main()
