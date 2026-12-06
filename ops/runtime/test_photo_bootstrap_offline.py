"""Only new legacy-bootstrap cases; reuse fixtures, never collect old tests."""
import importlib.util
import json
from pathlib import Path
import signal
import sys
import types
import unittest
from datetime import datetime,timezone,timedelta
from unittest.mock import Mock,patch

sys.path.insert(0,str(Path(__file__).resolve().parent))
# Imports offline audit guards/fixtures; does not run their already-passed suite.
import test_photo_lifecycle_offline as fixture
from photo_bootstrap import BootstrapLifecycle, MODE, ingress_evidence, token_digest
import photo_bootstrap as bootstrap
control=fixture.control

class BootstrapChecks(unittest.TestCase):
    record=fixture.LifecycleChecks.record
    write=fixture.LifecycleChecks.write

    def launch(self,source,python,port,instance,nonce):
        record=fixture.LifecycleChecks.launch(self,source,python,port,instance,nonce)
        if str(python)==self.old['python']:
            self.health.clear();self.health.update(ready=True,failed=False,warmup_complete=True,busy=False)
        else:
            self.health.clear();self.health.update(control_protocol=2,maintenance=True,busy=False,
                model_ready=True,failed=False,warmup_complete=True,startup_nonce=nonce)
        return record

    def setUp(self):
        fixture.LifecycleChecks.setUp(self)
        self.raw=json.dumps(dict(source=self.old['source'],python=self.old['python'],port=8025,
            instance='photo-model',profile='secure-rocm71',native_lock_sha256='a'*64),indent=3)+'\n'
        self.active.write_text(self.raw)
        self.old_ready.write_text(json.dumps(dict(profile='secure-rocm71',native_lock_sha256='a'*64)))
        self.health.clear();self.health.update(ready=True,failed=False,warmup_complete=True,busy=False)
        self.host=dict(hostname='fake-host',boot_id='fake-boot',pid_namespace=123)
        self.c.host_identity=Mock(return_value=self.host)
        self.c.photo_connections_quiet=Mock(return_value=True)
        self.proof=self.root/'ingress.json'
        self.evidence=dict(schema=1,scope='photo:8025',host=self.host,original_identity=self.old,
            maintenance_id='a'*32,blocked=True,all_callers_accounted_for=True,direct_callers_paused=True,
            auto_recovery_paused=True,verified_by='offline-operator',verified_at=datetime.now(timezone.utc).isoformat(),
            routes=[dict(id='synthetic-route',kind='ssh-forward',blocked=True,evidence_ref='offline-only')])
        self.write_proof()
        self.flow=BootstrapLifecycle(self.c,self.old)
        self.flow.source_binding=Mock(return_value=self.old_binding)
        self.flow.candidate_binding=Mock(return_value=self.new_binding)
        self.flow.no_process=Mock()
        self.value.update(mode=MODE,original_active=self.raw,original_ready_sha256=bootstrap.digest(self.old_ready),
            ingress=ingress_evidence(self.c,self.proof,self.old),external_release_required=True)
        self.write('prepared')

    def write_proof(self):
        self.proof.write_text(json.dumps(self.evidence));self.proof.chmod(0o600)

    def start_candidate(self):
        self.flow.stop(self.old);self.flow.start(True,1,True)

    def test_bootstrap_to_candidate_reuses_lifecycle_once(self):
        self.flow.path.unlink();self.flow.bootstrap(self.old,self.proof,0)
        self.assertEqual(self.flow.read()['phase'],'drained')
        self.flow.prepare(Path(self.new['source']),Path(self.new['python']))
        self.start_candidate();self.flow.resume(json.loads(self.state.read_text()))
        self.c.stop.assert_called_once_with(self.old,self.state);self.c.launch.assert_called_once()
        done=json.loads(self.flow.path.read_text())
        self.assertFalse(done['blocked']);self.assertTrue(done['external_release_required'])
        self.assertEqual(done['phase'],'complete');self.assertEqual(done['mode'],MODE)

    def test_missing_expired_wrong_host_or_unblocked_evidence_refused(self):
        mutations=[dict(blocked=False),dict(all_callers_accounted_for=False),dict(direct_callers_paused=False),
                   dict(auto_recovery_paused=False),dict(host={}),dict(original_identity={}),dict(routes=[]),
                   dict(verified_at=(datetime.now(timezone.utc)-timedelta(minutes=16)).isoformat())]
        for change in mutations:
            with self.subTest(change=change):
                original=self.evidence.copy();self.evidence.update(change);self.write_proof()
                with self.assertRaises(SystemExit):self.flow.stop(self.old)
                self.evidence=original
        self.c.stop.assert_not_called();self.c.launch.assert_not_called()

    def test_receipt_file_permissions_and_symlink_refused(self):
        self.proof.chmod(0o644)
        with self.assertRaisesRegex(SystemExit,'private'):ingress_evidence(self.c,self.proof,self.old)
        self.proof.chmod(0o600);link=self.root/'link';link.symlink_to(self.proof)
        with self.assertRaisesRegex(SystemExit,'symlink'):ingress_evidence(self.c,link,self.old)

    def test_fresh_receipt_refresh_keeps_scope_but_changed_inventory_blocks(self):
        self.evidence['verified_at']=datetime.now(timezone.utc).isoformat();self.write_proof()
        self.assertEqual(self.flow.read()['ingress']['verified_at'],self.evidence['verified_at'])
        self.evidence['routes'][0]['id']='another-route';self.write_proof()
        with self.assertRaisesRegex(SystemExit,'inventory/transaction changed'):self.flow.stop(self.old)
        self.c.stop.assert_not_called()

    def test_busy_or_live_connection_prevents_bootstrap_drain(self):
        self.flow.path.unlink();self.c.photo_connections_quiet.return_value=False
        with self.assertRaisesRegex(SystemExit,'drain incomplete'):self.flow.bootstrap(self.old,self.proof,0)
        self.assertTrue(self.flow.read()['blocked'])
        self.c.photo_connections_quiet.return_value=True;self.health['busy']=True
        with self.assertRaisesRegex(SystemExit,'drain incomplete'):self.flow.bootstrap(self.old,self.proof,0)
        self.c.stop.assert_not_called();self.c.launch.assert_not_called()

    def test_busy_legacy_cannot_be_stopped_after_preparation(self):
        self.health['busy']=True
        with self.assertRaisesRegex(SystemExit,'not ready'):self.flow.stop(self.old)
        self.c.stop.assert_not_called();self.assertFalse(self.flow.read()['original_stop_attempted'])

    def test_bootstrap_cannot_overwrite_old_source_or_restart_advanced_transaction(self):
        with self.assertRaisesRegex(SystemExit,'separate source'):self.flow.prepare(Path(self.old['source']),Path(self.new['python']))
        with self.assertRaisesRegex(SystemExit,'already advanced'):self.flow.bootstrap(self.old,self.proof,0)
        self.c.stop.assert_not_called();self.c.launch.assert_not_called()

    def test_cancel_before_stop_uses_legacy_contract_without_model_start(self):
        self.flow.rollback(False,1);self.flow.resume(self.old)
        self.assertEqual(self.active.read_text(),self.raw)
        self.c.launch.assert_not_called();self.c.stop.assert_not_called()

    def test_legacy_rollback_after_candidate_reuses_one_cleanup_and_fresh_pid(self):
        self.start_candidate();self.flow.rollback(True,1)
        restored=json.loads(self.state.read_text());value=self.flow.read()
        receipt=value['rollback_receipt']
        self.assertEqual(restored['pid'],303);self.assertEqual(self.c.launch.call_count,2)
        self.assertEqual(receipt['kind'],'legacy-rollback');self.assertFalse(receipt['health_nonce_verified'])
        self.assertNotIn('startup_nonce',receipt);self.assertEqual(receipt['identity'],restored)
        self.assertEqual(self.active.read_text(),self.raw)
        self.flow.resume(restored);self.assertFalse(json.loads(self.flow.path.read_text())['blocked'])
        self.assertEqual(self.c.stop.call_count,2)  # original once, candidate once

    def test_rollback_after_original_stop_before_candidate_start(self):
        self.flow.stop(self.old)
        self.flow.rollback(True,1);self.c.launch.assert_called_once()
        restored=json.loads(self.state.read_text());self.flow.resume(restored)
        self.assertEqual(self.active.read_text(),self.raw)

    def test_failed_legacy_warmup_never_activates_or_retries(self):
        self.flow.stop(self.old)
        real_launch=self.c.launch.side_effect
        def failed(*args):
            record=real_launch(*args);self.health.update(ready=False,failed=True,warmup_complete=False);return record
        self.c.launch.side_effect=failed
        with self.assertRaisesRegex(SystemExit,'warmup failed'):self.flow.rollback(True,1)
        self.assertEqual(self.flow.read()['phase'],'rollback_failed')
        with self.assertRaisesRegex(SystemExit,'already attempted'):self.flow.rollback(True,1)
        self.c.launch.assert_called_once();self.assertTrue(self.flow.read()['blocked'])

    def test_legacy_rollback_timeout_stays_closed_without_retry(self):
        self.flow.stop(self.old)
        with patch.object(bootstrap.time,'monotonic',side_effect=[0,2]):
            with self.assertRaisesRegex(SystemExit,'readiness timeout'):self.flow.rollback(True,1)
        self.assertEqual(self.flow.read()['phase'],'rollback_failed')
        with self.assertRaisesRegex(SystemExit,'already attempted'):self.flow.rollback(True,1)
        self.c.launch.assert_called_once();self.assertTrue(self.flow.read()['blocked'])

    def test_external_barrier_expiry_prevents_resume_even_after_candidate_success(self):
        self.start_candidate()
        self.evidence['verified_at']=(datetime.now(timezone.utc)-timedelta(minutes=16)).isoformat();self.write_proof()
        with self.assertRaisesRegex(SystemExit,'expired'):self.flow.resume(self.new)
        self.assertTrue(json.loads(self.flow.path.read_text())['blocked'])

    def test_wrong_legacy_ready_identity_or_nonce_never_accepted(self):
        self.flow.stop(self.old);self.flow.rollback(True,1)
        current=json.loads(self.state.read_text());value=self.flow.read()
        with self.assertRaisesRegex(SystemExit,'launch record'):
            self.flow.ready(dict(current,startup_nonce='old'),value,self.old_binding)
        self.c.owns_loopback.return_value=False
        with self.assertRaisesRegex(SystemExit,'identity differs'):self.flow.resume(current)

    def test_legacy_source_binding_requires_reviewed_tokens_without_admission_file(self):
        source=Path(self.old['source']);source.mkdir(parents=True)
        code=source/'photo_service.py';code.write_text('x = 1\n# reviewed fixture\n')
        real=BootstrapLifecycle(self.c,self.old)
        with patch.object(bootstrap,'LEGACY_SERVICE_TOKENS',token_digest(code)), \
             patch.object(bootstrap.Lifecycle,'source_binding',return_value={}) as binding:
            result=real.source_binding(source,Path(self.old['python']))
            self.assertEqual(result['control_protocol'],1)
            self.assertNotIn('photo_admission.py',binding.call_args.args[2])
            code.write_text('x = 2\n')
            with self.assertRaisesRegex(SystemExit,'reviewed single-warm'):real.source_binding(source,Path(self.old['python']))

    def test_tcp_quiet_parser_rejects_pending_half_closed_and_established(self):
        for state in ('ESTAB','SYN-RECV','SYN-SENT','CLOSE-WAIT','FIN-WAIT-1','LAST-ACK'):
            with self.subTest(state=state),patch.object(control.subprocess,'check_output',return_value=state+' 0 0 127.0.0.1:8025 x\n'):
                self.assertFalse(control.photo_connections_quiet())
        with patch.object(control.subprocess,'check_output',return_value='LISTEN 0 8 127.0.0.1:8025 x\nTIME-WAIT 0 0 x x\n'):
            self.assertTrue(control.photo_connections_quiet())

    def test_cli_routes_bootstrap_through_existing_lock_and_requires_evidence(self):
        mount=json.dumps({'filesystems':[dict(target=str(self.root),fstype='nfs4',source=control.EXPECTED_NFS,options='rw')]})
        with patch.object(control,'ROOT',self.root),patch.object(control,'STATE',self.state),patch.object(control,'ACTIVE',self.active), \
             patch.object(control.subprocess,'check_output',return_value=mount), \
             patch.object(control,'BootstrapLifecycle') as entry,patch('sys.argv',['control','bootstrap','--ingress-evidence',str(self.proof)]):
            control.main();entry.return_value.bootstrap.assert_called_once_with(self.old,self.proof,180)
        with patch('sys.argv',['control','bootstrap']),self.assertRaisesRegex(SystemExit,'requires --ingress-evidence'):
            control.main()

if __name__=='__main__':
    signal.signal(signal.SIGALRM,lambda *_:(_ for _ in ()).throw(TimeoutError('Offline bootstrap budget exceeded')))
    signal.alarm(30)
    try:unittest.main(verbosity=2)
    finally:signal.alarm(0)
