"""One bounded acceptance run in the NEW environment only; no models/network.

Creates synthetic data in a fresh private directory. Does not migrate datasets,
change services, or assert image hashes match a historical Pillow version.
"""
import sys
import os
from pathlib import Path

TARGET = Path('/mnt/goodagents/blink-runtime/envs/training-py311-rocm64-pillow13-filelock433')
assert Path(sys.executable).parent.parent == TARGET, 'Use the new environment interpreter'
assert sys.flags.isolated and sys.flags.no_site, 'Require -I -S -B'
sys.path.insert(0, str(TARGET / 'lib/python3.11/site-packages'))
os.environ.update(OPENBLAS_NUM_THREADS='1', OMP_NUM_THREADS='1', MKL_NUM_THREADS='1',
                  ARROW_NUM_THREADS='1', HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1')

import importlib.abc
import signal

class NoModels(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split('.')[0] in {'torch', 'torchvision', 'transformers', 'vllm', 'triton', 'accelerate', 'peft'}:
            raise RuntimeError('Model/framework imports forbidden in CPU acceptance')

sys.meta_path.insert(0, NoModels())

def audit(event, args):
    if event in {'socket.connect', 'socket.bind', 'socket.getaddrinfo'}:
        raise RuntimeError('Network forbidden in CPU acceptance')
    if event == 'open' and isinstance(args[0], (str, bytes)):
        name = os.fsdecode(args[0])
        if name == '/dev/kfd' or name.startswith('/dev/dri/'):
            raise RuntimeError('GPU devices forbidden in CPU acceptance')

sys.addaudithook(audit)

import hashlib
import io
import json
import subprocess
import time

def deadline(*_):
    raise TimeoutError('CPU acceptance exceeded 60 seconds; no retry')

signal.signal(signal.SIGALRM, deadline)
signal.alarm(60)
work = TARGET / 'cpu-acceptance-20261206'
work.mkdir(mode=0o700)  # Existing result means STOP, not rerun.
report = {'status': 'running', 'checks': [], 'model_imports': False, 'gpu_probed': False,
          'network_requests': False, 'historical_datasets_modified': False,
          'historical_decoded_hash_equivalence': 'not claimed', 'automatic_retry': False}

def check(name, fn):
    started = time.monotonic()
    detail = fn()
    report['checks'].append({'name': name, 'status': 'passed', 'seconds': round(time.monotonic()-started, 4), 'detail': detail})
    (work / 'result.json').write_text(json.dumps(report, indent=2) + '\n')
    print('PASS', name, flush=True)

try:
    from PIL import Image, ImageOps, UnidentifiedImageError
    from filelock import FileLock, Timeout
    import pyarrow as pa
    import pyarrow.parquet as pq
    pa.set_cpu_count(1)
    pa.set_io_thread_count(1)
    pixels = bytes(v for y in range(256) for x in range(256) for v in (x, y, (x+y)//2))
    original = Image.frombytes('RGB', (256, 256), pixels)
    artifacts = {}

    def codecs():
        results = {}
        for fmt, opts in [('PNG', {}), ('JPEG', {'quality': 95}), ('WEBP', {'lossless': True})]:
            stream = io.BytesIO(); original.save(stream, format=fmt, **opts); data = stream.getvalue()
            with Image.open(io.BytesIO(data)) as image:
                image.verify()
            with Image.open(io.BytesIO(data)) as image:
                image.load(); decoded = image.convert('RGB')
                assert decoded.size == (256, 256)
                if fmt != 'JPEG':
                    assert decoded.tobytes() == pixels
                else:
                    assert sum(abs(a-b) for a,b in zip(decoded.tobytes(), pixels))/len(pixels) < 3
            artifacts[fmt] = data
            results[fmt] = {'source_sha256': hashlib.sha256(data).hexdigest(), 'decoded_sha256': hashlib.sha256(decoded.tobytes()).hexdigest()}
        return results

    check('png_jpeg_webp_decode_rgb', codecs)

    def transforms():
        tiny = Image.frombytes('RGB', (2, 3), bytes(range(18)))
        exif = Image.Exif(); exif[274] = 6
        stream = io.BytesIO(); tiny.save(stream, format='PNG', exif=exif)
        with Image.open(io.BytesIO(stream.getvalue())) as source:
            turned = ImageOps.exif_transpose(source)
            assert turned.size == (3, 2)
            expected = b''.join(bytes(tiny.getpixel((x,y))) for x in range(2) for y in reversed(range(3)))
            assert turned.tobytes() == expected
            assert 274 not in turned.getexif()
        crop = original.crop((32, 48, 96, 112))
        assert crop.getpixel((0,0)) == (32,48,40)
        resized = crop.resize((16,16), Image.Resampling.LANCZOS)
        assert resized.size == (16,16) and resized.mode == 'RGB'
        grey = list(original.convert('L').resize((9,8)).getdata())
        dhash = 0
        for y in range(8):
            for x in range(8):
                dhash = (dhash << 1) | int(grey[y*9+x] > grey[y*9+x+1])
        assert dhash == 0
        return {'exif': 'orientation6_matches_manual_pixel_mapping', 'resize_sha256': hashlib.sha256(resized.tobytes()).hexdigest(), 'dhash': dhash}

    check('exif_crop_resize_training_hash_operations', transforms)

    def invalid_image():
        try:
            Image.open(io.BytesIO(b'not-an-image')).load()
        except UnidentifiedImageError:
            return 'invalid input rejected'
        raise AssertionError('Invalid image accepted')

    check('invalid_image_rejection', invalid_image)

    def parquet():
        schema = pa.schema([('file_name', pa.string()), ('image', pa.struct([('bytes', pa.binary()), ('path', pa.string())])),
                            ('lesion_boxes', pa.struct([(n, pa.list_(pa.int32())) for n in ['xmin','ymin','xmax','ymax']]))])
        rows = [{'file_name':'synthetic.png','image':{'bytes':artifacts['PNG'],'path':None},
                 'lesion_boxes':{'xmin':[33],'ymin':[49],'xmax':[96],'ymax':[112]}}]
        table = pa.Table.from_pylist(rows, schema=schema)
        path = work/'fixture.parquet'; pq.write_table(table,path)
        restored = pa.concat_tables([pa.Table.from_batches([b]) for b in pq.ParquetFile(path).iter_batches(batch_size=1)])
        assert restored.schema == schema and restored.to_pylist() == rows
        with Image.open(io.BytesIO(restored.to_pylist()[0]['image']['bytes'])) as image:
            assert hashlib.sha256(image.convert('RGB').tobytes()).digest() == hashlib.sha256(pixels).digest()
        return 'nested image bytes, labels, schema and decoded digest preserved'

    check('parquet_nested_schema_and_image_bytes', parquet)

    child_prefix = "import sys;sys.path.insert(0," + repr(str(TARGET/'lib/python3.11/site-packages')) + ");from filelock import FileLock,Timeout\n"
    child_env = {'PATH':'/usr/bin:/bin','LANG':'C.UTF-8','PYTHONDONTWRITEBYTECODE':'1'}
    lock_path = work/'contention.lock'

    def lock_contention():
        lock = FileLock(str(lock_path), timeout=0.3, mode=0o600)
        with lock:
            with lock:
                assert lock.is_locked
            assert lock.is_locked
            code = child_prefix + 'try:\n with FileLock('+repr(str(lock_path))+',timeout=0.2,mode=0o600):sys.exit(9)\nexcept Timeout:sys.exit(0)\n'
            result = subprocess.run([sys.executable,'-I','-S','-B','-c',code],env=child_env,capture_output=True,text=True,timeout=8)
            assert result.returncode == 0, 'Competing process did not receive Timeout: '+result.stderr[:400]
        assert not lock.is_locked
        return {'reentrant':True,'competing_process_timed_out':True,'filesystem':'school NFS'}

    check('nfs_filelock_reentry_and_cross_process_timeout', lock_contention)

    def lock_release():
        class Expected(Exception): pass
        try:
            with FileLock(str(lock_path), timeout=0.3, mode=0o600):
                raise Expected()
        except Expected: pass
        code = child_prefix + 'with FileLock('+repr(str(lock_path))+',timeout=0.3,mode=0o600):pass\n'
        result = subprocess.run([sys.executable,'-I','-S','-B','-c',code],env=child_env,capture_output=True,text=True,timeout=8)
        assert result.returncode == 0, result.stderr[:400]
        return 'another process acquires after exception cleanup'

    check('nfs_filelock_exception_release', lock_release)

    def symlink():
        sentinel = work/'sentinel.txt'; sentinel.write_bytes(b'leave this content unchanged')
        link = work/'symlink.lock'; link.symlink_to(sentinel)
        before = sentinel.read_bytes()
        rejected = False
        try:
            with FileLock(str(link), timeout=0.2, mode=0o600): pass
        except (OSError, Timeout): rejected = True
        assert rejected, 'Symlink lock was not rejected'
        assert sentinel.read_bytes() == before
        return 'symlink rejected and destination bytes unchanged'

    check('nfs_filelock_symlink_rejection', symlink)
    report['status'] = 'passed_cpu_acceptance_not_training_validated'
except BaseException as exc:
    report.update(status='failed_no_retry', error_type=type(exc).__name__, error=str(exc)[:700])
    raise
finally:
    signal.alarm(0)
    (work/'result.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2),flush=True)
