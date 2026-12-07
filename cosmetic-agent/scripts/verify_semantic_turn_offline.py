import sys, os, socket, signal, importlib.abc, ast, subprocess, ssl, asyncio
from pathlib import Path

root = Path(__file__).resolve().parents[1]
os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
os.environ["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"
sys.dont_write_bytecode = True
signal.signal(
    signal.SIGALRM, lambda *a: (_ for _ in ()).throw(TimeoutError("30s offline bound"))
)
signal.alarm(30)


def blocked(*a, **k):
    raise AssertionError("External access forbidden in offline verification")


socket.socket = blocked
socket.create_connection = blocked
socket.getaddrinfo = blocked


class Block(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split(".")[0] in {
            "torch",
            "transformers",
            "vllm",
            "neo4j",
            "redis",
            "psycopg",
            "psycopg2",
            "openai",
            "zep_cloud",
            "requests",
            "httpx",
            "dotenv",
        }:
            raise AssertionError("Forbidden import: " + fullname)


sys.meta_path.insert(0, Block())
sys.path.insert(0, str(root))
sys.path.insert(0, str(root / "tests"))
import unittest

suite = unittest.defaultTestLoader.loadTestsFromNames(
    sys.argv[1:] or ["test_semantic_turn_offline", "test_direct_gpt_answer_offline"]
)
result = unittest.TextTestRunner(verbosity=2).run(suite)
signal.alarm(0)
sys.exit(not result.wasSuccessful())
