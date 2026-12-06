"""Scoped CPU-only lifecycle checks. No sockets, subprocesses, models or signals.

Run this file directly with Python -I -B. It installs a fail-closed audit hook,
uses real temporary-file locks, and fakes only external process/health evidence.
"""
import contextlib
import importlib.abc
import importlib.util
import io
import json
import os
import re
from pathlib import Path
import shutil
import signal
import sys
import tempfile
import types
import unittest
from unittest.mock import Mock, patch

HERE=Path(__file__).resolve().parent
REPO=HERE.parent.parent
PHOTO=REPO/'experiments/skin-vlm'
sys.path[:0]=[str(HERE),str(PHOTO)]

class NoModels(importlib.abc.MetaPathFinder):
    def find_spec(self,fullname,path=None,target=None):
        if fullname.split('.')[0] in {'torch','torchvision','transformers','triton','peft'}:
            raise AssertionError('Model framework import forbidden: '+fullname)

sys.meta_path.insert(0,NoModels())
def audit(event,args):
    if event in {'socket.__new__','socket.connect','socket.bind','subprocess.Popen','os.kill','os.killpg','signal.pidfd_send_signal','os.fork','os.posix_spawn','os.exec'}:
        raise AssertionError('Offline check forbids '+event)
sys.addaudithook(audit)

import photo_lifecycle as lifecycle
from photo_admission import PhotoAdmission
spec=importlib.util.spec_from_file_location('tested_photo_control',HERE/'manage-photo-model.py')
control=importlib.util.module_from_spec(spec);spec.loader.exec_module(control)

# Do not load Pillow or SkinVLM to check request admission/health. Neither test
# reaches the decoder or engine; their unchanged CPU acceptance already passed.
pil=types.ModuleType('PIL');pil.Image=types.SimpleNamespace();pil.UnidentifiedImageError=ValueError
skin=types.ModuleType('skin_vlm');skin.SkinVLM=Mock(side_effect=AssertionError('No model'))
with patch.dict(sys.modules,{'PIL':pil,'skin_vlm':skin}):
    spec=importlib.util.spec_from_file_location('tested_photo_http',PHOTO/'photo_service.py')
    service=importlib.util.module_from_spec(spec);spec.loader.exec_module(service)

class LifecycleChecks(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name).resolve();self.directory=self.root/'outputs/runtime'
        self.directory.mkdir(parents=True);self.state=self.directory/'pids/photo-model.identity.json'
        self.state.parent.mkdir();self.active=self.directory/'photo-model.active.json'
        self.old=self.record('old',101);self.new=self.record('new',202)
        for record in (self.old,self.new):
            Path(record['python']).parent.mkdir(parents=True)
            Path(record['python']).write_text('fake interpreter; never executed')
        self.old_ready=Path(self.old['python']).parent.parent/'runtime-ready.json'
        self.old_ready.write_text('{"profile":"secure-rocm71"}\n')
        self.raw=json.dumps({k:self.old[k] for k in ('source','python','port')},indent=3)+'\n'
        self.active.write_text(self.raw);self.state.write_text(json.dumps(self.old))
        self.health=dict(control_protocol=2,maintenance=True,busy=False,model_ready=True,
                         failed=False,warmup_complete=True,startup_nonce='test-token')
        self.c=types.SimpleNamespace(ROOT=self.root,STATE=self.state,ACTIVE=self.active,
            photo_identity=Mock(return_value=True),live=Mock(return_value=True),
            owns_loopback=Mock(return_value=True),health=Mock(side_effect=lambda port:dict(self.health)),
            port_open=Mock(return_value=False),stop=Mock(side_effect=lambda r,p:p.unlink()),
            launch=Mock(side_effect=self.launch),wait_ready=Mock())
        self.flow=lifecycle.Lifecycle(self.c)
        self.old_binding={k:self.old[k] for k in ('source','python','port')}
        self.new_binding=dict({k:self.new[k] for k in ('source','python','port')},profile=lifecycle.PROFILE)
        self.flow.source_binding=Mock(return_value=self.old_binding)
        self.flow.candidate_binding=Mock(return_value=self.new_binding)
        self.flow.no_process=Mock()
        self.value=dict(schema=1,blocked=True,token='test-token',original=self.old,
            original_active=self.raw,original_binding=self.old_binding,
            original_ready_sha256=lifecycle.digest(self.old_ready),start_attempted=False,
            rollback_attempted=False,original_stop_attempted=False,candidate_binding=self.new_binding)
        self.write('prepared')
    def record(self,name,pid):
        source=self.root/'src'/name;py=self.root/'envs'/name/'bin/python'
        return dict(source=str(source),python=str(py),port=8025,pid=pid,start_ticks=str(pid),
                    command=[str(py),'-u',str(source/'photo_service.py')],startup_nonce='test-token')
    def write(self,phase):self.flow.save(self.value,phase)
    def launch(self,source,python,port,instance,nonce):
        record=self.new.copy() if str(python)==self.new['python'] else dict(self.old,pid=303,start_ticks='303')
        record['startup_nonce']=nonce;self.health['startup_nonce']=nonce
        self.state.write_text(json.dumps(record));return record
    def failed(self):
        self.value.update(start_attempted=True,candidate_record=self.new,original_stop_attempted=True)
        self.write('candidate_failed');self.state.write_text(json.dumps(self.new))
    def start_success(self):
        self.write('stopped');self.state.unlink();self.flow.start(True,1,True)

    def test_admission_and_exclusive_lock_cover_existing_request(self):
        self.flow.path.unlink();gate=PhotoAdmission(self.directory)
        with gate.lease() as admitted:
            self.assertTrue(admitted)
            self.write('draining')
            with gate.lease() as second:self.assertFalse(second)
            with self.assertRaisesRegex(SystemExit,'leases'):
                with self.flow.exclusive():pass
        with self.flow.exclusive():
            with gate.lease() as admitted:self.assertFalse(admitted)
        self.assertTrue(gate.blocked())

    def test_invalid_or_unreadable_admission_state_fails_closed(self):
        gate=PhotoAdmission(self.directory)
        for raw in ('bad','[]','{}','{"schema":1,"blocked":0}'):
            self.flow.path.write_text(raw)
            with gate.lease() as admitted:self.assertFalse(admitted)
        with patch.object(Path,'read_text',side_effect=PermissionError):self.assertTrue(gate.blocked())
        missing=PhotoAdmission(self.root/'missing')
        with missing.lease() as admitted:self.assertFalse(admitted)

    def test_drain_busy_timeout_stays_closed_and_never_stops(self):
        self.flow.path.unlink();self.health['busy']=True
        with self.assertRaisesRegex(SystemExit,'Drain incomplete'):self.flow.begin(self.old,0)
        self.assertTrue(self.flow.read()['blocked']);self.c.stop.assert_not_called()
        self.assertEqual(self.flow.read()['phase'],'draining')

    def test_legacy_service_cannot_claim_drain_support(self):
        self.flow.path.unlink();self.health.pop('control_protocol')
        with self.assertRaisesRegex(SystemExit,'protocol 2'):self.flow.begin(self.old,0)
        self.assertFalse(self.flow.path.exists());self.c.stop.assert_not_called()

    def test_drain_and_prepare_bind_evidence_before_stop(self):
        self.flow.path.unlink();self.flow.begin(self.old,0)
        self.flow.prepare(Path(self.new['source']),Path(self.new['python']))
        self.assertEqual(self.flow.read()['phase'],'prepared')
        self.assertEqual(self.flow.read()['original_active'],self.raw)
        self.c.stop.assert_not_called()
        self.flow.stop(self.old);self.c.stop.assert_called_once_with(self.old,self.state)
        self.assertEqual(self.flow.read()['phase'],'stopped')

    def test_missing_candidate_proof_cannot_stop_original(self):
        self.write('drained');self.flow.candidate_binding.side_effect=SystemExit('Missing evidence')
        with self.assertRaisesRegex(SystemExit,'Missing evidence'):
            self.flow.prepare(Path(self.new['source']),Path(self.new['python']))
        with self.assertRaisesRegex(SystemExit,'Prepare'):self.flow.stop(self.old)
        self.c.stop.assert_not_called();self.assertTrue(self.state.exists())

    def test_stop_failure_never_reissues_signal_or_cancels_maintenance(self):
        self.c.stop.side_effect=SystemExit('normal stop timed out')
        with self.assertRaisesRegex(SystemExit,'timed out'):self.flow.stop(self.old)
        with self.assertRaises(SystemExit):self.flow.stop(self.old)
        with self.assertRaises(SystemExit):self.flow.rollback(False,1)
        self.c.stop.assert_called_once();self.assertTrue(self.flow.read()['blocked'])

    def test_candidate_start_needs_authorization_and_never_retries(self):
        self.write('stopped');self.state.unlink()
        with self.assertRaisesRegex(SystemExit,'allow-model-start'):self.flow.start(False,1)
        self.c.launch.assert_not_called()
        self.c.launch.side_effect=SystemExit('launch outcome unknown')
        with self.assertRaisesRegex(SystemExit,'outcome unknown'):self.flow.start(True,1)
        with self.assertRaisesRegex(SystemExit,'already attempted'):self.flow.start(True,1)
        with self.assertRaisesRegex(SystemExit,'Launch outcome unknown'):self.flow.cleanup()
        self.c.launch.assert_called_once();self.assertTrue(self.flow.read()['blocked'])

    def test_start_attest_activate_resume_one_launch_and_archive(self):
        self.start_success();self.c.launch.assert_called_once();self.c.wait_ready.assert_called_once()
        value=self.flow.read();self.assertEqual(value['phase'],'activated')
        receipt=json.loads((Path(self.new['python']).parent.parent/'runtime-ready.json').read_text())
        self.assertEqual(receipt['identity'],self.new);self.assertEqual(receipt['binding'],self.new_binding)
        self.assertTrue(PhotoAdmission(self.directory).blocked())
        self.flow.resume(self.new);self.assertFalse(PhotoAdmission(self.directory).blocked())
        self.assertEqual(len(list((self.directory/'photo-maintenance-history').glob('*.json'))),1)

    def test_stale_nonce_or_failed_warmup_never_creates_runtime_receipt(self):
        self.write('starting')
        for change in ({'startup_nonce':'old'},{'failed':True},{'warmup_complete':False},{'busy':True}):
            with self.subTest(change=change),patch.dict(self.health,change):
                with self.assertRaises(SystemExit):self.flow.attest(self.new)
        self.assertFalse((Path(self.new['python']).parent.parent/'runtime-ready.json').exists())
        self.assertEqual(self.active.read_text(),self.raw)

    def test_changed_source_or_receipt_prevents_activation_and_resume(self):
        self.write('starting');self.flow.attest(self.new)
        self.flow.candidate_binding.return_value=dict(self.new_binding,changed=True)
        with self.assertRaisesRegex(SystemExit,'changed'):self.flow.activate(self.new)
        self.flow.candidate_binding.return_value=self.new_binding;self.flow.activate(self.new)
        ready=Path(self.new['python']).parent.parent/'runtime-ready.json'
        ready.write_text('{"identity":{}}')
        with self.assertRaisesRegex(SystemExit,'evidence changed'):self.flow.resume(self.new)
        self.assertTrue(PhotoAdmission(self.directory).blocked())

    def test_cleanup_busy_or_changed_identity_never_signals(self):
        self.failed();self.health['busy']=True
        with self.assertRaises(SystemExit):self.flow.cleanup()
        self.health['busy']=False;self.state.write_text(json.dumps(dict(self.new,startup_nonce='stale')))
        with self.assertRaisesRegex(SystemExit,'does not belong'):self.flow.cleanup()
        self.c.stop.assert_not_called()

    def test_failed_candidate_cleanup_only_one_normal_stop(self):
        self.failed();self.c.stop.side_effect=SystemExit('still running')
        with self.assertRaisesRegex(SystemExit,'still running'):self.flow.cleanup()
        with self.assertRaisesRegex(SystemExit,'stop already attempted'):self.flow.cleanup()
        self.c.stop.assert_called_once();self.c.launch.assert_not_called()
        self.c.live.return_value=False;self.flow.cleanup()
        self.assertFalse(self.state.exists());self.c.stop.assert_called_once()
        self.assertEqual(self.flow.read()['phase'],'candidate_stopped')

    def test_dead_candidate_cleanup_requires_pid_absence_and_free_port(self):
        self.failed();self.c.live.return_value=False
        self.flow.no_process.side_effect=SystemExit('Recorded PID still exists')
        with self.assertRaisesRegex(SystemExit,'PID still exists'):self.flow.cleanup()
        self.assertTrue(self.state.exists());self.c.stop.assert_not_called()
        self.flow.no_process.side_effect=None;self.flow.cleanup()
        self.assertFalse(self.state.exists());self.c.stop.assert_not_called()

    def test_pid_absence_check_refuses_reused_pid_and_foreign_listener(self):
        real=lifecycle.Lifecycle(self.c)
        with patch.object(Path,'exists',return_value=True),self.assertRaisesRegex(SystemExit,'PID still exists'):
            real.no_process(self.new)
        self.c.port_open.return_value=True
        with patch.object(Path,'exists',return_value=False),self.assertRaisesRegex(SystemExit,'port still occupied'):
            real.no_process(self.new)

    def test_rollback_before_stop_is_cancellation_without_model_start(self):
        self.flow.rollback(False,1);self.flow.resume(self.old)
        self.c.launch.assert_not_called();self.c.stop.assert_not_called()
        self.assertEqual(self.active.read_text(),self.raw);self.assertFalse(PhotoAdmission(self.directory).blocked())

    def test_rollback_restores_exact_pointer_with_fresh_identity_once(self):
        self.start_success();self.flow.rollback(True,1)
        restored=json.loads(self.state.read_text())
        self.assertEqual(restored['pid'],303);self.assertNotEqual(restored,self.old)
        self.assertEqual(self.active.read_text(),self.raw)
        self.assertEqual(self.c.launch.call_count,2);self.c.stop.assert_called_once_with(self.new,self.state)
        with self.assertRaisesRegex(SystemExit,'already attempted'):self.flow.rollback(True,1)
        self.flow.resume(restored);self.assertFalse(PhotoAdmission(self.directory).blocked())

    def test_rollback_failure_stays_closed_no_second_attempt(self):
        self.failed();self.c.launch.side_effect=SystemExit('rollback failed')
        with self.assertRaisesRegex(SystemExit,'rollback failed'):self.flow.rollback(True,1)
        with self.assertRaisesRegex(SystemExit,'already attempted'):self.flow.rollback(True,1)
        with self.assertRaises(SystemExit):self.flow.resume(self.old)
        self.c.launch.assert_called_once();self.assertTrue(PhotoAdmission(self.directory).blocked())

    def test_http_maintenance_rejection_before_body_or_inference(self):
        handler=object.__new__(service.Handler);handler.path='/analyze'
        handler.reply=Mock();handler.analyze_admitted=Mock(side_effect=AssertionError('body/model forbidden'))
        with patch.object(service,'ADMISSION',PhotoAdmission(self.directory)):
            handler.do_POST()
        handler.reply.assert_called_once_with(503,{'error':'inference_unavailable'})
        handler.analyze_admitted.assert_not_called()

    def test_http_health_distinguishes_warm_model_from_admission(self):
        handler=object.__new__(service.Handler);handler.path='/health';handler.reply=Mock()
        with patch.object(service,'ADMISSION',PhotoAdmission(self.directory)), \
             patch.object(service,'STATE',dict(ready=True,failed=False,warmup_complete=True)), \
             patch.object(service,'STARTUP_NONCE','new-nonce'):
            handler.do_GET()
        status,payload=handler.reply.call_args.args
        self.assertEqual(status,200);self.assertFalse(payload['ready']);self.assertTrue(payload['model_ready'])
        self.assertTrue(payload['maintenance']);self.assertEqual(payload['startup_nonce'],'new-nonce')

    def test_ready_failed_takes_precedence_and_strict_checks_nonce(self):
        with patch.object(control,'live',return_value=True),patch.object(control,'health',return_value=dict(ready=True,failed=True)):
            with self.assertRaisesRegex(SystemExit,'failed to load'):control.wait_ready(self.new,1)
        with patch.object(control,'live',return_value=True),patch.object(control,'health',return_value=dict(self.health,startup_nonce='old')):
            with self.assertRaisesRegex(SystemExit,'another startup'):control.wait_ready(self.new,1,strict=True)
        with patch.object(control,'live',return_value=True),patch.object(control,'owns_loopback',return_value=True),patch.object(control,'health',return_value=self.health):
            self.assertEqual(control.wait_ready(self.new,1,strict=True),self.health)

    def test_cli_requires_prepare_and_permission_before_launch(self):
        mount=json.dumps({'filesystems':[dict(target=str(self.root),fstype='nfs4',source=control.EXPECTED_NFS,options='rw')]})
        with patch.object(control,'ROOT',self.root),patch.object(control,'STATE',self.state),patch.object(control,'ACTIVE',self.active), \
             patch.object(control.subprocess,'check_output',return_value=mount),patch.object(control,'launch') as launch, \
             patch.object(control,'live',return_value=False),patch('sys.argv',['control','start']):
            with self.assertRaisesRegex(SystemExit,'allow-model-start'):control.main()
            launch.assert_not_called()

    def test_unsettled_startup_cannot_be_cleaned_or_rolled_back(self):
        self.failed();self.health.update(model_ready=False,failed=False,warmup_complete=False,busy=False)
        with self.assertRaisesRegex(SystemExit,'not settled'):self.flow.cleanup()
        with self.assertRaisesRegex(SystemExit,'not settled'):self.flow.rollback(True,1)
        self.c.stop.assert_not_called();self.c.launch.assert_not_called()
        self.assertTrue(PhotoAdmission(self.directory).blocked())

    def test_changed_original_prevents_stopping_candidate_for_rollback(self):
        self.failed();self.old_ready.write_text('changed')
        with self.assertRaisesRegex(SystemExit,'Original runtime evidence changed'):self.flow.rollback(True,1)
        self.c.stop.assert_not_called();self.c.launch.assert_not_called()
        self.assertEqual(json.loads(self.state.read_text()),self.new)

    def test_terminal_failed_warmup_allows_one_identity_checked_cleanup(self):
        self.failed();self.health.update(model_ready=False,failed=True,warmup_complete=False,busy=False)
        self.flow.cleanup();self.c.stop.assert_called_once_with(self.new,self.state)
        self.assertEqual(self.flow.read()['phase'],'candidate_stopped')
        self.c.launch.assert_not_called()

    def test_container_baseline_reads_new_receipt_and_rejects_incomplete_maintenance(self):
        spec=importlib.util.spec_from_file_location('tested_rebuild',HERE/'verify-container-rebuild.py')
        rebuild=importlib.util.module_from_spec(spec);spec.loader.exec_module(rebuild)
        self.start_success();self.flow.resume(self.new)
        with patch.object(rebuild,'ROOT',self.root),patch.object(lifecycle.Lifecycle,'candidate_binding',return_value=self.new_binding):
            self.assertEqual(rebuild.active_configuration(self.new,True),self.active)
            self.value.update(blocked=True);self.write('activated')
            with self.assertRaisesRegex(ValueError,'incomplete'):rebuild.active_configuration(self.new,True)
            self.value['blocked']=False;self.write('complete')
            (Path(self.new['python']).parent.parent/'runtime-ready.json').write_text('{}')
            with self.assertRaisesRegex(ValueError,'receipt differs'):rebuild.active_configuration(self.new,True)

    def test_drift_after_prepare_is_rejected_before_stopping_original(self):
        self.flow.candidate_binding.return_value=dict(self.new_binding,changed=True)
        with self.assertRaisesRegex(SystemExit,'candidate changed before'):self.flow.stop(self.old)
        self.flow.candidate_binding.return_value=self.new_binding
        self.active.write_text('{}')
        with self.assertRaisesRegex(SystemExit,'Original configuration changed'):self.flow.stop(self.old)
        self.c.stop.assert_not_called();self.c.launch.assert_not_called()
        self.assertFalse(self.flow.read()['original_stop_attempted'])

    def test_real_binding_checks_pinned_install_and_cpu_evidence_without_imports(self):
        real=lifecycle.Lifecycle(self.c);source=Path(self.new['source']);source.mkdir(parents=True)
        for name in lifecycle.SOURCE_FILES:
            dest=source/name;dest.parent.mkdir(parents=True,exist_ok=True)
            if name.startswith('data/'):
                # Receipt binding only: never decode or pretend this is the real
                # separately verified CC-BY startup workload.
                dest.write_bytes(b'synthetic offline binding fixture')
            else:shutil.copyfile(PHOTO/name,dest)
        model=self.root/'models/qwen3-vl-4b-instruct';model.mkdir(parents=True)
        (model/'artifact-metadata.json').write_text('{"verified":true}')
        env=Path(self.new['python']).parent.parent
        profile=PHOTO/'photo-profiles/py311-rocm71-filelock433'
        shutil.copyfile(profile/'requirements.lock',env/'approved-requirements.lock')
        wheels={n:dict(version=v,sha256=h) for n,v,h in re.findall(
            r'^([a-z0-9-]+)==(\S+) --hash=sha256:([0-9a-f]{64})$',
            (profile/'requirements.lock').read_text(),re.M)}
        installation=dict(profile=lifecycle.PROFILE,status='dependencies_installed_not_runtime_validated',
            lock_hashes={'requirements.lock':lifecycle.LOCK_SHA},wheels=wheels,
            installed=[(k,v['version']) for k,v in wheels.items()])
        (env/'installation-record.json').write_text(json.dumps(installation))
        cpu=env/'cpu-acceptance-20261206';cpu.mkdir()
        proof=dict(status='passed',count=6,checks=list(lifecycle.CPU_CHECKS),target=str(env),models_loaded=False,gpu_probed=False)
        (cpu/'result.json').write_text(json.dumps(proof))
        binding=real.candidate_binding(source,Path(self.new['python']))
        self.assertEqual(binding['lock_sha256'],lifecycle.LOCK_SHA)
        (cpu/'result.json').write_text(json.dumps(dict(proof,gpu_probed=True)))
        with self.assertRaisesRegex(SystemExit,'CPU evidence'):real.candidate_binding(source,Path(self.new['python']))
        (source/'core.py').write_text('changed')
        with self.assertRaisesRegex(SystemExit,'source changed'):real.source_binding(source,Path(self.new['python']))

if __name__=='__main__':
    signal.signal(signal.SIGALRM,lambda *_:(_ for _ in ()).throw(TimeoutError('Offline test budget exceeded')))
    signal.alarm(30)
    try:unittest.main(verbosity=2)
    finally:signal.alarm(0)
