"""Bounded offline version drift checks, without sockets or database drivers."""
from copy import deepcopy
from pathlib import Path
import signal
import socket
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import compare_aura_knowledge_export as audit


def fixture():
    base = {"nodes": [{"id": "a", "type": "SkinConcern", "name": "A", "review_status": "verified", "source_ids": ["s"]},
                      {"id": "b", "type": "CareNeed", "name": "B"}],
            "edges": [{"source": "a", "relation": "RELEVANT_TO_CARE", "target": "b"}]}
    rows = [{"kind": "node", "labels": ["BlinkKGv1", "SkinConcern"], "record": deepcopy(base["nodes"][0])},
            {"kind": "node", "labels": ["BlinkKGv1", "EvidenceSource"], "record": {"id": "s"}},
            {"kind": "edge", "labels": [], "record": {"source": "a", "relation": "SUPPORTED_BY", "target": "s"}}]
    candidate = {"existing_node_ids": ["a", "b"], "proposed_nodes": [{"id": "new"}]}
    return rows, base, candidate


class AuraComparisonTests(unittest.TestCase):
    def setUp(self):
        guard = patch.object(socket, "socket", side_effect=AssertionError("network forbidden"))
        guard.start()
        self.addCleanup(guard.stop)

    def test_sources_are_not_entities_and_missing_references_are_explicit(self):
        rows, base, candidate = fixture()
        before = deepcopy((rows, base, candidate))
        result = audit.compare(rows, base, candidate)
        self.assertEqual(result["live_entity_count"], 1)
        self.assertEqual(result["live_evidence_source_count"], 1)
        self.assertEqual(result["live_entity_relationship_count"], 0)
        self.assertEqual(result["missing_candidate_reference_ids"], ["b"])
        self.assertEqual(result["candidate_references_without_explicit_published_status"], ["a"])
        self.assertEqual((rows, base, candidate), before)
        self.assertFalse(result["import_ready"])

    def test_review_drift_and_collisions_do_not_promote_approval(self):
        rows, base, candidate = fixture()
        rows[0]["record"]["review_status"] = "needs-review"
        candidate["proposed_nodes"] = [{"id": "a"}]
        result = audit.compare(rows, base, candidate)
        self.assertEqual(result["unapproved_candidate_reference_ids"], ["a"])
        self.assertEqual(result["new_candidate_identity_collisions"], ["a"])
        self.assertEqual(result["shared_node_field_differences"], [{"id": "a", "fields": ["review_status"]}])

    def test_duplicates_orphans_wrong_namespace_and_truncated_exports_fail(self):
        for variant in range(5):
            rows, base, candidate = fixture()
            if variant == 0:
                rows.append(deepcopy(rows[0]))
            elif variant == 1:
                rows.append(deepcopy(rows[-1]))
            elif variant == 2:
                rows[-1]["record"]["target"] = "missing"
            elif variant == 3:
                rows[0]["labels"] = ["SkinConcern"]
            else:
                rows = [deepcopy(rows[0]) for _ in range(audit.ROW_SENTINEL)]
            with self.subTest(variant=variant), self.assertRaises(ValueError):
                audit.compare(rows, base, candidate)

    def test_matching_snapshot_still_does_not_claim_live_restore_or_deployment(self):
        rows, base, candidate = fixture()
        base["nodes"] = base["nodes"][:1]
        base["edges"] = []
        candidate["existing_node_ids"] = ["a"]
        result = audit.compare(rows, base, candidate)
        self.assertEqual(result["missing_baseline_node_ids"], [])
        self.assertFalse(result["import_ready"])
        self.assertFalse(result["live_restore_verified"])
        self.assertFalse(result["deployment_target_alignment_verified"])


if __name__ == "__main__":
    signal.signal(signal.SIGALRM, lambda *_: (_ for _ in ()).throw(TimeoutError("test exceeded 10 seconds")))
    signal.alarm(10)
    unittest.main()
