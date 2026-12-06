#!/usr/bin/python3
"""Control the isolated, private MI300X photo service without touching text APIs."""
from __future__ import annotations
import argparse,fcntl,json,os,re,signal,socket,subprocess,time,urllib.error,urllib.request
from pathlib import Path
from types import SimpleNamespace
from photo_lifecycle import Lifecycle, atomic
from photo_bootstrap import BootstrapLifecycle, MODE as BOOTSTRAP_MODE

ROOT=Path('/mnt/goodagents')
EXPECTED_NFS='192.168.57.211:/AMD_vol/pvc-fa442967-d832-4eaa-a341-8d46317d8c11'
STATE=ROOT/'outputs/runtime/pids/photo-model.identity.json'
ACTIVE=ROOT/'outputs/runtime/photo-model.active.json'
DEFAULT_SOURCE=ROOT/'blink-runtime/src/qwen-photo-serving-20261116-secure-v2'
DEFAULT_PYTHON=ROOT/'blink-runtime/envs/qwen3-vl-photo-secure-t213-r71/bin/python'


def require_controller_runtime():
    # The controller is stdlib-only. Its interpreter is independent of the
    # candidate model interpreter selected by prepare --python.
    if not callable(getattr(os,'pidfd_open',None)) or not callable(getattr(signal,'pidfd_send_signal',None)):
        raise SystemExit('Controller Python lacks native pidfd APIs; use the verified /usr/bin/python3. '
                         'No state changes or numeric PID signal fallback are permitted.')


def photo_identity(record):
    try:
        source=Path(record['source']);py=Path(record['python'])
        return (source.is_absolute() and py.is_absolute() and source.resolve().is_relative_to(ROOT)
                and py.resolve().is_relative_to(ROOT)
                and record['command']==[str(py),'-u',str(source/'photo_service.py')])
    except (OSError,KeyError,ValueError,TypeError):return False


def wait_ready(record,seconds,strict=False):
    deadline=time.monotonic()+seconds
    while time.monotonic()<deadline:
        if not live(record):raise SystemExit('Photo process exited or changed identity')
        payload=health(record['port'])
        if payload and payload.get('failed') is True:
            raise SystemExit('Photo model failed to load; inspect its managed log')
        if strict:
            if payload and payload.get('control_protocol')!=2:
                raise SystemExit('Candidate does not support maintenance protocol 2')
            if payload and payload.get('startup_nonce')!=record['startup_nonce']:
                raise SystemExit('Readiness belongs to another startup')
            if (payload and payload.get('model_ready') is True and payload.get('failed') is False
                    and payload.get('warmup_complete') is True and payload.get('busy') is False
                    and payload.get('maintenance') is True and owns_loopback(record)):
                return payload
        elif payload and payload.get('ready') is True:
            return payload
        time.sleep(1)
    raise SystemExit('Photo readiness timeout; no retry or automatic rollback')


def live(record):
    try:
        pid=int(record['pid']);proc=Path('/proc')/str(pid)
        ticks=(proc/'stat').read_text().rsplit(')',1)[1].split()[19]
        command=(proc/'cmdline').read_bytes().rstrip(b'\0').split(b'\0')
        return ticks==str(record['start_ticks']) and command==[value.encode() for value in record['command']]
    except (OSError,KeyError,ValueError,TypeError,IndexError):return False


def health(port):
    try:
        with urllib.request.urlopen('http://127.0.0.1:'+str(port)+'/health',timeout=2) as response:return json.load(response)
    except (OSError,ValueError,urllib.error.HTTPError):return None


def port_open(port):
    with socket.socket() as probe:
        probe.settimeout(.5)
        return probe.connect_ex(('127.0.0.1',port))==0


def owns_loopback(record):
    rows=[]
    for line in subprocess.check_output(['ss','-H','-ltnp',f'sport = :{record["port"]}'],text=True,timeout=5).splitlines():
        fields=line.split()
        if len(fields)<4:return False
        rows.append((fields[3],sorted({int(value) for value in re.findall(r'pid=(\d+)',line)})))
    return rows==[('127.0.0.1:'+str(record['port']),[record['pid']])]


def stop(record,state):
    if not live(record):raise SystemExit('Process identity differs; refusing to signal an unknown process')
    require_controller_runtime()
    descriptor=os.pidfd_open(record['pid'],0)
    try:
        if not live(record):raise SystemExit('Photo PID identity changed after pidfd acquisition')
        if not owns_loopback(record):raise SystemExit('Photo loopback listener owner differs; refusing to signal')
        current=health(record['port'])
        if not isinstance(current,dict) or current.get('busy') is not False:
            raise SystemExit('Cannot confirm photo inference is idle; retry after it completes')
        signal.pidfd_send_signal(descriptor,signal.SIGTERM,None,0)
    finally:os.close(descriptor)
    for _ in range(50):
        if not live(record) and not port_open(record['port']):break
        time.sleep(.1)
    if live(record):raise SystemExit('Photo process did not stop; no forced kill sent')
    if port_open(record['port']):raise SystemExit('Photo process stopped but its port remains occupied; no other process was signalled')
    state.unlink();print('PHOTO_STOPPED')


def launch(source,py,port,instance,nonce):
    """Private primitive: lifecycle persists the attempt before invoking this once."""
    source=source.resolve()
    if not source.is_relative_to(ROOT) or not py.resolve().is_relative_to(ROOT):raise SystemExit('Photo source and Python must be persistent')
    if not (source/'photo_service.py').is_file() or not py.is_file():raise SystemExit('Photo source/Python missing')
    if port_open(port):raise SystemExit('Photo port occupied; refusing to take over an unknown service')
    log=ROOT/'outputs/runtime/logs'/(instance+'.log');log.parent.mkdir(parents=True,exist_ok=True)
    env=dict(os.environ,PHOTO_MODEL_PATH=str(ROOT/'models/qwen3-vl-4b-instruct'),PHOTO_ADAPTER_PATH='',
             PHOTO_MODEL_BIND_HOST='127.0.0.1',PHOTO_MODEL_PORT=str(port),HF_HOME=str(ROOT/'hf-cache'),
             HF_HUB_OFFLINE='1',PHOTO_STARTUP_NONCE=nonce,
             PHOTO_PUBLIC_SAMPLE_PATH=str(source/'data/public_acne_ccby4.jpg'),OMP_NUM_THREADS='4',MKL_NUM_THREADS='4',OPENBLAS_NUM_THREADS='4',TOKENIZERS_PARALLELISM='false')
    for name in ('PYTHONPATH','PYTHONHOME','LD_PRELOAD'):env.pop(name,None)
    env['PYTHONNOUSERSITE']='1'
    # Do not inherit the text engine's different Torch library directory.
    library=subprocess.check_output([str(py),'-c','import pathlib,importlib.util; print(pathlib.Path(importlib.util.find_spec("torch").origin).parent/"lib")'],text=True,env=env,timeout=30).strip()
    env['LD_LIBRARY_PATH']=library+':/opt/rocm/lib:/opt/rocm/lib64'
    subprocess.run([str(py),'-c','import torch; assert torch.version.hip and torch.cuda.is_available() and "MI300X" in torch.cuda.get_device_name(0)'],check=True,env=env,timeout=180)
    command=[str(py),'-u',str(source/'photo_service.py')]
    with log.open('ab',buffering=0) as output:process=subprocess.Popen(command,cwd=source,env=env,stdout=output,stderr=subprocess.STDOUT,start_new_session=True)
    ticks=(Path('/proc')/str(process.pid)/'stat').read_text().rsplit(')',1)[1].split()[19]
    record=dict(pid=process.pid,start_ticks=ticks,command=command,source=str(source),python=str(py),port=port,log=str(log),adapter=None,startup_nonce=nonce)
    atomic(STATE,record)
    return record


def host_identity():
    return dict(hostname=socket.gethostname(),boot_id=Path('/proc/sys/kernel/random/boot_id').read_text().strip(),
                pid_namespace=os.stat('/proc/self/ns/pid').st_ino)


def photo_connections_quiet():
    # The external barrier must already block new callers. Listener ownership
    # is checked separately. Reject pending/half-closed sessions as well.
    rows=subprocess.check_output(['ss','-H','-tan','( sport = :8025 or dport = :8025 )'],text=True,timeout=5)
    return all(line.split()[0] in {'LISTEN','TIME-WAIT'} for line in rows.splitlines() if line.strip())


def main():
    parser=argparse.ArgumentParser(description='Explicit photo maintenance; start/rollback may load the GPU model.')
    parser.add_argument('action',choices=('status','bootstrap','drain','prepare','stop','start','attest',
                                         'activate','cleanup-failed','rollback','resume'))
    parser.add_argument('--ingress-evidence',type=Path,help='Fresh private operator attestation; bootstrap only')
    parser.add_argument('--source',type=Path)
    parser.add_argument('--python',type=Path)
    parser.add_argument('--port',type=int,default=8025)
    parser.add_argument('--wait',type=int,default=180)
    parser.add_argument('--instance',default='photo-model')
    parser.add_argument('--activate',action='store_true')
    parser.add_argument('--allow-model-start',action='store_true',
                        help='Explicitly permit one GPU probe/model load/warmup; never enables retry')
    args=parser.parse_args()
    if args.instance!='photo-model':raise SystemExit('Invalid managed photo instance name; canonical service only')
    if args.port!=8025:raise SystemExit('Only the canonical loopback port 8025 is supported')
    if not 1<=args.wait<=180:raise SystemExit('Wait must be between 1 and 180 seconds')
    if args.activate and args.action!='start':raise SystemExit('--activate applies only to start')
    if args.allow_model_start and args.action not in {'start','rollback'}:
        raise SystemExit('--allow-model-start applies only to start/rollback')
    if args.action=='prepare' and (not args.source or not args.python):
        raise SystemExit('Prepare requires explicit --source and --python')
    if args.action!='prepare' and (args.source or args.python):
        raise SystemExit('Bind candidate paths using prepare before stopping the original')
    if (args.action=='bootstrap') != (args.ingress_evidence is not None):
        raise SystemExit('Only bootstrap requires --ingress-evidence')
    # Fail before creating directories/locks or entering a maintenance
    # transaction, rather than discovering an unusable interpreter after drain.
    if args.action!='status':require_controller_runtime()
    mount=json.loads(subprocess.check_output(['findmnt','-J','-T',str(ROOT)],text=True,timeout=5))['filesystems'][0]
    if (mount['target']!=str(ROOT) or mount['fstype'] not in {'nfs','nfs4'}
            or mount.get('source')!=EXPECTED_NFS or 'rw' not in mount.get('options','').split(',')):
        raise SystemExit('Expected writable school NFS mount missing; refusing control operations')
    STATE.parent.mkdir(parents=True,exist_ok=True)
    # Keep the existing controller lock: all receipt, active-pointer and lifecycle
    # mutations serialize here. Do not call the low-level launch/stop externally.
    with STATE.with_suffix('.lock').open('a') as lock:
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:raise SystemExit('Another photo control operation is active')
        record=json.loads(STATE.read_text()) if STATE.exists() else None
        if record and not photo_identity(record):raise SystemExit('Managed identity is not an isolated photo service')
        context=SimpleNamespace(**globals())
        transaction=ROOT/'outputs/runtime/photo-model.maintenance.json'
        previous=json.loads(transaction.read_text()) if transaction.exists() else {}
        if args.action=='bootstrap':flow=BootstrapLifecycle(context,record)
        elif previous.get('blocked') is True and previous.get('mode')==BOOTSTRAP_MODE:
            flow=BootstrapLifecycle(context)
        else:flow=Lifecycle(context)
        if args.action=='status':
            running=bool(record and live(record))
            print(json.dumps({'running':running,'health':health(record['port']) if running else None,
                              'identity':record,'scope':'Private photo model; no clinical quality claim'}))
        elif args.action=='bootstrap':flow.bootstrap(record,args.ingress_evidence,args.wait)
        elif args.action=='drain':flow.begin(record,args.wait)
        elif args.action=='prepare':flow.prepare(args.source,args.python)
        elif args.action=='stop':flow.stop(record)
        elif args.action=='start':
            # Preserve the harmless existing-service check, but never launch or
            # activate via the former legacy runtime-ready shortcut.
            if record and live(record) and not flow.path.exists() and not args.activate:
                print(json.dumps({'running':True,'health':wait_ready(record,args.wait),'pid':record['pid']}))
            else:flow.start(args.allow_model_start,args.wait,args.activate)
        elif args.action=='attest':flow.attest(record)
        elif args.action=='activate':flow.activate(record)
        elif args.action=='cleanup-failed':flow.cleanup()
        elif args.action=='rollback':flow.rollback(args.allow_model_start,args.wait)
        elif args.action=='resume':
            flow.resume(record)
            if isinstance(flow,BootstrapLifecycle):print('Photo verified; restore only the externally paused photo routes after review')


if __name__=='__main__':main()
