"""Synthetic, socket-blocked rehearsal tests. No model, DB, .env or real data writes."""

from copy import deepcopy
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import socket
import sys
import tempfile
import types
import unittest
from unittest.mock import patch


SCRIPT_DIR = Path(__file__).resolve().parents[2] / "scripts"
sys.path.insert(0, str(SCRIPT_DIR))
import apply_reviewed_knowledge_patch as writer
import preview_reviewed_knowledge_patch as preview


def sample_patch():
    return {
        "patch_id": "synthetic-review-1", "review_status": "approved",
        "reviewed_by": "offline-test-reviewer", "reviewed_at": "2026-11-30",
        "sources": [{"id": "source-1", "title": "Synthetic evidence", "url": "https://example.test/evidence"}],
        "nodes": [
            {"id": "concern-1", "type": "SkinConcern", "name": "Synthetic concern", "source_ids": ["source-1"]},
            {"id": "function-1", "type": "Function", "name": "Synthetic function", "source_ids": ["source-1"]},
        ],
        "edges": [{"id": "edge-1", "source": "concern-1", "target": "function-1", "relation": "REQUIRES_FUNCTION",
                   "source_ids": ["source-1"], "evidence_status": "verified",
                   "evidence_reference": "Synthetic statement", "source_locator": "Synthetic paragraph"}],
    }


def baseline():
    return {"metadata": {"version": "test"}, "nodes": [], "edges": []}


class Result:
    def __init__(self, ids=()):
        self.ids = list(ids)

    def single(self):
        return {"ids": self.ids}

    def consume(self):
        return None


class FakeTransaction:
    def __init__(self, graph):
        self.graph = graph
        self.pending = deepcopy(graph.state)
        self.writes = 0

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def run(self, query, **parameters):
        if "RETURN collect(n.id)" in query:
            return Result(key for key in parameters["ids"] if key in self.pending["nodes"] and (
                self.pending["nodes"][key].get("knowledge_patch_id") != parameters["patch_id"] or
                self.pending["nodes"][key].get("knowledge_patch_sha256") != parameters["patch_hash"]))
        if "RETURN collect(edge.id)" in query:
            return Result(self.graph.conflicting_edges)
        self.writes += 1
        if self.graph.fail_on_write == self.writes:
            raise RuntimeError("synthetic midway failure")
        kind = "nodes" if "MERGE (n:" in query else "edges"
        for row in parameters["rows"]:
            self.pending[kind][row["id"]] = deepcopy(row["props"])
        return Result()

    def commit(self):
        self.graph.state = self.pending
        self.graph.commits += 1


class FakeGraph:
    def __init__(self, fail_on_write=None):
        self.state = {"nodes": {}, "edges": {}}
        self.commits = 0
        self.fail_on_write = fail_on_write
        self.conflicting_edges = []
        self.closed = False

    def session(self):
        return self

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def run(self, *_args, **_kwargs):
        raise AssertionError("auto-commit would permit a partial batch")

    def begin_transaction(self):
        return FakeTransaction(self)

    def close(self):
        self.closed = True


def fake_repository(graph):
    module = types.ModuleType("app.repositories.knowledge_graph_repository")
    module.KnowledgeGraphRepository = types.SimpleNamespace(from_env=lambda: graph)
    return patch.dict(sys.modules, {module.__name__: module})


class ReviewedPatchTests(unittest.TestCase):
    def setUp(self):
        for name in ("socket", "create_connection"):
            trap = patch.object(socket, name, side_effect=AssertionError("network forbidden"))
            trap.start()
            self.addCleanup(trap.stop)

    def test_apply_reapply_rollback_and_rollback_again(self):
        before = baseline()
        bundle = preview.build_preview(before, sample_patch(), preview.fingerprint(before))
        after = preview.apply_preview(before, bundle)
        self.assertEqual(preview.apply_preview(after, bundle), after)
        self.assertEqual(preview.rollback_preview(after, bundle), before)
        self.assertEqual(preview.rollback_preview(before, bundle), before)
        self.assertEqual(before, baseline())
        self.assertEqual(len(after["nodes"]), 2)
        after["nodes"][0]["name"] = "outside mutation"
        self.assertNotEqual(after, bundle["after_image"])

    def test_baseline_mismatch_tampering_and_later_changes_fail_closed(self):
        before = baseline()
        with self.assertRaisesRegex(ValueError, "baseline hash"):
            preview.build_preview(before, sample_patch(), "0" * 64)
        bundle = preview.build_preview(before, sample_patch(), preview.fingerprint(before))
        tampered = deepcopy(bundle)
        tampered["after_image"]["nodes"][0]["name"] = "tampered"
        with self.assertRaisesRegex(ValueError, "bundle changed"):
            preview.apply_preview(before, tampered)
        newer = preview.apply_preview(before, bundle)
        newer["metadata"]["version"] = "newer"
        for operation in (preview.apply_preview, preview.rollback_preview):
            with self.assertRaisesRegex(ValueError, "diverged"):
                operation(newer, bundle)

    def test_midway_preview_failure_does_not_change_baseline(self):
        before = baseline()
        before["nodes"] = deepcopy(sample_patch()["nodes"])
        original = deepcopy(before)
        merge = preview._merge_record
        calls = 0

        def fail_second(previous, incoming):
            nonlocal calls
            calls += 1
            if calls == 2:
                raise RuntimeError("synthetic midway failure")
            return merge(previous, incoming)

        with patch.object(preview, "_merge_record", side_effect=fail_second):
            with self.assertRaisesRegex(RuntimeError, "midway"):
                preview.build_preview(before, sample_patch(), preview.fingerprint(before))
        self.assertEqual(before, original)

    def test_rejects_unreviewed_missing_source_endpoint_type_and_duplicates(self):
        edits = [
            lambda p: p.pop("reviewed_by"),
            lambda p: p.update(review_status="pending"),
            lambda p: p["nodes"][0].update(review_status="needs-review"),
            lambda p: p["nodes"][0].update(type="Disease"),
            lambda p: p["edges"][0].update(target="missing"),
            lambda p: p["edges"][0].update(relation="TREATS"),
            lambda p: p["edges"][0].update(evidence_status="needs-review"),
            lambda p: p["edges"][0].update(source_locator=""),
            lambda p: p["nodes"][0].update(source_ids=["missing"]),
            lambda p: p["sources"][0].update(url="https://"),
            lambda p: p["sources"][0].update(url="https://user:password@example.test"),
            lambda p: p["sources"][0].pop("title"),
            lambda p: p["nodes"].append(deepcopy(p["nodes"][0])),
            lambda p: p["edges"].append({**p["edges"][0], "id": "same-triple-new-id"}),
            lambda p: p.update(nodes=p["nodes"] * 26),
        ]
        for edit in edits:
            with self.subTest(edit=edits.index(edit)):
                data = sample_patch()
                edit(data)
                with self.assertRaises(ValueError):
                    writer.validate(data)

    def test_baseline_identity_conflicts_and_duplicate_triples_rejected(self):
        for kind, record in (
            ("nodes", {**sample_patch()["nodes"][0], "type": "Function"}),
            ("edges", {**sample_patch()["edges"][0], "target": "concern-1"}),
            ("edges", {**sample_patch()["edges"][0], "id": "duplicate-triple"}),
            ("sources", {**sample_patch()["sources"][0], "url": "https://other.test"}),
        ):
            with self.subTest(kind=kind, record=record["id"]):
                before = baseline()
                before[kind] = [record]
                with self.assertRaises(ValueError):
                    preview.build_preview(before, sample_patch(), preview.fingerprint(before))

    def test_db_writer_transaction_applies_once_and_reapply_deduplicates(self):
        graph = FakeGraph()
        with fake_repository(graph):
            writer.apply(sample_patch())
            original = deepcopy(graph.state)
            writer.apply(sample_patch())
        self.assertEqual(graph.state, original)
        self.assertEqual(len(graph.state["nodes"]), 2)
        self.assertEqual(len(graph.state["edges"]), 1)
        self.assertEqual(graph.commits, 2)
        self.assertTrue(graph.closed)

    def test_db_writer_midway_failure_rolls_back_entire_batch_without_retry(self):
        graph = FakeGraph(fail_on_write=2)
        with fake_repository(graph), self.assertRaisesRegex(RuntimeError, "midway"):
            writer.apply(sample_patch())
        self.assertEqual(graph.state, {"nodes": {}, "edges": {}})
        self.assertEqual(graph.commits, 0)
        self.assertTrue(graph.closed)

    def test_db_writer_refuses_changed_same_id_and_foreign_edge(self):
        graph = FakeGraph()
        with fake_repository(graph):
            writer.apply(sample_patch())
            original = deepcopy(graph.state)
            changed = sample_patch()
            changed["nodes"][0]["name"] = "changed with reused patch ID"
            with self.assertRaisesRegex(RuntimeError, "overwrite existing nodes"):
                writer.apply(changed)
            graph.conflicting_edges = ["edge-1"]
            with self.assertRaisesRegex(RuntimeError, "conflicting existing edges"):
                writer.apply(sample_patch())
        self.assertEqual(graph.state, original)
        self.assertEqual(graph.commits, 1)

    def test_unapproved_apply_fails_before_repository_import(self):
        data = sample_patch()
        data["review_status"] = "pending"
        with patch.dict(sys.modules, {"app.repositories.knowledge_graph_repository": None}):
            with self.assertRaisesRegex(ValueError, "review_status"):
                writer.apply(data)

    def test_preview_cli_creates_new_bundle_only_and_default_dry_run_needs_no_dotenv(self):
        with tempfile.TemporaryDirectory() as directory:
            baseline_path = Path(directory) / "baseline.json"
            patch_path = Path(directory) / "patch.json"
            output_path = Path(directory) / "review-bundle.json"
            baseline_path.write_text(json.dumps(baseline()))
            patch_path.write_text(json.dumps(sample_patch()))
            argv = ["preview", str(baseline_path), str(patch_path), "--baseline-sha256",
                    preview.fingerprint(baseline()), "--output", str(output_path)]
            with patch.object(sys, "argv", argv), redirect_stdout(io.StringIO()):
                self.assertEqual(preview.main(), 0)
                with self.assertRaises(FileExistsError):
                    preview.main()
            bundle = json.loads(output_path.read_text())
            self.assertEqual(bundle["before_image"], baseline())
            self.assertEqual(json.loads(baseline_path.read_text()), baseline())
            with patch.object(sys, "argv", ["validate", str(patch_path)]), redirect_stdout(io.StringIO()), patch.dict(sys.modules, {"dotenv": None}):
                self.assertEqual(writer.main(), 0)


if __name__ == "__main__":
    unittest.main()
