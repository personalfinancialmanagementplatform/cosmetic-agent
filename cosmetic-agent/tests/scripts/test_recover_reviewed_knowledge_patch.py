"""Socket-blocked recovery contracts; real Cypher rehearsal is a separate CI job."""
from contextlib import redirect_stdout
from copy import deepcopy
import io
import json
from pathlib import Path
import signal
import socket
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import recover_reviewed_knowledge_patch as recovery


def fixture():
    data = {
        "patch_id": "offline-recovery", "review_status": "approved", "reviewed_by": "synthetic-reviewer",
        "reviewed_at": "2026-12-01",
        "sources": [{"id": "s", "title": "Synthetic", "url": "https://example.test/source"}],
        "nodes": [{"id": "new", "type": "SkinConcern", "name": "New fixture", "source_ids": ["s"]}],
        "existing_node_references": [{"id": "existing", "type": "CareNeed",
                                      "expected_properties": {"name": "Existing", "review_status": "verified"}}],
        "edges": [{"id": "e", "source": "new", "target": "existing", "relation": "RELEVANT_TO_CARE",
                   "source_ids": ["s"], "evidence_status": "verified", "evidence_reference": "Synthetic",
                   "source_locator": "Synthetic section"}],
    }
    return recovery.make_receipt(data, "127.0.0.1", "neo4j", port=17687, scheme="bolt")


CONFIG = {"NEO4J_URI": "bolt://127.0.0.1:17687", "NEO4J_DATABASE": "neo4j",
          "NEO4J_USER": "synthetic", "NEO4J_PASSWORD": "synthetic-not-a-real-credential"}


class Result(list):
    def single(self):
        return self[0] if self else None


class Driver:
    def __init__(self, receipt):
        self.state = {
            "nodes": [{"element_id": "old-element", "labels": ["BlinkKGv1", "CareNeed"],
                       "properties": {"id": "existing", "name": "Existing", "description": "Retain me"}}],
            "edges": [],
        }
        self.state["nodes"] += [{"element_id": "n" + n["id"], "labels": n["labels"],
                                 "properties": n["properties"]} for n in deepcopy(receipt["nodes"])]
        self.state["edges"] = [{"element_id": "r" + e["id"], **{k: e[k] for k in ("source", "target", "relation", "properties")},
                                 "source_labels": ["BlinkKGv1", "SkinConcern"], "target_labels": ["BlinkKGv1", "CareNeed"]}
                                for e in deepcopy(receipt["edges"])]
        self.calls = self.commits = self.writes = 0
        self.fail_node_delete = False
        self.short_delete = False

    def factory(self, uri, **options):
        self.calls += 1
        self.options = options
        return self

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def session(self, **options):
        self.session_options = options
        return self

    def begin_transaction(self, **options):
        self.transaction_options = options
        return Transaction(self)


class Transaction:
    def __init__(self, driver):
        self.driver = driver
        self.pending = deepcopy(driver.state)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def run(self, query, **parameters):
        if "DELETE" in query:
            assert "DETACH" not in query
            assert "properties(" in query and "row.properties" in query
            self.driver.writes += 1
            kind = "nodes" if "DELETE n" in query else "edges"
            if kind == "nodes" and self.driver.fail_node_delete:
                raise RuntimeError("synthetic deletion failure")
            selected = {r["element_id"] for r in parameters["rows"]}
            self.pending[kind] = [r for r in self.pending[kind] if r["element_id"] not in selected]
            return Result([{"removed": len(selected) - int(self.driver.short_delete)}])
        if "node_elements" in parameters:
            ids = {n["properties"]["id"] for n in self.pending["nodes"] if n["element_id"] in parameters["node_elements"]}
            return Result([{"element_id": r["element_id"]} for r in self.pending["edges"]
                           if r["source"] in ids or r["target"] in ids][:parameters["cap"]])
        kind = "nodes" if "properties(n)" in query else "edges"
        result = []
        for record in self.pending[kind]:
            props = record["properties"]
            if (props.get("id") in parameters["ids"]
                    or props.get("kg_id" if kind == "nodes" else "kg_edge_id") in parameters["ids"]
                    or props.get("knowledge_patch_id") == parameters["patch_id"]):
                result.append(deepcopy(record))
        return Result(result[:parameters["cap"]])

    def commit(self):
        self.driver.state = self.pending
        self.driver.commits += 1


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        for name in ("socket", "create_connection"):
            guard = patch.object(socket, name, side_effect=AssertionError("network forbidden"))
            guard.start()
            self.addCleanup(guard.stop)

    def test_commit_then_recover_preserves_existing_reference_and_repeated_recovery_is_absent(self):
        receipt = fixture()
        driver = Driver(receipt)
        original = deepcopy(driver.state["nodes"][0])
        result = recovery.recover(receipt, CONFIG, execute=True, driver_factory=driver.factory)
        self.assertEqual(result["state"], "recovered")
        self.assertEqual(driver.state, {"nodes": [original], "edges": []})
        result = recovery.recover(receipt, CONFIG, execute=True, driver_factory=driver.factory)
        self.assertEqual(result["state"], "absent")
        self.assertEqual(driver.commits, 1)
        self.assertEqual(driver.options["max_transaction_retry_time"], 0)
        self.assertEqual(driver.options["max_connection_pool_size"], 1)
        self.assertEqual(driver.transaction_options, {"timeout": 10})

    def test_live_check_never_deletes_or_commits(self):
        receipt = fixture(); driver = Driver(receipt); before = deepcopy(driver.state)
        self.assertEqual(recovery.recover(receipt, CONFIG, driver_factory=driver.factory)["state"], "ready")
        self.assertEqual(driver.state, before)
        self.assertEqual((driver.writes, driver.commits), (0, 0))
        self.assertEqual(driver.session_options["default_access_mode"], "READ")

    def test_drift_partial_batch_duplicate_identity_and_foreign_relationship_refuse_before_write(self):
        for case in ("property", "label", "owner", "partial", "duplicate", "foreign-edge", "endpoint", "stray-owned"):
            receipt = fixture(); driver = Driver(receipt)
            if case == "property": driver.state["nodes"][1]["properties"]["name"] = "Later edit"
            if case == "label": driver.state["nodes"][1]["labels"].append("Other")
            if case == "owner": driver.state["edges"][0]["properties"]["knowledge_patch_id"] = "other"
            if case == "partial": driver.state["edges"] = []
            if case == "duplicate": driver.state["nodes"].append(deepcopy(driver.state["nodes"][1]))
            if case == "foreign-edge":
                extra = deepcopy(driver.state["edges"][0]); extra["element_id"] = "external"
                extra["properties"] = {"id": "later", "kg_edge_id": "later"}
                driver.state["edges"].append(extra)
            if case == "endpoint": driver.state["edges"][0]["target"] = "changed"
            if case == "stray-owned":
                extra = deepcopy(driver.state["nodes"][1]); extra["properties"]["id"] = "stray"
                driver.state["nodes"].append(extra)
            before = deepcopy(driver.state)
            with self.subTest(case=case), self.assertRaises(ValueError):
                recovery.recover(receipt, CONFIG, execute=True, driver_factory=driver.factory)
            self.assertEqual(driver.state, before)
            self.assertEqual((driver.writes, driver.commits), (0, 0))

    def test_failure_after_edge_delete_and_count_mismatch_roll_back_without_retry(self):
        for flag in ("fail_node_delete", "short_delete"):
            receipt = fixture(); driver = Driver(receipt); before = deepcopy(driver.state)
            setattr(driver, flag, True)
            with self.subTest(flag=flag), self.assertRaises((ValueError, RuntimeError)):
                recovery.recover(receipt, CONFIG, execute=True, driver_factory=driver.factory)
            self.assertEqual(driver.state, before)
            self.assertEqual((driver.calls, driver.commits), (1, 0))

    def test_receipt_tampering_unapproved_patch_and_wrong_target_fail_without_connection(self):
        receipt = fixture()
        bad = deepcopy(receipt); bad["nodes"][0]["properties"]["name"] = "tampered"
        with self.assertRaises(ValueError): recovery.validate_receipt(bad)
        bad = deepcopy(receipt["patch"]); bad["review_status"] = "needs-review"
        with self.assertRaises(ValueError): recovery.make_receipt(bad, "localhost", "neo4j")
        for change in ({"NEO4J_DATABASE": "other"}, {"NEO4J_URI": "bolt://other.example"},
                       {"NEO4J_URI": "bolt://127.0.0.1:7687"}, {"NEO4J_URI": "neo4j://127.0.0.1:17687"},
                       {"NEO4J_PASSWORD": ""}, {"NEO4J_URI": ("bolt://user:" + "secret@127.0.0.1")}):
            with self.subTest(change=list(change)), self.assertRaises(ValueError):
                recovery.recover(receipt, {**CONFIG, **change}, driver_factory=lambda *_a, **_k: self.fail("connected"))
        default = recovery.make_receipt(receipt["patch"], "127.0.0.1", "neo4j", scheme="bolt")
        with self.assertRaises(ValueError):
            recovery.validate_config(default, {**CONFIG, "NEO4J_URI": "bolt://127.0.0.1:0"})

    def test_offline_cli_never_loads_database_or_dotenv_and_refuses_unacknowledged_execution(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "receipt.json"; path.write_text(json.dumps(fixture()))
            with patch.dict(sys.modules, {"neo4j": None, "dotenv": None}), redirect_stdout(io.StringIO()) as output:
                timer_before = signal.getitimer(signal.ITIMER_REAL)
                handler_before = signal.getsignal(signal.SIGALRM)
                with patch.object(sys, "argv", ["recovery", "check", str(path)]): recovery.main()
                self.assertEqual(signal.getsignal(signal.SIGALRM), handler_before)
                self.assertLessEqual(signal.getitimer(signal.ITIMER_REAL)[0], timer_before[0])
                self.assertEqual(json.loads(output.getvalue())["state"], "validated-offline")
                with patch.object(sys, "argv", ["recovery", "check", str(path), "--execute"]), self.assertRaises(ValueError):
                    recovery.main()

    def test_writer_cli_requires_matching_recovery_receipt_before_loading_credentials(self):
        receipt = fixture()
        with tempfile.TemporaryDirectory() as directory:
            patch_path = Path(directory) / "patch.json"
            receipt_path = Path(directory) / "receipt.json"
            patch_path.write_text(json.dumps(receipt["patch"]))
            wrong = deepcopy(receipt["patch"]); wrong["patch_id"] = "another-batch"
            receipt_path.write_text(json.dumps(recovery.make_receipt(wrong, "127.0.0.1", "neo4j", port=17687, scheme="bolt")))
            command = ["writer", str(patch_path), "--apply", "--acknowledge-patch", receipt["patch"]["patch_id"]]
            for extra, message in (([], "recovery-receipt"), (["--recovery-receipt", str(receipt_path)], "does not match")):
                with patch.dict(sys.modules, {"neo4j": None, "dotenv": None}), \
                     patch.object(sys, "argv", command + extra), self.assertRaisesRegex(ValueError, message):
                    recovery.writer.main()

    def test_reference_only_edge_recovery_keeps_both_existing_endpoints(self):
        receipt = fixture()
        data = deepcopy(receipt["patch"])
        node = data["nodes"].pop()
        data["existing_node_references"].append({"id": node["id"], "type": node["type"],
            "expected_properties": {"name": node["name"], "review_status": "verified"}})
        receipt = recovery.make_receipt(data, "127.0.0.1", "neo4j", port=17687, scheme="bolt")
        driver = Driver(receipt)
        driver.state["nodes"].append({"element_id": "existing-2", "labels": ["BlinkKGv1", "SkinConcern"], "properties": node})
        before_nodes = deepcopy(driver.state["nodes"])
        result = recovery.recover(receipt, CONFIG, execute=True, driver_factory=driver.factory)
        self.assertEqual(result["state"], "recovered")
        self.assertEqual(driver.state["nodes"], before_nodes)
        self.assertEqual(driver.state["edges"], [])


if __name__ == "__main__":
    signal.signal(signal.SIGALRM, lambda *_: (_ for _ in ()).throw(TimeoutError("recovery tests exceeded 15 seconds")))
    signal.alarm(15)
    unittest.main()
