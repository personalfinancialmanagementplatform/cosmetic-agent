"""No sockets, databases, .env reads or models: public export contract only."""
from contextlib import redirect_stdout, redirect_stderr
import io
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import export_public_knowledge_snapshot as export

CONFIG = {"NEO4J_URI": "neo4j+s://graph.example.test", "NEO4J_USER": "DO_NOT_EXPORT_ACCOUNT",
          "NEO4J_PASSWORD": "DO_NOT_EXPORT_PASSWORD", "NEO4J_DATABASE": "public-knowledge"}


def rows():
    return [
        {"kind": "node", "properties": {"id": "n1", "type": "SkinConcern", "name": "Synthetic concern",
         "publication_status": "published", "review_status": "verified", "source_ids": ["s1"],
         "password": CONFIG["NEO4J_PASSWORD"], "username": CONFIG["NEO4J_USER"],
         "member_id": "PRIVATE_MEMBER", "photo_url": "PRIVATE_PHOTO", "embedding": [0.1, 0.2]}},
        {"kind": "node", "properties": {"kg_id": "n2", "entity_type": "Function", "name": "Synthetic function",
         "publication_status": "published", "review_status": "approved"}},
        {"kind": "edge", "properties": {"kg_edge_id": "e1", "source": "n1", "target": "n2",
         "relation": "REQUIRES_FUNCTION", "evidence_status": "verified", "publication_status": "published",
         "evidence_reference": "Synthetic evidence", "source_locator": "Synthetic section",
         "access_token": "PRIVATE_TOKEN"}},
    ]


class FakeDriver:
    def __init__(self, records=None, fail=None):
        self.records = rows() if records is None else records
        self.fail = fail
        self.factory_calls = self.run_calls = self.transaction_calls = 0
        self.factory_options = self.session_options = self.transaction_options = None

    def factory(self, _uri, **options):
        self.factory_calls += 1
        self.factory_options = options
        return self

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def session(self, **options):
        self.session_options = options
        return self

    def begin_transaction(self, **options):
        self.transaction_calls += 1
        self.transaction_options = options
        return self

    def run(self, query, **parameters):
        self.run_calls += 1
        if self.fail:
            raise self.fail
        self.query, self.parameters = query, parameters
        return iter(self.records)


def read(driver, cap=10):
    return export.read_snapshot(CONFIG, expected_host="graph.example.test", database="public-knowledge",
                                version="synthetic-v1", cap=cap, timeout=3, driver_factory=driver.factory)


class PublicExportTests(unittest.TestCase):
    def setUp(self):
        for name in ("socket", "create_connection"):
            trap = patch.object(socket, name, side_effect=AssertionError("network forbidden"))
            trap.start()
            self.addCleanup(trap.stop)

    def test_default_plan_never_loads_configuration_or_neo4j(self):
        output = io.StringIO()
        with patch.object(sys, "argv", ["export"]), redirect_stdout(output), \
             patch.object(export, "configuration", side_effect=AssertionError("config forbidden")), \
             patch.dict(sys.modules, {"neo4j": None, "dotenv": None}):
            self.assertEqual(export.main(), 0)
        self.assertFalse(json.loads(output.getvalue())["database_connected"])

    def test_one_read_transaction_timeout_caps_and_secret_whitelist(self):
        driver = FakeDriver()
        snapshot = read(driver)
        serialized = json.dumps(snapshot)
        for forbidden in ("DO_NOT_EXPORT", "PRIVATE_", "embedding", "access_token", "member_id", "photo_url", "password", "username"):
            self.assertNotIn(forbidden, serialized)
        self.assertEqual(driver.factory_calls, 1)
        self.assertEqual(driver.transaction_calls, 1)
        self.assertEqual(driver.run_calls, 1)
        self.assertEqual(driver.factory_options["max_transaction_retry_time"], 0)
        self.assertEqual(driver.factory_options["max_connection_pool_size"], 1)
        self.assertEqual(driver.session_options["default_access_mode"], "READ")
        self.assertEqual(driver.transaction_options, {"timeout": 3})
        self.assertEqual(driver.parameters["limit"], 11)
        self.assertIn("MATCH (n:BlinkKGv1)", driver.query)
        self.assertNotIn("properties(n)", driver.query)
        self.assertNotIn(".*", driver.query)
        self.assertEqual(snapshot["metadata"]["row_count"], 3)
        self.assertEqual(snapshot["metadata"]["payload_sha256"], export.fingerprint({"nodes": snapshot["nodes"], "edges": snapshot["edges"]}))

    def test_row_cap_and_query_timeout_fail_without_retry(self):
        for driver, cap, expected in ((FakeDriver(), 2, ValueError), (FakeDriver(fail=TimeoutError("secret driver error")), 10, TimeoutError)):
            with self.subTest(expected=expected):
                with self.assertRaises(expected):
                    read(driver, cap)
                self.assertEqual(driver.run_calls, 1)

    def test_unpublished_unknown_types_orphans_duplicate_ids_and_large_fields_rejected(self):
        variants = [[], rows(), rows(), rows(), rows(), rows(), rows()]
        variants[1][0]["properties"]["publication_status"] = "draft"
        variants[2][0]["properties"]["type"] = "Member"
        variants[3][2]["properties"]["target"] = "missing"
        variants[4][1]["properties"]["id"] = "n1"
        variants[5][0]["properties"]["description"] = "x" * 4001
        variants[6][2]["properties"]["evidence_status"] = "needs-review"
        for records in variants:
            with self.subTest(records=len(records)), self.assertRaises(ValueError):
                read(FakeDriver(records=records))

    def test_target_mismatch_credentials_in_uri_or_database_fail_before_driver_or_worker(self):
        driver = FakeDriver()
        with self.assertRaises(ValueError):
            export.read_snapshot(CONFIG, expected_host="wrong.example.test", database="public-knowledge",
                                 version="v1", cap=10, timeout=3, driver_factory=driver.factory)
        self.assertEqual(driver.factory_calls, 0)
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "new.json"
            argv = ["export", "--read-live", "--expected-host", "wrong.example.test", "--expected-database",
                    "public-knowledge", "--version", "v1", "--output", str(output)]
            with patch.dict(os.environ, CONFIG), patch.object(sys, "argv", argv), redirect_stderr(io.StringIO()), \
                 patch.object(export.subprocess, "run", side_effect=AssertionError("worker forbidden")), \
                 patch.dict(sys.modules, {"neo4j": None}):
                self.assertEqual(export.main(), 2)
            self.assertFalse(output.exists())
        for changes in ({"NEO4J_URI": ("neo4j+s://user:" + "password@graph.example.test")}, {"NEO4J_DATABASE": "wrong"}):
            with patch.dict(os.environ, {**CONFIG, **changes}), self.assertRaises(ValueError):
                export.configuration("graph.example.test", "public-knowledge")

    def test_only_canonical_backend_env_is_consulted_with_no_interpolation(self):
        calls = []
        fake = types.ModuleType("dotenv")
        def values(path, **kwargs):
            calls.append((path, kwargs))
            return CONFIG
        fake.dotenv_values = values
        with patch.dict(os.environ, {}, clear=True), patch.dict(sys.modules, {"dotenv": fake}):
            self.assertEqual(export.configuration("graph.example.test", "public-knowledge"), CONFIG)
        self.assertEqual(calls, [(export.BACKEND_ROOT / ".env", {"interpolate": False})])

    def test_hard_worker_timeout_has_no_output_or_secret_error_and_no_retry(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "new.json"
            argv = ["export", "--read-live", "--expected-host", "graph.example.test", "--expected-database",
                    "public-knowledge", "--version", "v1", "--timeout-seconds", "3", "--output", str(output)]
            errors = io.StringIO()
            with patch.dict(os.environ, CONFIG), patch.object(sys, "argv", argv), redirect_stderr(errors), \
                 patch.object(export.subprocess, "run", side_effect=subprocess.TimeoutExpired("PRIVATE_PASSWORD", 8)) as worker:
                self.assertEqual(export.main(), 2)
                self.assertEqual(worker.call_count, 1)
                self.assertEqual(worker.call_args.kwargs["timeout"], 8)
            self.assertFalse(output.exists())
            self.assertEqual(json.loads(errors.getvalue()), {"status": "timeout", "snapshot_written": False, "retry": False})

    def test_atomic_new_output_and_failure_cleanup(self):
        snapshot = read(FakeDriver())
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "snapshot.json"
            with patch.object(export.os, "link", side_effect=OSError("synthetic publish failure")), self.assertRaises(OSError):
                export.write_new(output, snapshot)
            self.assertEqual(list(Path(directory).iterdir()), [])
            export.write_new(output, snapshot)
            before = output.read_bytes()
            with self.assertRaises(FileExistsError):
                export.write_new(output, snapshot)
            self.assertEqual(output.read_bytes(), before)
            self.assertEqual(list(Path(directory).iterdir()), [output])


if __name__ == "__main__":
    unittest.main()
