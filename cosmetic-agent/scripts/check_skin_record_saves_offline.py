"""Bounded in-process HTTP tests: no sockets, credentials, subprocesses or models.

ASGI TestClient worker threads are allowed; no application lifespan/server is loaded.
"""
import importlib.abc
import os
from pathlib import Path
import runpy
import signal
import socket
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.dont_write_bytecode = True
os.environ.clear()
os.environ.update(PYTHON_DOTENV_DISABLED="1", INFERENCE_MODE="offline", OTEL_TRACING_ENABLED="0")
violations = []

def forbidden(*_args, **_kwargs):
    violations.append("external access")
    raise AssertionError("Offline skin save check attempted external access")

class DenyExternalSDKs(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split(".")[0] in {
            "torch", "tensorflow", "transformers", "sentence_transformers", "vllm",
            "neo4j", "psycopg", "psycopg_pool", "openai",
        }:
            forbidden()

def audit(event, args):
    if event in {"socket.connect", "socket.bind", "socket.getaddrinfo", "subprocess.Popen",
                 "os.system", "os.posix_spawn", "os.fork"}:
        forbidden()
    if event == "open" and isinstance(args[0], (str, bytes)):
        name = Path(os.fsdecode(args[0])).name
        if name == ".env" or name.startswith(".env."):
            forbidden()

sys.addaudithook(audit)
sys.meta_path.insert(0, DenyExternalSDKs())
socket.has_ipv6 = False
socket.create_connection = forbidden
socket.socket.connect = forbidden
socket.socket.connect_ex = forbidden
signal.signal(signal.SIGALRM, lambda *_: (_ for _ in ()).throw(TimeoutError("30s offline deadline")))
signal.alarm(30)
path = ROOT / "tests/test_skin_record_idempotency_offline.py"
sys.argv = [str(path), *sys.argv[1:]]
try:
    runpy.run_path(str(path), run_name="__main__")
finally:
    if violations:
        raise RuntimeError("Offline guard blocked external access")
