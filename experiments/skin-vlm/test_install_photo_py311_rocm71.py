"""New photo entrypoint checks only. Fake wheels/processes; no service or GPU."""
import contextlib
import hashlib
import io
import json
from pathlib import Path
import signal
import socket
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import zipfile

import install_photo_py311_rocm71 as entry


class PhotoEntryGuards(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        blocked = patch.object(entry.common.subprocess, 'run', side_effect=AssertionError('No real subprocess'))
        blocked.start()
        self.addCleanup(blocked.stop)

    def test_default_only_checks_configuration_no_host_cache_or_writes(self):
        output = io.StringIO()
        with patch.object(entry.common, 'install_fresh', side_effect=AssertionError('install')), \
             patch.object(entry.common, 'check_host', side_effect=AssertionError('host')), \
             patch.object(entry.common, 'check_cache', side_effect=AssertionError('cache')), \
             patch.object(Path, 'mkdir', side_effect=AssertionError('mkdir')), \
             patch.object(Path, 'write_text', side_effect=AssertionError('write')), \
             contextlib.redirect_stdout(output):
            self.assertEqual(entry.main([]), 0)
        result = json.loads(output.getvalue())
        self.assertEqual((result['mode'], result['packages'], result['active_dependency_constraints']),
                         ('check_only', 45, 71))
        self.assertFalse(result['native_wheel_binding_verified'])
        self.assertFalse(result['gpu_probed'] or result['installation_performed'] or result['service_activated'])

    def test_install_missing_acknowledgements_or_cache_stops_before_host(self):
        with patch.object(entry.common, 'check_host', side_effect=AssertionError('host')):
            for args in (['--install'], ['--install', '--confirm-profile', entry.PROFILE_ID],
                         ['--install', '--host-reviewed', '--confirm-profile', 'wrong'],
                         ['--install', '--host-reviewed', '--confirm-profile', entry.PROFILE_ID]):
                with self.subTest(args=args), self.assertRaises(ValueError):
                    entry.main(args)

    def test_wrong_python_stops_before_cache(self):
        with patch.object(entry.common, 'check_cache', side_effect=AssertionError('cache')), self.assertRaises(ValueError):
            entry.main(['--python-version', '3.10.20', '--wheelhouse', str(self.root)])

    def test_native_evidence_tampering_is_rejected(self):
        folder = self.root / 'profile'
        folder.mkdir()
        for path in entry.PROFILE_DIR.iterdir():
            if path.is_file():
                (folder / path.name).write_bytes(path.read_bytes())
        evidence = folder / 'dependency-metadata.json'
        evidence.write_text(evidence.read_text().replace('triton-rocm==3.7.1', 'triton-rocm==3.4.0'))
        with self.assertRaisesRegex(ValueError, 'Approved photo lock changed'):
            entry.load_profile(folder)

    def native_fixtures(self):
        cache = self.root / 'cache'
        cache.mkdir()
        records, evidence = {}, {'packages': {}}
        for name, version in entry.NATIVE.items():
            raw = f'Name: {name}\nVersion: {version}\nRequires-Python: >=3.11\nRequires-Dist: filelock\n'.encode()
            filename = name.replace('-', '_') + '-' + version + '-py3-none-any.whl'
            with zipfile.ZipFile(cache / filename, 'w') as wheel:
                wheel.writestr(name.replace('-', '_') + '-' + version + '.dist-info/METADATA', raw)
                wheel.writestr(name.replace('-', '_') + '/__init__.py', "raise RuntimeError('must not import')")
            records[name] = {'filename': filename}
            evidence['packages'][name] = {'metadata_sha256': hashlib.sha256(raw).hexdigest(),
                                          'requires_python': '>=3.11', 'requires_dist': ['filelock']}
        return cache, records, evidence

    def test_native_binding_reads_three_fake_wheels_without_import(self):
        cache, records, evidence = self.native_fixtures()
        entry.check_native_binding(cache, records, evidence)
        evidence['packages']['torch']['metadata_sha256'] = '0' * 64
        with self.assertRaisesRegex(ValueError, 'differs from reviewed'):
            entry.check_native_binding(cache, records, evidence)

    def test_native_header_mismatch_is_not_hidden_by_matching_digest(self):
        cache, records, evidence = self.native_fixtures()
        evidence['packages']['torch']['requires_dist'] = ['filelock<4']
        with self.assertRaisesRegex(ValueError, 'declarations changed'):
            entry.check_native_binding(cache, records, evidence)

    def test_check_only_with_cache_never_installs_and_preserves_photo_profile(self):
        with patch.object(entry.common, 'check_host', return_value={'reviewed': True}) as host, \
             patch.object(entry.common, 'check_cache', return_value=['fake verified']), \
             patch.object(entry, 'check_native_binding') as binding, \
             patch.object(entry.common, 'install_fresh', side_effect=AssertionError('install')), \
             contextlib.redirect_stdout(io.StringIO()):
            entry.main(['--check-host', '--python-version', '3.11.18', '--wheelhouse', str(self.root)])
        self.assertEqual(host.call_args.kwargs['profile_id'], entry.PROFILE_ID)
        self.assertEqual(host.call_args.args[2], entry.TARGET)
        binding.assert_called_once()

    def test_failed_native_binding_prevents_install_dispatch(self):
        with patch.object(entry.common, 'check_host', return_value={}), \
             patch.object(entry.common, 'check_cache', return_value=['fake']), \
             patch.object(entry, 'check_native_binding', side_effect=ValueError('wrong native metadata')), \
             patch.object(entry.common, 'install_fresh', side_effect=AssertionError('install')), \
             self.assertRaisesRegex(ValueError, 'wrong native'):
            entry.main(['--install', '--confirm-profile', entry.PROFILE_ID, '--host-reviewed',
                        '--python-version', '3.11.18', '--wheelhouse', str(self.root)])

    def test_explicit_mock_dispatch_uses_photo_context_and_fixed_new_target(self):
        with patch.object(entry.common, 'check_host', return_value={'fake': True}), \
             patch.object(entry.common, 'check_cache', return_value=['fake']), \
             patch.object(entry, 'check_native_binding'), \
             patch.object(entry.common, 'install_fresh') as install, \
             contextlib.redirect_stdout(io.StringIO()):
            entry.main(['--install', '--confirm-profile', entry.PROFILE_ID, '--host-reviewed',
                        '--python-version', '3.11.18', '--wheelhouse', str(self.root)])
        install.assert_called_once()
        self.assertEqual(install.call_args.args[0], entry.TARGET)
        self.assertEqual(install.call_args.kwargs['profile_id'], entry.PROFILE_ID)
        self.assertEqual(install.call_args.kwargs['lock_hashes'], entry.LOCK_HASHES)

    def test_shared_staging_mock_records_photo_not_training_and_never_activates(self):
        cache = self.root / 'cache'
        cache.mkdir()
        fake = cache / 'fake.whl'
        fake.write_bytes(b'not installed; subprocess is mocked')
        records = {'fake': {'filename': fake.name, 'version': '1.0', 'sha256': entry.common.sha(fake)}}
        target = self.root / 'new'
        with patch.object(entry.common, 'fresh_target', return_value=target), \
             patch.object(entry.common.subprocess, 'run', side_effect=[None, None, None,
                          SimpleNamespace(stdout='[["fake","1.0"]]')]) as commands:
            entry.common.install_fresh(target, cache, records, b'fixture', {}, profile_id=entry.PROFILE_ID,
                                       lock_hashes=entry.LOCK_HASHES, installer_path=Path(entry.__file__))
        self.assertEqual(commands.call_count, 4)
        receipt = json.loads((target / 'installation-record.json').read_text())
        self.assertEqual(receipt['profile'], entry.PROFILE_ID)
        self.assertEqual(receipt['status'], 'dependencies_installed_not_runtime_validated')
        self.assertEqual(receipt['lock_hashes'], entry.LOCK_HASHES)
        self.assertFalse((target / 'runtime-ready.json').exists())
        for call in commands.call_args_list:
            command = ' '.join(call.args[0])
            self.assertNotIn('torch', command)
            self.assertNotIn('rocm-smi', command)
            self.assertNotIn('manage-photo', command)
            self.assertIn('timeout', call.kwargs)

    def test_photo_nfs_receipt_cannot_reuse_training_profile(self):
        from datetime import datetime, timezone
        mode = SimpleNamespace(st_dev=1, st_ino=2, st_uid=65534)
        mount = {'source': entry.common.EXPECTED_NFS, 'target': str(entry.common.ROOT), 'fstype': 'nfs4'}
        receipt = {'schema_version': 1, 'profile': entry.PROFILE_ID, 'caller_euid': 0,
                   'cache_path': str(self.root), 'cache_device': 1, 'cache_inode': 2, 'cache_uid': 65534,
                   'probe_uid': 65534, 'cache_mode': 0o700, 'read_write_rename_delete_ok': True,
                   'mount_source': mount['source'], 'mount_target': mount['target'], 'mount_fstype': 'nfs4',
                   'created_utc': datetime.now(timezone.utc).isoformat()}
        entry.common.validate_mapped_owner(receipt, self.root, mode, mount, 0, profile_id=entry.PROFILE_ID)
        with self.assertRaisesRegex(ValueError, 'Wrong NFS evidence profile'):
            entry.common.validate_mapped_owner(receipt, self.root, mode, mount, 0)
        receipt['profile'] = entry.common.PROFILE_ID
        with self.assertRaisesRegex(ValueError, 'Wrong NFS evidence profile'):
            entry.common.validate_mapped_owner(receipt, self.root, mode, mount, 0, profile_id=entry.PROFILE_ID)


class BlockModels:
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split('.')[0] in {'torch', 'torchvision', 'triton', 'transformers', 'PIL', 'numpy', 'vllm'}:
            raise AssertionError('Model/package import forbidden: ' + fullname)


if __name__ == '__main__':
    signal.signal(signal.SIGALRM, lambda *_: (_ for _ in ()).throw(TimeoutError('30 second offline limit')))
    signal.alarm(30)
    sys.meta_path.insert(0, BlockModels())
    with patch.object(socket, 'socket', side_effect=AssertionError('Network forbidden')):
        unittest.main()
