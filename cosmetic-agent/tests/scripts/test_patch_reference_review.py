"""Patch-scoped pending references: socket-blocked, synthetic fixtures only."""
from copy import deepcopy
from pathlib import Path
import socket
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_preview_reviewed_knowledge_patch import (
    FakeGraph, fake_repository, sample_reference_patch, writer,
)
import recover_reviewed_knowledge_patch as recovery
from test_recover_reviewed_knowledge_patch import Driver, CONFIG


def pending_fixture():
    data, existing = sample_reference_patch()
    existing.update(review_status="needs-review", entity_type=existing["type"],
                    source_ids=["legacy-owner-source"], owner_note="B owner retains this")
    reference = data["existing_node_references"][0]
    reference["expected_properties"] = {
        "name": existing["name"], "review_status": "needs-review",
        "entity_type": existing["type"], "source_ids": list(existing["source_ids"]),
    }
    reference["reference_review"] = {
        "scope": "patch-reference-only", "reference_id": existing["id"],
        "reviewed_by": "AI evidence review: synthetic fixture", "reviewed_at": "2026-12-01",
        "source_ids": ["source-1"], "source_locator": "Synthetic exact paragraph",
        "evidence_reference": "Synthetic meaning of the endpoint for this edge only",
        "expected_properties_sha256": writer.reference_properties_fingerprint(existing),
        "expected_labels": ["BlinkKGv1", writer.ALLOWED_TYPES[existing["type"]]],
        "edge_ids": [data["edges"][0]["id"]],
    }
    return data, existing


class PatchReferenceReviewTests(unittest.TestCase):
    def setUp(self):
        for name in ("socket", "create_connection"):
            guard = patch.object(socket, name, side_effect=AssertionError("network forbidden"))
            guard.start()
            self.addCleanup(guard.stop)

    def test_pending_reference_is_read_only_through_apply_and_receipt(self):
        data, existing = pending_fixture()
        original = deepcopy(existing)
        graph = FakeGraph()
        graph.state["nodes"][existing["id"]] = deepcopy(existing)
        with fake_repository(graph):
            writer.apply(data)
        self.assertEqual(graph.commits, 1)
        self.assertEqual(graph.state["nodes"][existing["id"]], original)
        self.assertNotIn(existing["id"], graph.node_write_ids)
        self.assertEqual(graph.state["nodes"][existing["id"]]["review_status"], "needs-review")
        receipt = recovery.make_receipt(data, "127.0.0.1", "neo4j", port=17687, scheme="bolt")
        recovery.validate_receipt(receipt)
        self.assertNotIn(existing["id"], {node["id"] for node in receipt["nodes"]})

        driver = Driver(receipt)
        driver.state["nodes"][0] = {
            "element_id": "original", "labels": data["existing_node_references"][0]["reference_review"]["expected_labels"],
            "properties": deepcopy(original),
        }
        before_reference = deepcopy(driver.state["nodes"][0])
        result = recovery.recover(receipt, CONFIG, execute=True, driver_factory=driver.factory)
        self.assertEqual(result["state"], "recovered")
        self.assertEqual(driver.state, {"nodes": [before_reference], "edges": []})

    def test_incomplete_evidence_or_wrong_scope_or_edges_rejected_before_connecting(self):
        mutations = [
            lambda r: r.pop("source_ids"),
            lambda r: r.update(source_ids=[]),
            lambda r: r.update(source_ids=["not-in-patch"]),
            lambda r: r.update(source_ids=["source-1", "source-1"]),
            lambda r: r.update(scope="approve-entire-node"),
            lambda r: r.update(reference_id="another-reference"),
            lambda r: r.update(reviewed_by="Clinical reviewer"),
            lambda r: r.update(reviewed_by="AI evidence review: "),
            lambda r: r.update(reviewed_at="not-a-date"),
            lambda r: r.update(reviewed_at=None),
            lambda r: r.update(source_locator=" "),
            lambda r: r.update(evidence_reference=""),
            lambda r: r.update(expected_properties_sha256="invalid"),
            lambda r: r.update(expected_labels=["Function"]),
            lambda r: r.update(expected_labels=["BlinkKGv1", "Function", "Ingredient"]),
            lambda r: r.update(expected_labels=["BlinkKGv1", "Function", "Function"]),
            lambda r: r.update(edge_ids=[]),
            lambda r: r.update(edge_ids=["different-edge"]),
            lambda r: r.update(edge_ids=["edge-1", "different-edge"]),
            lambda r: r.update(clinical_approval=True),
        ]
        for change in mutations:
            data, _ = pending_fixture()
            change(data["existing_node_references"][0]["reference_review"])
            with self.subTest(change=change):
                with self.assertRaises(ValueError):
                    writer.apply(data)  # Validation must fail before importing/configuring a DB.

    def test_review_never_permits_rejected_draft_or_unbound_pending_reference(self):
        for status in ("rejected", "verified", "approved", "draft"):
            data, _ = pending_fixture()
            data["existing_node_references"][0]["expected_properties"]["review_status"] = status
            with self.subTest(status=status), self.assertRaises(ValueError):
                writer.validate(data)
        data, _ = pending_fixture()
        data["existing_node_references"][0].pop("reference_review")
        with self.assertRaises(ValueError):
            writer.validate(data)
        for change in (
            lambda p: p.update(publication_status="draft"),
            lambda p: p.pop("entity_type"),
            lambda p: p.update(source_ids=[]),
        ):
            data, _ = pending_fixture()
            change(data["existing_node_references"][0]["expected_properties"])
            with self.assertRaises(ValueError):
                writer.validate(data)

    def test_any_reference_property_or_label_drift_fails_before_writes(self):
        changes = [
            lambda p: p.update(id="wrong-id"),
            lambda p: p.update(review_status="verified"),
            lambda p: p.update(publication_status="draft"),
            lambda p: p.update(description="Changed after review"),
            lambda p: p.update(owner_note="Changed by B after snapshot"),
            lambda p: p.pop("owner_note"),
            lambda p: p.update(added_after_review="New field"),
            lambda p: p.update(aliases=["Changed meaning"]),
        ]
        for change in changes:
            data, existing = pending_fixture()
            changed = deepcopy(existing)
            change(changed)
            graph = FakeGraph()
            graph.state["nodes"][existing["id"]] = changed
            before = deepcopy(graph.state)
            with fake_repository(graph), self.assertRaises(RuntimeError):
                writer.apply(data)
            self.assertEqual(graph.write_attempts, 0)
            self.assertEqual(graph.state, before)
        data, existing = pending_fixture()
        graph = FakeGraph()
        graph.state["nodes"][existing["id"]] = deepcopy(existing)
        graph.reference_labels[existing["id"]] = ["BlinkKGv1", "Function", "ExtraLabel"]
        with fake_repository(graph), self.assertRaisesRegex(RuntimeError, "label snapshot"):
            writer.apply(data)
        self.assertEqual(graph.write_attempts, 0)
        with self.assertRaisesRegex(ValueError, "label snapshot"):
            writer.validate_reference_identity(data["existing_node_references"][0], existing)

    def test_legacy_approved_reference_stays_compatible_and_full_snapshot_is_exact(self):
        data, existing = sample_reference_patch()
        writer.validate(data)
        writer.validate_reference_identity(data["existing_node_references"][0], existing)
        self.assertEqual(writer.reference_properties_fingerprint({"b": ["x"], "a": 1}),
                         writer.reference_properties_fingerprint({"a": 1, "b": ["x"]}))
        self.assertNotEqual(writer.reference_properties_fingerprint({"a": 1}),
                            writer.reference_properties_fingerprint({"a": 1, "missing": None}))


if __name__ == "__main__":
    unittest.main()
