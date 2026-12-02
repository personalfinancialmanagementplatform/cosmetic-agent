"""Run only cleanup regressions, with socket/model imports blocked and a 30s cap."""

from __future__ import annotations
import importlib.abc
import os
from pathlib import Path
import signal
import socket
import sys
from types import ModuleType

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"
os.environ["PYTHON_DOTENV_DISABLED"] = "1"
os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
sys.dont_write_bytecode = True


def forbidden(*args, **kwargs):
    raise AssertionError("External service/model access is prohibited")


class DenyModels(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split(".")[0] in {
            "torch",
            "tensorflow",
            "transformers",
            "sentence_transformers",
            "openai",
            "anthropic",
            "psycopg",
            "zep_cloud",
        }:
            raise AssertionError("Model/DB SDK import is prohibited: " + fullname)


sys.meta_path.insert(0, DenyModels())
socket.socket.connect = forbidden
socket.socket.connect_ex = forbidden
socket.create_connection = forbidden
socket.getaddrinfo = forbidden
signal.signal(
    signal.SIGALRM,
    lambda *_: (_ for _ in ()).throw(TimeoutError("30s offline deadline")),
)
signal.alarm(30)

# Only the catalogue's external adapters are replaced. The actual services,
# schemas, routes, file repository and FastAPI request/response handling run.
neo4j = ModuleType("neo4j")
neo4j.GraphDatabase = type("GraphDatabase", (), {"driver": staticmethod(forbidden)})
sys.modules["neo4j"] = neo4j
embedding = ModuleType("app.clients.embedding_client")
embedding.EmbeddingClient = type(
    "EmbeddingClient", (), {"from_env": staticmethod(forbidden)}
)
sys.modules[embedding.__name__] = embedding

dotenv = ModuleType("dotenv")
dotenv.load_dotenv = lambda *args, **kwargs: None
sys.modules["dotenv"] = dotenv

import pytest

if __name__ == "__main__":
    allowed = {
        "boundaries": ROOT / "tests/test_cleanup_boundaries_offline.py",
        "catalogue": ROOT / "test/test_product_review_service.py",
        "routing": ROOT / "tests/test_chat_flow_regression_offline.py",
        "entry": ROOT / "tests/test_product_entry_constraints_offline.py",
        "root": ROOT / "tests/test_root_modules_offline.py",
        "layout": ROOT / "tests/test_repository_layout_offline.py",
        "clarification": str(ROOT / "tests/test_root_modules_offline.py")
        + "::test_clarification_keeps_existing_flow_and_labels",
    }
    selected = sys.argv[1:] or [name for name in allowed if name != "clarification"]
    if any(name not in allowed for name in selected):
        raise SystemExit("Select a named offline cleanup suite")
    raise SystemExit(
        pytest.main(
            [
                "-q",
                "-p",
                "no:cacheprovider",
                "-c",
                "/dev/null",
                "--confcutdir=" + str(ROOT),
                *[str(allowed[name]) for name in selected],
            ]
        )
    )
