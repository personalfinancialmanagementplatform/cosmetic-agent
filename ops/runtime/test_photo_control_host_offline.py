"""New host preflight boundaries only. No subprocess, network, GPU or signals."""
import errno
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import verify_photo_control_host as host
spec=importlib.util.spec_from_file_location('host_checked_controller',HERE/'manage-photo-model.py')
control=importlib.util.module_from_spec(spec);spec.loader.exec_module(control)

def guard(event,args):
    if event.startswith('socket.') or event in ('subprocess.Popen','os.kill','os.killpg','signal.pidfd_send_signal'):
        raise AssertionError('Offline check forbids '+event)
    if event=='import' and args[0].split('.')[0] in ('torch','transformers','torchvision','triton'):
        raise AssertionError('Model import forbidden')
sys.addaudithook(guard)


class HostChecks(unittest.TestCase):
    def test_missing_api_rejected_before_mount_or_state_mutation(self):
        with patch.object(control.os,'pidfd_open',None,create=True), patch.object(control.subprocess,'check_output') as call, \
                patch.object(Path,'mkdir') as mkdir,patch.object(sys,'argv',['controller','drain']):
            with self.assertRaisesRegex(SystemExit,'native pidfd'):control.main()
            call.assert_not_called();mkdir.assert_not_called()

    def test_self_check_missing_is_not_assumed_permission_failure(self):
        with patch.object(host.os,'pidfd_open',None,create=True):
            self.assertEqual(host.pidfd_self_check()['reason'],'python_missing_native_pidfd')

    def test_self_check_uses_only_self_signal_zero_and_closes(self):
        with patch.object(host.os,'pidfd_open',return_value=987,create=True) as op, \
                patch.object(host.signal,'pidfd_send_signal',create=True) as send,patch.object(host.os,'close') as close:
            self.assertEqual(host.pidfd_self_check()['status'],'passed')
            op.assert_called_once_with(host.os.getpid(),0);send.assert_called_once_with(987,0,None,0);close.assert_called_once_with(987)

    def test_policy_denial_does_not_fallback_and_closes(self):
        with patch.object(host.os,'pidfd_open',return_value=987,create=True), \
                patch.object(host.signal,'pidfd_send_signal',side_effect=PermissionError(errno.EPERM,'denied'),create=True), \
                patch.object(host.os,'close') as close:
            value=host.pidfd_self_check();self.assertEqual(value['reason'],'permission_or_policy');close.assert_called_once_with(987)

    def test_kernel_denial_remains_blocked(self):
        with patch.object(host.os,'pidfd_open',side_effect=OSError(errno.ENOSYS,'unsupported'),create=True), \
                patch.object(host.signal,'pidfd_send_signal',create=True) as send:
            self.assertEqual(host.pidfd_self_check()['reason'],'kernel_or_runtime');send.assert_not_called()

    def test_local_only_or_wrong_mount_rejected(self):
        base=dict(target=str(host.ROOT),source=host.EXPECTED_NFS,fstype='nfs4',options='rw,local_lock=none')
        for change in (dict(source='wrong:/nfs'),dict(options='rw,local_lock=flock'),dict(options='rw,nolock'),dict(options='ro')):
            with self.subTest(change=change),patch.object(host.subprocess,'check_output',return_value=json.dumps({'filesystems':[base|change]})):
                with self.assertRaises(ValueError):host.mount_info(host.ROOT)

    def test_private_probe_cleanup_after_contention_failure(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d).resolve();parent=root/'outputs/runtime';parent.mkdir(parents=True)
            python=root/'python';python.touch()
            with patch.object(host,'ROOT',root),patch.object(host,'mount_info',return_value={}), \
                    patch.object(host,'contender',return_value='acquired'):
                with self.assertRaisesRegex(ValueError,'semantics failed'):host.lock_probe(parent,False,python)
            self.assertEqual(list(parent.iterdir()),[])

    def test_timeout_propagates_without_retry_and_cleans_own_files(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d).resolve();parent=root/'outputs/runtime';parent.mkdir(parents=True)
            python=root/'python';python.touch()
            with patch.object(host,'ROOT',root),patch.object(host,'mount_info',return_value={}), \
                    patch.object(host,'contender',side_effect=host.subprocess.TimeoutExpired('isolated-check',3)) as contender:
                with self.assertRaises(host.subprocess.TimeoutExpired):host.lock_probe(parent,False,python)
                contender.assert_called_once()
            self.assertEqual(list(parent.iterdir()),[])

    def test_unexpected_parent_rejected_without_probe(self):
        with patch.object(host,'mount_info') as mount:
            with self.assertRaises(ValueError):host.lock_probe(Path('/tmp'),False)
            mount.assert_not_called()


if __name__=='__main__':unittest.main()
