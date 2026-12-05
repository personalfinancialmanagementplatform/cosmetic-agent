"""Run bounded delivery checks without .env, sockets, processes or model loading.

Use Python 3.12 with requirements-full.lock installed. This imports the real
runtime but does not start FastAPI's lifespan, servers, workers or adapters.
"""

import importlib.abc
import os
import platform
from pathlib import Path
import runpy
import signal
import socket
import sys
import threading
import traceback

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.dont_write_bytecode = True
# Do not inherit developer credentials, exporter settings or connection URLs.
os.environ.clear()
os.environ.update(
    APP_ENV="development",
    PYTHON_DOTENV_DISABLED="1",
    PYTEST_DISABLE_PLUGIN_AUTOLOAD="1",
    INFERENCE_MODE="offline",
    OTEL_TRACING_ENABLED="0",
    ZEP_SYNC_OUTBOX_ENABLED="0",
    OPENAI_API_KEY="offline-placeholder",
)
# SDK User-Agent construction must not spawn platform probing subprocesses.
platform.platform = lambda *args, **kwargs: "offline-test"
violations = []


def forbidden(*args, **kwargs):
    callers = " > ".join(frame.name for frame in traceback.extract_stack(limit=7)[:-1])
    violations.append("external access or startup: " + callers)
    raise AssertionError("Offline check attempted external access or service startup")


class DenyModels(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split(".")[0] in {
            "torch",
            "tensorflow",
            "transformers",
            "sentence_transformers",
            "vllm",
        }:
            violations.append("model import")
            raise AssertionError("Offline check attempted model import: " + fullname)


def audit(event, args):
    if event in {
        "socket.connect",
        "socket.bind",
        "socket.getaddrinfo",
        "subprocess.Popen",
        "os.system",
        "os.posix_spawn",
        "os.fork",
    }:
        forbidden()
    if event == "open" and isinstance(args[0], (str, bytes)):
        name = Path(os.fsdecode(args[0])).name
        if name == ".env" or name.startswith(".env."):
            violations.append("environment file access")
            raise AssertionError("Offline check attempted environment file access")


sys.addaudithook(audit)
sys.meta_path.insert(0, DenyModels())
socket.socket.connect = forbidden
socket.socket.connect_ex = forbidden
socket.create_connection = forbidden
socket.getaddrinfo = forbidden
# urllib3 otherwise probes IPv6 by binding a temporary local socket on import.
socket.has_ipv6 = False
threading.Thread.start = forbidden
signal.signal(
    signal.SIGALRM,
    lambda *_: (_ for _ in ()).throw(TimeoutError("30s offline deadline")),
)
signal.alarm(30)

SUITES = {
    "runtime": "test_turn_runtime_offline.py",
    "snapshot": "test_skin_context_turn_offline.py",
    "pool-cleanup": "test_postgres_connection_cleanup_offline.py",
    "pool-deadlines": "test_postgres_deadlines_offline.py",
}
if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in SUITES:
        raise SystemExit("Choose one suite: " + ", ".join(SUITES))
    path = ROOT / "tests" / SUITES[sys.argv[1]]
    sys.argv = [str(path), *sys.argv[2:]]
    try:
        runpy.run_path(str(path), run_name="__main__")
    finally:
        if violations:
            raise RuntimeError(
                "Offline guard blocked: " + ", ".join(sorted(set(violations)))
            )
