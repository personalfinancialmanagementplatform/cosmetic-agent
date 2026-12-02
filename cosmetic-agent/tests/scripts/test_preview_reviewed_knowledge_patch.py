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


def sample_reference_patch():
    data = sample_patch()
    existing = data["nodes"].pop()
    existing.update(review_status="verified", publication_status="published", kg_id=existing["id"],
                    aliases=["Existing alias"], description="Do not rewrite this property")
    data["existing_node_references"] = [{
        "id": existing["id"], "type": existing["type"],
        "expected_properties": {"name": existing["name"], "review_status": "verified",
                                "aliases": list(existing["aliases"])},
    }]
    return data, existing


class Result:
    def __init__(self, ids=(), records=(), written=None):
        self.ids = list(ids)
        self.records = list(records)
        self.written = written

    def __iter__(self):
        return iter(self.records)

    def single(self):
        if self.written is not None:
            return {"written": self.written}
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
        if "properties(n) AS properties" in query:
            rows = []
            for ref_id in parameters["ids"]:
                for node in self.pending["nodes"].values():
                    if ref_id not in (node.get("id"), node.get("kg_id")):
                        continue
                    labels = self.graph.reference_labels.get(node["id"],
                              ["BlinkKGv1", writer.ALLOWED_TYPES.get(node.get("type"), "WrongType")])
                    rows.append({"reference_id": ref_id, "properties": deepcopy(node), "labels": labels})
            return Result(records=rows[:parameters["maximum_matches"]])
        if "RETURN collect(requested_id)" in query:
            return Result(ref_id for ref_id in parameters["ids"] for node in self.pending["nodes"].values()
                          if ref_id in (node.get("id"), node.get("kg_id")) and (
                              node.get("id") != ref_id or node.get("kg_id", ref_id) != ref_id or
                              node.get("knowledge_patch_id") != parameters["patch_id"] or
                              node.get("knowledge_patch_sha256") != parameters["patch_hash"]))
        if "RETURN collect(edge.id)" in query:
            return Result(self.graph.conflicting_edges)
        self.writes += 1
        self.graph.write_attempts += 1
        if self.graph.fail_on_write == self.writes:
            raise RuntimeError("synthetic midway failure")
        kind = "nodes" if "MERGE (n:" in query else "edges"
        expected_count = "RETURN count(n) AS written" if kind == "nodes" else "RETURN count(r) AS written"
        if expected_count not in query:
            raise AssertionError("every write must report its matched row count")
        rows = list(parameters["rows"])
        adjustment = self.graph.write_count_adjustments.get(kind, 0)
        if adjustment < 0:
            rows = rows[:adjustment]
        elif adjustment > 0:
            rows += rows[:adjustment]
        for row in rows:
            if kind == "nodes":
                self.graph.node_write_ids.append(row["id"])
            self.pending[kind][row["id"]] = deepcopy(row["props"])
        return Result(written=len(rows))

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
        self.reference_labels = {}
        self.write_attempts = 0
        self.node_write_ids = []
        self.write_count_adjustments = {}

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
        # Nodes are now immutable. Exercise a later failure in source/edge merge.
        before["sources"] = deepcopy(sample_patch()["sources"])
        before["edges"] = deepcopy(sample_patch()["edges"])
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

    def test_reference_preview_round_trip_keeps_existing_node_unchanged(self):
        data, existing = sample_reference_patch()
        before = baseline()
        before["nodes"] = [deepcopy(existing)]
        bundle = preview.build_preview(before, data, preview.fingerprint(before))
        after = preview.apply_preview(before, bundle)
        self.assertEqual(next(n for n in after["nodes"] if n["id"] == existing["id"]), existing)
        self.assertEqual(bundle["summary"]["existing_node_reference_count"], 1)
        self.assertEqual(bundle["summary"]["changes"]["nodes"], {"added": 1, "updated": 0, "unchanged": 0})
        self.assertEqual(preview.apply_preview(after, bundle), after)
        self.assertEqual(preview.rollback_preview(after, bundle), before)
        self.assertEqual(bundle["before_image"], before)
        self.assertEqual(before["nodes"], [existing])

    def test_reference_writer_only_writes_new_nodes_and_reapplies(self):
        data, existing = sample_reference_patch()
        graph = FakeGraph()
        graph.state["nodes"][existing["id"]] = deepcopy(existing)
        with fake_repository(graph):
            writer.apply(data)
            original = deepcopy(graph.state)
            writer.apply(data)
        self.assertEqual(graph.state, original)
        self.assertEqual(graph.state["nodes"][existing["id"]], existing)
        self.assertEqual(graph.node_write_ids, ["concern-1", "concern-1"])
        self.assertEqual(len(graph.state["edges"]), 1)
        self.assertEqual(graph.commits, 2)

    def test_reference_can_be_source_target_or_both_without_node_writes(self):
        data = sample_patch()
        nodes = deepcopy(data["nodes"])
        for node in nodes:
            node.update(review_status="verified")
        for reference_only in (False, True):
            with self.subTest(reference_only=reference_only):
                selected = nodes if reference_only else nodes[:1]
                current = deepcopy(data)
                current["nodes"] = [] if reference_only else current["nodes"][1:]
                current["existing_node_references"] = [
                    {"id": n["id"], "type": n["type"],
                     "expected_properties": {"name": n["name"], "review_status": "verified"}}
                    for n in selected]
                graph = FakeGraph()
                graph.state["nodes"] = {n["id"]: deepcopy(n) for n in selected}
                with fake_repository(graph):
                    writer.apply(current)
                self.assertEqual(graph.node_write_ids, [] if reference_only else ["function-1"])
                for n in selected:
                    self.assertEqual(graph.state["nodes"][n["id"]], n)

    def test_live_reference_preconditions_reject_before_any_write(self):
        edits = [
            lambda g, n: g.state["nodes"].clear(),
            lambda g, n: g.state["nodes"].update(duplicate=deepcopy(n)),
            lambda g, n: g.reference_labels.update({n["id"]: ["BlinkKGv1", "SkinConcern"]}),
            lambda g, n: g.reference_labels.update({n["id"]: ["Function"]}),
            lambda g, n: g.reference_labels.update({n["id"]: ["BlinkKGv1", "Function", "Ingredient"]}),
            lambda g, n: g.state["nodes"][n["id"]].update(name="different"),
            lambda g, n: g.state["nodes"][n["id"]].pop("name"),
            lambda g, n: g.state["nodes"][n["id"]].update(aliases=["different alias"]),
            lambda g, n: g.state["nodes"][n["id"]].update(type="SkinConcern"),
            lambda g, n: g.state["nodes"][n["id"]].update(entity_type="Ingredient"),
            lambda g, n: g.state["nodes"][n["id"]].update(kg_id="different"),
            lambda g, n: g.state["nodes"][n["id"]].update(review_status="needs-review"),
            lambda g, n: g.state["nodes"][n["id"]].update(publication_status="draft"),
        ]
        for index, edit in enumerate(edits):
            with self.subTest(edit=index):
                data, existing = sample_reference_patch()
                graph = FakeGraph()
                graph.state["nodes"][existing["id"]] = deepcopy(existing)
                edit(graph, existing)
                before = deepcopy(graph.state)
                with fake_repository(graph), self.assertRaisesRegex(RuntimeError, "reference"):
                    writer.apply(data)
                self.assertEqual(graph.write_attempts, 0)
                self.assertEqual(graph.commits, 0)
                self.assertEqual(graph.state, before)
                self.assertTrue(graph.closed)

    def test_reference_schema_cannot_bypass_approval_or_new_node_identity(self):
        edits = [
            lambda p: p.update(existing_node_references=None),
            lambda p: p["existing_node_references"].append(deepcopy(p["existing_node_references"][0])),
            lambda p: p["existing_node_references"][0].update(id="concern-1"),
            lambda p: p["existing_node_references"][0].update(type="Disease"),
            lambda p: p["existing_node_references"][0].update(name="forbidden write field"),
            lambda p: p["existing_node_references"][0].update(expected_properties=[]),
            lambda p: p["existing_node_references"][0]["expected_properties"].pop("name"),
            lambda p: p["existing_node_references"][0]["expected_properties"].pop("review_status"),
            lambda p: p["existing_node_references"][0]["expected_properties"].update(name=" "),
            lambda p: p["existing_node_references"][0]["expected_properties"].update(review_status="needs-review"),
            lambda p: p["existing_node_references"][0]["expected_properties"].update(publication_status="draft"),
            lambda p: p["existing_node_references"][0]["expected_properties"].update(arbitrary={"nested": "value"}),
            lambda p: p["existing_node_references"][0]["expected_properties"].update(aliases=[{}]),
            lambda p: p["existing_node_references"][0]["expected_properties"].update(kg_id="other"),
            lambda p: p["existing_node_references"][0]["expected_properties"].update(entity_type="Ingredient"),
            lambda p: p["edges"][0].update(source="unregistered"),
            lambda p: p["edges"][0].update(target="concern-1"),
            lambda p: p.update(sources=[{**p["sources"][0], "id": f"s-{i}"} for i in range(21)]),
        ]
        for index, edit in enumerate(edits):
            with self.subTest(edit=index):
                data, _ = sample_reference_patch()
                edit(data)
                with patch.dict(sys.modules, {"app.repositories.knowledge_graph_repository": None}):
                    with self.assertRaises(ValueError):
                        writer.apply(data)

    def test_preview_reference_identity_drift_missing_duplicates_and_draft_rejected(self):
        edits = [
            lambda b: b["nodes"].clear(),
            lambda b: b["nodes"].append(deepcopy(b["nodes"][0])),
            lambda b: b["nodes"][0].update(type="SkinConcern"),
            lambda b: b["nodes"][0].update(name="renamed"),
            lambda b: b["nodes"][0].update(publication_status="draft"),
            lambda b: b["nodes"][0].update(review_status="needs-review"),
            lambda b: b["nodes"][0].pop("aliases"),
        ]
        for index, edit in enumerate(edits):
            with self.subTest(edit=index):
                data, existing = sample_reference_patch()
                before = baseline()
                before["nodes"] = [existing]
                edit(before)
                original = deepcopy(before)
                with self.assertRaises(ValueError):
                    preview.build_preview(before, data, preview.fingerprint(before))
                self.assertEqual(before, original)

    def test_preview_existing_new_node_must_be_identical_not_merged(self):
        data = sample_patch()
        before = baseline()
        before["nodes"] = deepcopy(data["nodes"])
        bundle = preview.build_preview(before, data, preview.fingerprint(before))
        self.assertEqual(bundle["summary"]["changes"]["nodes"], {"added": 0, "updated": 0, "unchanged": 2})
        before["nodes"][0]["description"] = "additional existing property"
        original = deepcopy(before)
        with self.assertRaisesRegex(ValueError, "overwrite existing nodes"):
            preview.build_preview(before, data, preview.fingerprint(before))
        self.assertEqual(before, original)

    def test_reference_midway_failure_preserves_existing_node(self):
        data, existing = sample_reference_patch()
        graph = FakeGraph(fail_on_write=2)
        graph.state["nodes"][existing["id"]] = deepcopy(existing)
        before = deepcopy(graph.state)
        with fake_repository(graph), self.assertRaisesRegex(RuntimeError, "midway"):
            writer.apply(data)
        self.assertEqual(graph.state, before)
        self.assertEqual(graph.commits, 0)
        self.assertEqual(graph.write_attempts, 2)

    def test_missing_or_duplicated_write_rows_roll_back_in_same_transaction(self):
        for kind in ("nodes", "edges"):
            for adjustment in (-1, 1):
                with self.subTest(kind=kind, adjustment=adjustment):
                    data, existing = sample_reference_patch()
                    graph = FakeGraph()
                    graph.state["nodes"][existing["id"]] = deepcopy(existing)
                    graph.write_count_adjustments[kind] = adjustment
                    before = deepcopy(graph.state)
                    with fake_repository(graph), self.assertRaisesRegex(RuntimeError, "write count mismatch"):
                        writer.apply(data)
                    self.assertEqual(graph.state, before)
                    self.assertEqual(graph.commits, 0)
                    self.assertEqual(graph.write_attempts, 1 if kind == "nodes" else 2)
                    self.assertTrue(graph.closed)

    def test_new_node_kg_id_only_or_mismatched_identity_collisions_rejected(self):
        for identifier in (None, "different-id"):
            with self.subTest(identifier=identifier):
                data = sample_patch()
                patch_hash = preview.fingerprint(data)
                # Even matching patch provenance cannot authorize an alias collision.
                node = {"kg_id": "concern-1", "knowledge_patch_id": data["patch_id"],
                        "knowledge_patch_sha256": patch_hash}
                if identifier is not None:
                    node["id"] = identifier
                graph = FakeGraph()
                graph.state["nodes"]["stored-key"] = node
                before = deepcopy(graph.state)
                with fake_repository(graph), self.assertRaisesRegex(RuntimeError, "overwrite existing nodes"):
                    writer.apply(data)
                self.assertEqual(graph.state, before)
                self.assertEqual(graph.write_attempts, 0)
                self.assertEqual(graph.commits, 0)

    def test_reference_default_dry_run_does_not_load_database(self):
        data, _ = sample_reference_patch()
        with tempfile.TemporaryDirectory() as directory:
            patch_path = Path(directory) / "reference-patch.json"
            patch_path.write_text(json.dumps(data))
            with patch.object(sys, "argv", ["validate", str(patch_path)]), redirect_stdout(io.StringIO()), \
                    patch.dict(sys.modules, {"dotenv": None, "app.repositories.knowledge_graph_repository": None}):
                self.assertEqual(writer.main(), 0)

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
