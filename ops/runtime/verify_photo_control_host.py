#!/usr/bin/python3
"""Explicit, bounded control-host checks; never contact or signal a service.

Default: metadata only. --probe-self-pidfd opens this check process and sends
signal 0 (permission check, no delivered signal). --probe-nfs uses new private
temporary files, never the canonical controller/admission locks. Stdlib only.
"""
import argparse
import errno
import fcntl
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile

ROOT = Path('/mnt/goodagents')
EXPECTED_NFS = '192.168.57.211:/AMD_vol/pvc-fa442967-d832-4eaa-a341-8d46317d8c11'
PHOTO_PYTHON = ROOT/'blink-runtime/envs/qwen3-vl-photo-secure-t213-r71-filelock433/bin/python'
CHILD = '''import errno,fcntl,json,os,sys
fd=os.open(sys.argv[1],os.O_RDWR|os.O_NOFOLLOW)
try:
 try:
  fcntl.flock(fd,(fcntl.LOCK_SH if sys.argv[2]=='shared' else fcntl.LOCK_EX)|fcntl.LOCK_NB)
  result='acquired'
 except OSError as e:
  if e.errno not in (errno.EAGAIN,errno.EACCES):raise
  result='blocked'
 print(json.dumps({'result':result,'pid':os.getpid(),'inode':os.fstat(fd).st_ino}))
finally:os.close(fd)
'''


def pidfd_self_check():
    if not callable(getattr(os,'pidfd_open',None)) or not callable(getattr(signal,'pidfd_send_signal',None)):
        return {'status':'blocked','reason':'python_missing_native_pidfd','needs_admin':False}
    descriptor = None
    try:
        descriptor = os.pidfd_open(os.getpid(),0)
        signal.pidfd_send_signal(descriptor,0,None,0)
        return {'status':'passed','scope':'this diagnostic process only; signal 0'}
    except OSError as error:
        reason = 'permission_or_policy' if error.errno in (errno.EPERM,errno.EACCES) else 'kernel_or_runtime'
        return {'status':'blocked','reason':reason,'errno':error.errno,'needs_admin_review':True}
    finally:
        if descriptor is not None:os.close(descriptor)


def mount_info(directory):
    raw = subprocess.check_output(['findmnt','-J','-T',str(directory)],text=True,timeout=3)
    value = json.loads(raw)['filesystems'][0]
    options = value.get('options','').split(',')
    if (value.get('target')!=str(ROOT) or value.get('source')!=EXPECTED_NFS or
            value.get('fstype') not in ('nfs','nfs4') or 'rw' not in options):
        raise ValueError('Expected writable school NFS mount required')
    if any(item in options for item in ('nolock','local_lock=all','local_lock=flock')):
        raise ValueError('Mount makes flock local-only or disables remote locking; admin review required')
    return {k:value.get(k) for k in ('target','source','fstype','options')}


def contender(path,mode,python):
    result = subprocess.run([str(python),'-I','-B','-c',CHILD,str(path),mode],
                            text=True,capture_output=True,timeout=3,check=True,close_fds=True)
    value = json.loads(result.stdout)
    if value.get('pid')==os.getpid() or value.get('inode')!=path.stat().st_ino:
        raise ValueError('Contender did not independently open the same inode')
    return value['result']


def lock_probe(parent,shared,python=PHOTO_PYTHON):
    parent = Path(parent)
    if parent not in (ROOT/'outputs/runtime',ROOT/'outputs/runtime/pids') or parent.resolve()!=parent:
        raise ValueError('Only existing canonical parent directories are eligible')
    mount = mount_info(parent)
    if not python.is_file() or not python.resolve().is_relative_to(ROOT):
        raise ValueError('Reviewed candidate Python missing from persistent storage')
    results = {}
    # Cleanup removes only this newly-created directory and its own one file.
    with tempfile.TemporaryDirectory(prefix='.photo-lock-probe-',dir=parent) as temporary:
        path = Path(temporary)/'probe.lock'
        fd = os.open(path,os.O_CREAT|os.O_EXCL|os.O_RDWR|os.O_NOFOLLOW,0o600)
        try:
            info = os.fstat(fd)
            if shared:
                fcntl.flock(fd,fcntl.LOCK_SH|fcntl.LOCK_NB)
                results['shared_allows_shared'] = contender(path,'shared',python)=='acquired'
                results['shared_blocks_exclusive'] = contender(path,'exclusive',python)=='blocked'
                fcntl.flock(fd,fcntl.LOCK_UN)
            fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
            results['exclusive_blocks_exclusive'] = contender(path,'exclusive',python)=='blocked'
            if shared:results['exclusive_blocks_shared'] = contender(path,'shared',python)=='blocked'
        finally:
            os.close(fd)
        results['close_releases_lock'] = contender(path,'exclusive',python)=='acquired'
        if not all(results.values()):raise ValueError('NFS lock semantics failed: '+json.dumps(results))
        record = {'parent':str(parent),'mount':mount,'mapped_file_uid':info.st_uid,
                  'caller_uid':os.geteuid(),'mode':oct(info.st_mode&0o777),'checks':results,
                  'scope':'independent processes on this NFS client; not cross-host validation'}
    record['temporary_files_removed'] = not Path(temporary).exists()
    if not record['temporary_files_removed']:raise ValueError('Temporary probe cleanup incomplete')
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--probe-self-pidfd',action='store_true')
    parser.add_argument('--probe-nfs',action='store_true')
    args = parser.parse_args()
    result = {'python':sys.executable,'version':sys.version.split()[0],
              'pidfd_open':callable(getattr(os,'pidfd_open',None)),
              'pidfd_send_signal':callable(getattr(signal,'pidfd_send_signal',None)),
              'status':'metadata_only','service_operations':False}
    try:
        if args.probe_self_pidfd:
            result['pidfd_self'] = pidfd_self_check()
            if result['pidfd_self']['status']!='passed':raise ValueError('Native pidfd check blocked; no fallback')
        if args.probe_nfs:
            result['nfs'] = [lock_probe(ROOT/'outputs/runtime',True),lock_probe(ROOT/'outputs/runtime/pids',False)]
        if args.probe_self_pidfd or args.probe_nfs:result['status']='passed'
    except (OSError,ValueError,subprocess.SubprocessError) as error:
        result.update(status='blocked',error_type=type(error).__name__,error=str(error)[:400])
    print(json.dumps(result,indent=2))
    return 0 if result['status']!='blocked' else 1


if __name__=='__main__':raise SystemExit(main())
