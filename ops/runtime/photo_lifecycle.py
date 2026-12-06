"""Explicit, fail-closed maintenance transaction for the existing photo controller.

Import is inert. Only start/rollback with an explicit model-start flag can call
launch(). A failed attempt is never retried automatically. No new HTTP API.
"""
from contextlib import contextmanager
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
import re
from pathlib import Path
import tempfile
import time
import uuid

PROFILE = 'photo-py311-rocm71-filelock433'
LOCK_SHA = 'f251ac49524cec75115716b4b6cccbe6e74b1a357fd174f5e0c54ff5af624015'
CPU_CHECKS = {'actual_decoder_jpeg_png_webp', 'actual_decoder_exif_orientation',
              'actual_decoder_invalid_size_format_truncation',
              'actual_decoder_transparency_animation_rejected',
              'quality_rejection_and_manual_confirmation_contract',
              'patched_filelock_contention_and_release'}
CPU_SOURCE_HASHES = {'skin_vlm.py':'26eaa2b27921e72b6a431c36ebf1892caba4e6c38f1faedb0ea93181f54d3c19',
                    'core.py':'b082e0c3fab40811196340eab8e3d1237c77fbf25d3f67a07aa58fa51e252fdb'}
SOURCE_FILES = ('photo_service.py','photo_admission.py','skin_vlm.py','core.py',
                'rocm_patch_projection.py','download_model.py',
                'data/public_acne_ccby4.jpg','data/public_image_attribution.json')


def require(ok, message):
    if not ok: raise SystemExit(message)


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def atomic(path, value):
    path = Path(path)
    require(not path.is_symlink(), 'Refusing symlink state file')
    raw = value if isinstance(value, str) else json.dumps(value,indent=2)+'\n'
    fd, temporary = tempfile.mkstemp(prefix='.'+path.name+'-',dir=path.parent)
    try:
        with os.fdopen(fd,'w') as stream:
            os.fchmod(stream.fileno(),0o600)
            stream.write(raw); stream.flush(); os.fsync(stream.fileno())
        os.replace(temporary,path)
    finally:
        if os.path.exists(temporary): os.unlink(temporary)


class Lifecycle:
    def __init__(self, control):
        self.c = control
        self.directory = control.ROOT/'outputs/runtime'
        self.path = self.directory/'photo-model.maintenance.json'
        self.gate = self.directory/'photo-model.admission.lock'

    def read(self):
        try: value=json.loads(self.path.read_text())
        except (OSError, ValueError): raise SystemExit('Missing/invalid maintenance transaction')
        require(value.get('schema')==1 and value.get('blocked') is True and
                isinstance(value.get('token'),str), 'Active maintenance required')
        return value

    def save(self, value, phase):
        value.update(phase=phase,updated_at=datetime.now(timezone.utc).isoformat())
        atomic(self.path,value)

    @contextmanager
    def exclusive(self):
        fd=os.open(self.gate,os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)
        try:
            try: fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
            except BlockingIOError: raise SystemExit('Photo requests still hold admission leases')
            yield
        finally:
            os.close(fd)

    def record(self):
        try: record=json.loads(self.c.STATE.read_text())
        except FileNotFoundError: return None
        require(self.c.photo_identity(record), 'Invalid photo identity')
        return record

    def health(self, record, ready=False):
        require(record and self.c.live(record) and self.c.owns_loopback(record),
                'Photo process/listener identity does not match')
        payload=self.c.health(record['port'])
        require(isinstance(payload,dict) and payload.get('control_protocol')==2 and
                payload.get('maintenance') is True and payload.get('busy') is False,
                'Need protocol 2 maintenance and idle health; no unsafe fallback')
        if ready:
            require(payload.get('model_ready') is True and payload.get('failed') is False and
                    payload.get('warmup_complete') is True, 'Warmup has not succeeded')
        return payload

    def source_binding(self, source, python, source_files=SOURCE_FILES):
        source=Path(source); python=Path(python)
        require(source.is_absolute() and python.is_absolute() and
                source.resolve().is_relative_to(self.c.ROOT) and
                python.resolve().is_relative_to(self.c.ROOT), 'Paths must remain on persistent storage')
        files={name:digest(source/name) for name in source_files}
        require(all(files[n]==h for n,h in CPU_SOURCE_HASHES.items()),
                'Photo decoding source changed; existing CPU acceptance no longer applies')
        # Runtime identity and installation evidence, never import target packages.
        model=self.c.ROOT/'models/qwen3-vl-4b-instruct/artifact-metadata.json'
        return dict(source=str(source.resolve()),python=str(python),source_files=files,
                    executable_sha256=digest(python),model_metadata_sha256=digest(model),port=8025)

    def candidate_binding(self, source, python):
        binding=self.source_binding(source,python)
        env=Path(python).parent.parent
        installation=env/'installation-record.json'; cpu=env/'cpu-acceptance-20261206/result.json'
        record=json.loads(installation.read_text()); acceptance=json.loads(cpu.read_text())
        require(record.get('profile')==PROFILE and
                record.get('status')=='dependencies_installed_not_runtime_validated', 'Wrong installation evidence')
        require(record.get('lock_hashes',{}).get('requirements.lock')==LOCK_SHA and
                digest(env/'approved-requirements.lock')==LOCK_SHA, 'Photo lock mismatch')
        installed={n.lower().replace('_','-'):v for n,v in record['installed']}
        wheels=record['wheels']
        pins={n:dict(version=v,sha256=h) for n,v,h in re.findall(
            r'^([a-z0-9-]+)==(\S+) --hash=sha256:([0-9a-f]{64})$',
            (env/'approved-requirements.lock').read_text(),re.M)}
        require(len(pins)==45 and set(wheels)==set(pins) and
                all(wheels[n].get('version')==p['version'] and wheels[n].get('sha256')==p['sha256']
                    for n,p in pins.items()), 'Installation evidence differs from approved pins')
        require(len(installed)==45 and installed=={n:r['version'] for n,r in wheels.items()} and
                installed.get('filelock')=='4.3.3' and installed.get('pillow')=='13.0.0', 'Incomplete installed profile')
        require(acceptance.get('status')=='passed' and acceptance.get('count')==6 and
                set(acceptance.get('checks',[]))==CPU_CHECKS and acceptance.get('target')==str(env) and
                acceptance.get('models_loaded') is False and acceptance.get('gpu_probed') is False,
                'Missing successful isolated CPU evidence')
        binding.update(profile=PROFILE,installation_sha256=digest(installation),cpu_sha256=digest(cpu),
                       lock_sha256=LOCK_SHA)
        return binding

    def begin(self, record, seconds):
        require(record and self.c.live(record), 'Drain requires the current managed service')
        if self.path.exists():
            existing=json.loads(self.path.read_text())
            if existing.get('blocked') is True:
                require(existing.get('original')==record and existing.get('phase') in {'draining','drained'},
                        'Another maintenance transaction is in progress')
                value=existing
            else:
                require(existing.get('schema')==1 and existing.get('blocked') is False,
                        'Invalid maintenance state; fail closed')
                value=None
        else: value=None
        if value is None:
            # Do not begin on legacy code which cannot enforce the admission gate.
            health=self.c.health(record['port'])
            require(isinstance(health,dict) and health.get('control_protocol')==2 and
                    self.c.owns_loopback(record), 'Deploy the protocol 2 service before managed drain')
            raw=self.c.ACTIVE.read_text(); active=json.loads(raw)
            require(all(active.get(k)==record[k] for k in ('source','python','port')), 'Active/identity mismatch')
            binding=self.source_binding(record['source'],record['python'])
            value=dict(schema=1,blocked=True,token=uuid.uuid4().hex,original=record,
                       original_active=raw,original_binding=binding,
                       original_ready_sha256=digest(Path(record['python']).parent.parent/'runtime-ready.json'),
                       start_attempted=False,rollback_attempted=False,original_stop_attempted=False)
            self.save(value,'draining')  # Persist rejection BEFORE waiting for old requests.
        deadline=time.monotonic()+seconds
        while True:
            try:
                with self.exclusive(): self.health(record)
                self.save(value,'drained'); return
            except SystemExit:
                if time.monotonic()>=deadline: raise SystemExit('Drain incomplete; maintenance stays closed')
                time.sleep(.1)

    def prepare(self, source, python):
        value=self.read()
        require(value['phase'] in {'drained','prepared'} and not value['start_attempted'], 'Cannot replace an attempted candidate')
        require(Path(python).parent.parent.resolve()!=Path(value['original']['python']).parent.parent.resolve(),
                'Candidate must use an independent environment')
        binding=self.candidate_binding(source,python)
        with self.exclusive(): self.health(value['original'],ready=True)
        value['candidate_binding']=binding; self.save(value,'prepared')

    def stop(self, record):
        value=self.read()
        require(value['phase']=='prepared' and record==value['original'] and
                not value.get('original_stop_attempted'), 'Prepare candidate before one original stop')
        binding=value['candidate_binding']
        require(self.candidate_binding(binding['source'],binding['python'])==binding,
                'Prepared candidate changed before original stop')
        old=value['original_binding']
        require(self.source_binding(old['source'],old['python'])==old and
                self.c.ACTIVE.read_text()==value['original_active'] and
                digest(Path(old['python']).parent.parent/'runtime-ready.json')==value['original_ready_sha256'],
                'Original configuration changed before stop')
        with self.exclusive():
            self.health(record)
            value['original_stop_attempted']=True; self.save(value,'stopping')
            try: self.c.stop(record,self.c.STATE)
            except BaseException:
                self.save(value,'stop_failed'); raise
        self.save(value,'stopped')

    def no_process(self, record):
        # Missing /proc plus free socket is stronger than merely live()==False;
        # a reused PID or unknown listener requires an operator, never a signal.
        require(not (Path('/proc')/str(record['pid'])).exists(), 'Recorded PID still exists; inspect before recovery')
        require(not self.c.port_open(8025), 'Photo port still occupied')

    def cleanup(self):
        value=self.read(); record=self.record()
        require(value.get('start_attempted') and not value.get('rollback_attempted'), 'No failed candidate to clean')
        require(value['phase'] in {'starting','candidate_failed','candidate_ready','activated','candidate_stopped',
                                   'candidate_stopping','candidate_stop_failed'},
                'Candidate cleanup not allowed in this phase')
        if record:
            require(record.get('startup_nonce')==value['token'] and
                    all(record[k]==value['candidate_binding'][k] for k in ('source','python','port')),
                    'Candidate identity does not belong to this transaction')
            if self.c.live(record):
                require(not value.get('candidate_stop_attempted'), 'Candidate stop already attempted; inspect without signalling again')
                with self.exclusive():
                    payload=self.health(record)
                    settled=((payload.get('failed') is True and payload.get('model_ready') is False and
                              payload.get('warmup_complete') is False) or
                             (payload.get('failed') is False and payload.get('model_ready') is True and
                              payload.get('warmup_complete') is True))
                    require(settled,'Startup has not settled; do not signal or start another model')
                    value['candidate_stop_attempted']=True; self.save(value,'candidate_stopping')
                    try: self.c.stop(record,self.c.STATE)
                    except BaseException:
                        self.save(value,'candidate_stop_failed'); raise
            else:
                self.no_process(record)
                self.c.STATE.unlink()  # under the existing controller lock
        else:
            known=value.get('candidate_record')
            require(known is not None or value.get('candidate_stop_confirmed'),
                    'Launch outcome unknown; inspect child processes before recovery')
            if known: self.no_process(known)
            require(not self.c.port_open(8025),'Unknown photo listener; cannot recover')
        value['candidate_stop_confirmed']=True
        self.save(value,'candidate_stopped')

    def ready(self, record, value, binding):
        payload=self.health(record,ready=True)
        require(record.get('startup_nonce')==value['token'] and
                payload.get('startup_nonce')==value['token'], 'Stale startup/warmup evidence')
        require(all(record[k]==binding[k] for k in ('source','python','port')), 'Wrong candidate identity')
        return dict(schema=2,profile=binding.get('profile','original-runtime'),binding=binding,identity=record,
                    startup_nonce=value['token'],warmup_complete=True,
                    verified_at=datetime.now(timezone.utc).isoformat())

    def attest(self, record):
        value=self.read()
        require(record is not None,'No candidate identity record')
        require(value['phase'] in {'starting','candidate_ready'}, 'No successful candidate to attest')
        binding=self.candidate_binding(record['source'],record['python'])
        require(binding==value['candidate_binding'], 'Candidate changed since preparation')
        with self.exclusive(): receipt=self.ready(record,value,binding)
        ready_path=Path(record['python']).parent.parent/'runtime-ready.json'
        atomic(ready_path,receipt)
        value['runtime_ready_sha256']=digest(ready_path)
        self.save(value,'candidate_ready')

    def activate(self, record):
        value=self.read(); require(value['phase']=='candidate_ready' and record is not None,'Attest before activation')
        binding=self.candidate_binding(record['source'],record['python'])
        require(binding==value['candidate_binding'],'Candidate changed after attestation')
        ready_path=Path(record['python']).parent.parent/'runtime-ready.json'
        require(digest(ready_path)==value['runtime_ready_sha256'],'Runtime evidence changed')
        receipt=json.loads(ready_path.read_text())
        require(receipt.get('identity')==record and receipt.get('binding')==binding and
                receipt.get('startup_nonce')==value['token'] and receipt.get('warmup_complete') is True,
                'Runtime evidence belongs to a different startup')
        with self.exclusive():
            self.ready(record,value,binding)
            atomic(self.c.ACTIVE,dict(source=record['source'],python=record['python'],port=8025,
                                     instance='photo-model',profile=PROFILE,
                                     runtime_ready_sha256=value['runtime_ready_sha256']))
        self.save(value,'activated')

    def start(self, allow_model, seconds, activate=False):
        value=self.read()
        require(allow_model, 'Model start needs explicit --allow-model-start')
        require(value['phase']=='stopped' and not value['start_attempted'], 'Candidate start already attempted or original not stopped')
        binding=value['candidate_binding']
        require(self.candidate_binding(binding['source'],binding['python'])==binding, 'Prepared candidate changed')
        self.no_process(value['original'])
        require(self.record() is None,'Unexpected identity record')
        value['start_attempted']=True; self.save(value,'starting')
        try:
            record=self.c.launch(Path(binding['source']),Path(binding['python']),8025,'photo-model',value['token'])
            value['candidate_record']=record; self.save(value,'starting')
            self.c.wait_ready(record,seconds,strict=True)
            self.attest(record)
            if activate: self.activate(record)
        except BaseException:
            value=self.read(); self.save(value,'candidate_failed'); raise

    def wait_restored(self, record, seconds):
        return self.c.wait_ready(record,seconds,strict=True)

    def rollback(self, allow_model, seconds):
        value=self.read()
        require(not value['rollback_attempted'], 'Rollback already attempted; no retry')
        # Original still running: this is a cancellation, not a restart.
        if not value['start_attempted'] and not value.get('original_stop_attempted') and self.c.live(value['original']):
            with self.exclusive(): self.health(value['original'],ready=True)
            self.save(value,'cancelled'); return
        require(allow_model,'Restoring the old model needs explicit --allow-model-start')
        require(value['phase'] in {'candidate_failed','candidate_ready','activated','candidate_stopped','stopped',
                                   'stopping','stop_failed','candidate_stop_failed'},
                'Rollback cannot race an in-progress startup')
        old=value['original_binding']
        require(self.source_binding(old['source'],old['python'])==old,'Original source/environment changed')
        require(digest(Path(old['python']).parent.parent/'runtime-ready.json')==value['original_ready_sha256'],
                'Original runtime evidence changed')
        if value['start_attempted']: self.cleanup()
        value=self.read(); self.no_process(value['original'])
        # A timed-out normal stop may have completed later. Remove only that exact
        # original receipt after PID absence/port release; never signal it again.
        if self.record()==value['original']:
            self.c.STATE.unlink()
        require(self.record() is None and not self.c.port_open(8025),'Candidate has not stopped')
        value['rollback_attempted']=True; value['token']=uuid.uuid4().hex; self.save(value,'rollback_starting')
        try:
            record=self.c.launch(Path(old['source']),Path(old['python']),8025,'photo-model',value['token'])
            self.wait_restored(record,seconds)
            with self.exclusive():
                receipt=self.ready(record,value,old)
                atomic(self.c.ACTIVE,value['original_active'])
            value['rollback_receipt']=receipt; self.save(value,'rolled_back')
        except BaseException:
            self.save(value,'rollback_failed'); raise

    def resume(self, record):
        value=self.read()
        require(value['phase'] in {'activated','rolled_back','cancelled'}, 'Cannot reopen an unverified service')
        active=json.loads(self.c.ACTIVE.read_text())
        require(record and all(active.get(k)==record[k] for k in ('source','python','port')), 'Active process mismatch')
        with self.exclusive():
            self.health(record,ready=True)
            if value['phase']=='activated':
                binding=self.candidate_binding(record['source'],record['python'])
                require(binding==value['candidate_binding'],'Candidate changed before reopening')
                ready_path=Path(record['python']).parent.parent/'runtime-ready.json'
                require(digest(ready_path)==value['runtime_ready_sha256'] and
                        active.get('runtime_ready_sha256')==value['runtime_ready_sha256'], 'Activation evidence changed')
                receipt=json.loads(ready_path.read_text())
                require(receipt.get('identity')==record and receipt.get('binding')==binding and
                        receipt.get('startup_nonce')==value['token'], 'Activation receipt mismatch')
                self.ready(record,value,binding)
            elif value['phase']=='rolled_back':
                old=value['original_binding']
                require(self.source_binding(old['source'],old['python'])==old and
                        self.c.ACTIVE.read_text()==value['original_active'], 'Restored configuration changed')
                require(value['rollback_receipt']['identity']==record, 'Rollback receipt mismatch')
                self.ready(record,value,old)
            else:
                require(value['original']==record and self.c.ACTIVE.read_text()==value['original_active'],
                        'Original identity/configuration changed')
            # Preserve the full completed transaction before reopening traffic.
            archive=self.directory/'photo-maintenance-history'
            archive.mkdir(mode=0o700,exist_ok=True)
            atomic(archive/(value['token']+'.json'),dict(value,resume_verified=True))
            value['blocked']=False; self.save(value,'complete')
