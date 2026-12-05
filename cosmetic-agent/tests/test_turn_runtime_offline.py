"""Delivery and request-boundary contracts; run through the guarded runner."""

import ast
from copy import deepcopy
import importlib
import inspect
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
from core.turn_data import in_turn, turn_value, with_turn_data, with_turn_memory
from tools.getzep.zep_memory_adapter import ZepMemoryAdapter


class RuntimeDeliveryTests(unittest.TestCase):
    def test_runtime_internal_import_targets_are_in_checkout(self):
        roots = {
            "agents",
            "app",
            "api",
            "core",
            "database",
            "tools",
            "schemas",
            "chatgpt",
        }
        missing = []
        for name in sorted(roots):
            for source in (ROOT / name).rglob("*.py"):
                if any(
                    p in {"tests", "test", "scripts", "__pycache__"}
                    for p in source.relative_to(ROOT).parts
                ):
                    continue
                tree = ast.parse(source.read_text(encoding="utf-8"))
                for node in ast.walk(tree):
                    if isinstance(node, ast.ImportFrom) and not node.level:
                        modules = [node.module or ""]
                    elif isinstance(node, ast.Import):
                        modules = [alias.name for alias in node.names]
                    else:
                        continue
                    for module in modules:
                        if module.split(".")[0] not in roots:
                            continue
                        path = ROOT.joinpath(*module.split("."))
                        if not path.is_dir() and not path.with_suffix(".py").is_file():
                            missing.append(
                                f"{source.relative_to(ROOT)}:{node.lineno}: {module}"
                            )
        self.assertEqual(missing, [])

    def test_real_entrypoint_imports_without_starting_services(self):
        from api.api_server import app
        from agents.root.orchestrator import RootAgentOrchestrator
        from database.postgres import connection
        from app.services.zep_sync import enabled

        self.assertIn(
            "request_id", inspect.signature(RootAgentOrchestrator.process).parameters
        )
        self.assertIsNone(connection._pool)
        self.assertFalse(enabled())
        self.assertIsNone(app.state.zep_sync_worker.thread)
        for name in (
            "core.turn_data",
            "tools.getzep.zep_memory_adapter",
            "app.services.zep_sync",
            "database.postgres.repositories.chat_memory",
        ):
            path = Path(importlib.import_module(name).__file__).resolve()
            self.assertTrue(path.is_relative_to(ROOT), str(path))

    def test_schema_and_pool_dependency_are_delivered(self):
        schema = ROOT / "database/postgres/migrations/0003_chat_memory_outbox.sql"
        self.assertIn("zep_sync_outbox", schema.read_text())
        self.assertIn(
            "psycopg-pool==3.3.0", (ROOT / "requirements-full.lock").read_text()
        )
        import psycopg_pool

        self.assertEqual(psycopg_pool.__version__, "3.3.0")


class TurnBoundaryTests(unittest.TestCase):
    def make_adapter(self):
        # Construction normally reads the provider; these tests isolate the
        # actual request boundary methods without invoking that constructor.
        adapter = ZepMemoryAdapter.__new__(ZepMemoryAdapter)
        adapter.user_id = "offline-member"
        adapter._request_active = False
        adapter._turn_history_snapshot = None
        adapter.get_history = Mock(return_value=[])
        return adapter

    def test_new_turn_gets_new_id_and_retry_preserves_supplied_id(self):
        adapter = self.make_adapter()
        adapter.start_request(history_snapshot=[])
        first = adapter._pg_turn_id
        adapter.end_request()
        adapter.start_request(history_snapshot=[])
        self.assertNotEqual(first, adapter._pg_turn_id)
        adapter.start_request("retry-key", history_snapshot=[])
        self.assertEqual(adapter._pg_turn_id, "retry-key")
        adapter.end_request()
        adapter.start_request("retry-key", history_snapshot=[])
        self.assertEqual(adapter._pg_turn_id, "retry-key")
        adapter.get_history.assert_not_called()

    def test_snapshot_is_copied_and_cleared_at_end(self):
        adapter = self.make_adapter()
        history = [{"content": "previous turn"}]
        adapter.start_request("r1", history_snapshot=history)
        history[0]["content"] = "mutated outside request"
        self.assertEqual(adapter._turn_history_snapshot[0]["content"], "previous turn")
        adapter.end_request()
        self.assertIsNone(adapter._turn_history_snapshot)
        self.assertFalse(adapter._request_active)

    def test_wrappers_forward_keyword_and_positional_request_arguments(self):
        from agents.root.orchestrator import _with_knowledge_stream

        adapter = self.make_adapter()
        agent = SimpleNamespace(user_id=adapter.user_id, memory=adapter)
        seen = []

        @_with_knowledge_stream
        @with_turn_data
        @with_turn_memory
        def process(
            self, message, on_delta=None, request_id=None, history_snapshot=None
        ):
            self.assertion = in_turn()
            seen.append(
                (self.memory._pg_turn_id, deepcopy(self.memory._turn_history_snapshot))
            )
            if on_delta:
                on_delta(message)
            return {"reply": message}

        callback = Mock()
        process(agent, "one", on_delta=callback, request_id="r1", history_snapshot=[])
        process(agent, "two", callback, "r2", [{"content": "old"}])
        self.assertEqual(seen, [("r1", []), ("r2", [{"content": "old"}])])
        self.assertEqual(callback.call_count, 2)
        self.assertTrue(agent.assertion)
        self.assertFalse(adapter._request_active)
        self.assertFalse(in_turn())

    def test_failure_cleans_memory_and_cache(self):
        adapter = self.make_adapter()
        agent = SimpleNamespace(user_id=adapter.user_id, memory=adapter)

        @with_turn_data
        @with_turn_memory
        def process(self, request_id=None, history_snapshot=None):
            turn_value("private", lambda: "one turn only")
            raise ValueError("synthetic failure")

        with self.assertRaises(ValueError):
            process(agent, "r1", [])
        self.assertFalse(adapter._request_active)
        self.assertFalse(in_turn())
        self.assertEqual(turn_value("private", lambda: "fresh"), "fresh")

    def test_guest_does_not_use_member_storage(self):
        agent = SimpleNamespace(user_id="guest-test", memory=Mock())

        @with_turn_memory
        def process(self, request_id=None):
            return "guest reply"

        self.assertEqual(process(agent, "guest-request"), "guest reply")
        agent.memory.start_request.assert_not_called()
        agent.memory.end_request.assert_not_called()


class OutboxBoundaryTests(unittest.TestCase):
    def test_lost_provider_ack_does_not_append_duplicate_message(self):
        from app.services.zep_sync import deliver

        message = {
            "role": "user",
            "content": "offline fixture",
            "metadata": {"blink_message_id": "m1"},
        }
        payload = {
            "user_id": "offline-member",
            "thread_id": "offline-thread",
            "message": message,
            "profile": None,
            "index_entry": {"conversation_id": "offline-chat"},
        }
        client = SimpleNamespace(
            thread=SimpleNamespace(
                get=Mock(
                    return_value=SimpleNamespace(
                        messages=[SimpleNamespace(metadata=message["metadata"])]
                    )
                ),
                add_messages=Mock(),
            ),
            user=SimpleNamespace(
                get=Mock(return_value=SimpleNamespace(metadata={})), update=Mock()
            ),
        )
        deliver(client, payload)
        client.thread.add_messages.assert_not_called()
        client.user.update.assert_called_once()
        self.assertEqual(
            client.thread.get.call_args.kwargs["request_options"]["max_retries"], 0
        )

    def test_worker_records_failure_without_retry_loop(self):
        from app.services import zep_sync

        job = {"id": "offline-job", "payload": {}}
        repository = Mock()
        repository.claim.return_value = job
        repository.finish.return_value = "pending"
        worker = zep_sync.ZepSyncWorker(repository, Mock())
        with patch.object(
            zep_sync, "deliver", side_effect=TimeoutError("synthetic failure")
        ) as send:
            self.assertTrue(worker.run_once())
        send.assert_called_once()
        repository.finish.assert_called_once_with(job, "TimeoutError")
        self.assertIsNone(worker.thread)


if __name__ == "__main__":
    unittest.main()
