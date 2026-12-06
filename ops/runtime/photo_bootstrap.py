"""One-time legacy adoption inside the existing photo lifecycle/controller lock.

Ingress receipts are operator attestations, NOT proof that this program has
changed a firewall/SSH forward. No API, process or GPU work occurs on import.
"""
import hashlib
import io
import json
from pathlib import Path
import stat
import time
import tokenize
import uuid
from datetime import datetime, timezone
from photo_lifecycle import Lifecycle, SOURCE_FILES, atomic, digest, require

MODE='bootstrap_legacy'
LEGACY_SERVICE_TOKENS='a433785447aa2184627fbe11a3e80acc1860bf2129b1d323cef349c76e6f74ae'
EVIDENCE_MAX_AGE=900


def token_digest(path):
    ignored={tokenize.ENCODING,tokenize.COMMENT,tokenize.NL,tokenize.NEWLINE,tokenize.ENDMARKER}
    tokens=[(tokenize.tok_name[t.type],t.string) for t in tokenize.tokenize(io.BytesIO(Path(path).read_bytes()).readline)
            if t.type not in ignored]
    return hashlib.sha256(json.dumps(tokens,separators=(',',':')).encode()).hexdigest()


def ingress_evidence(control,path,original):
    path=Path(path)
    require(path.is_absolute() and path.resolve().is_relative_to(control.ROOT) and not path.is_symlink(),
            'Ingress evidence must be a persistent regular file, not a symlink')
    info=path.stat()
    require(stat.S_ISREG(info.st_mode) and not info.st_mode & 0o077 and info.st_size<=65536,
            'Ingress evidence must be private and bounded')
    value=json.loads(path.read_text())
    require(isinstance(value,dict) and value.get('schema')==1 and value.get('scope')=='photo:8025',
            'Invalid ingress evidence schema/scope')
    require(value.get('host')==control.host_identity() and value.get('original_identity')==original,
            'Ingress evidence belongs to another host/process')
    require(all(value.get(k) is True for k in ('blocked','all_callers_accounted_for','direct_callers_paused','auto_recovery_paused')),
            'All photo ingress, direct callers and recovery must remain paused')
    identifier=value.get('maintenance_id')
    require(isinstance(identifier,str) and len(identifier)==32 and all(c in '0123456789abcdef' for c in identifier),
            'Invalid maintenance identifier')
    require(isinstance(value.get('verified_by'),str) and bool(value['verified_by'].strip()),'Operator attribution required')
    try:
        timestamp=datetime.fromisoformat(value['verified_at'])
        require(timestamp.tzinfo is not None,'Evidence time needs a timezone')
        age=(datetime.now(timezone.utc)-timestamp).total_seconds()
    except (KeyError,TypeError,ValueError):raise SystemExit('Invalid ingress evidence time')
    require(-5<=age<=EVIDENCE_MAX_AGE,'Ingress evidence expired; recheck the barrier before refreshing it')
    routes=value.get('routes')
    require(isinstance(routes,list) and 0<len(routes)<=128,'Photo route inventory required')
    inventory=[]
    for route in routes:
        require(isinstance(route,dict) and isinstance(route.get('id'),str) and bool(route['id'].strip()) and
                route.get('kind') in {'proxy','ssh-forward','local-client','admin-barrier'} and
                route.get('blocked') is True and isinstance(route.get('evidence_ref'),str) and bool(route['evidence_ref'].strip()),
                'Every photo route needs blocked evidence')
        inventory.append((route['id'],route['kind']))
    require(len({r[0] for r in inventory})==len(inventory),'Duplicate ingress route identifiers')
    scope=dict(maintenance_id=identifier,host=value['host'],original_identity=original,routes=sorted(inventory))
    scope_sha=hashlib.sha256(json.dumps(scope,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    return dict(path=str(path),maintenance_id=identifier,scope_sha256=scope_sha,sha256=digest(path),
                verified_at=value['verified_at'],verified_by=value['verified_by'])


class BootstrapLifecycle(Lifecycle):
    def __init__(self,control,original=None):
        super().__init__(control)
        if original is None:
            value=json.loads(self.path.read_text())
            require(value.get('mode')==MODE,'Not a legacy bootstrap transaction')
            original=value['original']
        self.original=original

    def read(self):
        value=super().read()
        require(value.get('mode')==MODE and value['original']==self.original,'Wrong bootstrap transaction')
        proof=ingress_evidence(self.c,value['ingress']['path'],self.original)
        require(proof['scope_sha256']==value['ingress']['scope_sha256'],'Ingress inventory/transaction changed')
        # Keep the latest attestation with every subsequent saved transition.
        value['ingress']=proof
        return value

    def legacy(self,record):
        return record is not None and all(record.get(k)==self.original[k] for k in ('source','python','port'))

    def source_binding(self,source,python):
        if str(source)==self.original['source'] and str(python)==self.original['python']:
            require(token_digest(Path(source)/'photo_service.py')==LEGACY_SERVICE_TOKENS,
                    'Legacy source is not the reviewed single-warm service')
            binding=super().source_binding(source,python,tuple(n for n in SOURCE_FILES if n!='photo_admission.py'))
            binding.update(control_protocol=1,profile='legacy-single-warm')
            return binding
        return super().source_binding(source,python)

    def health(self,record,ready=False):
        if not self.legacy(record):return super().health(record,ready)
        self.read()  # The old service cannot enforce the file admission gate.
        require(self.c.photo_identity(record) and self.c.live(record) and self.c.owns_loopback(record),
                'Legacy process/listener identity differs')
        payload=self.c.health(record['port'])
        require(isinstance(payload,dict) and payload.get('control_protocol') in (None,1) and
                payload.get('ready') is True and payload.get('failed') is False and
                payload.get('warmup_complete') is True and payload.get('busy') is False,
                'Legacy service is not ready, idle and successfully warmed')
        require(self.c.photo_connections_quiet(),'Photo connections are not drained')
        return payload

    def bootstrap(self,record,evidence,seconds):
        require(record and record==self.original and self.c.photo_identity(record) and self.c.live(record),
                'Bootstrap requires the exact managed original')
        proof=ingress_evidence(self.c,evidence,record)
        if self.path.exists():
            previous=json.loads(self.path.read_text())
            require(previous.get('schema')==1,'Invalid existing maintenance state')
            if previous.get('blocked') is True:
                value=self.read()
                require(value['phase'] in {'draining','drained'} and value['ingress']['path']==str(evidence),
                        'Bootstrap transaction already advanced; do not repeat it')
            else:
                require(previous.get('blocked') is False and previous.get('phase')=='complete',
                        'Unknown maintenance state')
                value=None
        else:value=None
        if value is None:
            raw=self.c.ACTIVE.read_text();active=json.loads(raw)
            require(active.get('instance')=='photo-model' and active.get('profile')=='secure-rocm71' and
                    all(active.get(k)==record[k] for k in ('source','python','port')),'Legacy active configuration differs')
            binding=self.source_binding(record['source'],record['python'])
            ready_path=Path(record['python']).parent.parent/'runtime-ready.json'
            metadata=json.loads(ready_path.read_text())
            require(metadata.get('profile')==active['profile'] and
                    isinstance(active.get('native_lock_sha256'),str) and len(active['native_lock_sha256'])==64 and
                    metadata.get('native_lock_sha256')==active['native_lock_sha256'],'Legacy runtime evidence differs')
            value=dict(schema=1,mode=MODE,blocked=True,token=uuid.uuid4().hex,original=record,
                       original_active=raw,original_binding=binding,original_ready_sha256=digest(ready_path),
                       start_attempted=False,rollback_attempted=False,original_stop_attempted=False,
                       ingress=proof,external_release_required=True)
            self.save(value,'draining')
        deadline=time.monotonic()+seconds
        while True:
            self.read()  # Expired/wrong barrier is fatal, never wait around it.
            try:
                with self.exclusive():self.health(record,ready=True)
                self.save(self.read(),'drained');return
            except SystemExit:
                if time.monotonic()>=deadline:raise SystemExit('Legacy drain incomplete; external maintenance must stay closed')
                time.sleep(.5)

    def prepare(self,source,python):
        require(Path(source).resolve()!=Path(self.original['source']).resolve(),
                'Bootstrap requires a separate source version; never overwrite legacy files')
        return super().prepare(source,python)

    def wait_restored(self,record,seconds):
        if not self.legacy(record):return super().wait_restored(record,seconds)
        deadline=time.monotonic()+seconds
        while time.monotonic()<deadline:
            self.read()
            require(self.c.live(record),'Legacy rollback process exited or changed identity')
            payload=self.c.health(record['port'])
            require(not isinstance(payload,dict) or payload.get('failed') is not True,'Legacy rollback warmup failed')
            if (isinstance(payload,dict) and payload.get('control_protocol') in (None,1) and
                    payload.get('ready') is True and payload.get('failed') is False and
                    payload.get('warmup_complete') is True and payload.get('busy') is False and
                    self.c.owns_loopback(record) and self.c.photo_connections_quiet()):return payload
            time.sleep(1)
        raise SystemExit('Legacy rollback readiness timeout; no retry')

    def ready(self,record,value,binding):
        if not self.legacy(record):return super().ready(record,value,binding)
        payload=self.health(record,ready=True)
        require(record.get('startup_nonce')==value['token'] and record!=self.original and
                all(record[k]==binding[k] for k in ('source','python','port')),'Wrong legacy rollback launch record')
        return dict(schema=2,kind='legacy-rollback',profile='legacy-single-warm',binding=binding,
                    identity=record,controller_attempt_id=value['token'],health_nonce_verified=False,
                    admission_protocol=1,warmup_complete=True,
                    health={k:payload[k] for k in ('ready','failed','warmup_complete','busy')},
                    verified_at=datetime.now(timezone.utc).isoformat())
