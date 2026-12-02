"""Bounded normalization/reader compatibility checks; no DB, network or model."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import signal
import socket
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
with patch.object(socket, "socket", side_effect=AssertionError("network prohibited")), \
     patch.object(socket, "create_connection", side_effect=AssertionError("network prohibited")):
    import normalize_knowledge_data as cleanup
    from audit_knowledge_neighborhood import seed, view, reviewed_graph


class NormalizeKnowledgeTests(unittest.TestCase):
    def setUp(self):
        for name in ("socket", "create_connection"):
            guard = patch.object(socket, name, side_effect=AssertionError("network prohibited"))
            guard.start()
            self.addCleanup(guard.stop)

    def test_candidate_normalization_retains_pending_state_and_existing_context(self):
        baseline = json.loads(cleanup.INPUT.read_text())
        baseline_hash = hashlib.sha256(cleanup.INPUT.read_bytes()).hexdigest()
        for filename in cleanup.CANDIDATES:
            path = ROOT / "data/knowledge_audits" / filename
            raw = path.read_bytes(); candidate = json.loads(raw)
            normalized = cleanup.normalize_candidate(candidate, hashlib.sha256(raw).hexdigest(), str(path.relative_to(ROOT)), baseline, baseline_hash, {})
            origin = normalized["metadata"]["origin_metadata"]
            self.assertEqual(origin["review_status"], "needs-review")
            self.assertIsNone(origin["reviewer"])
            self.assertTrue(all(edge["evidence_status"] == "needs-review" for edge in normalized["edges"]))
            self.assertEqual(set(origin["existing_node_ids"]) | set(origin["proposed_node_ids"]), {node["id"] for node in normalized["nodes"]})
            self.assertEqual(candidate, json.loads(raw))

    def test_candidate_normalization_rejects_changed_baseline_or_invented_approval(self):
        baseline = json.loads(cleanup.INPUT.read_text())
        digest = hashlib.sha256(cleanup.INPUT.read_bytes()).hexdigest()
        path = ROOT / "data/knowledge_audits" / cleanup.CANDIDATES[0]
        candidate = json.loads(path.read_text())
        with self.assertRaisesRegex(ValueError, "baseline changed"):
            cleanup.normalize_candidate(candidate, "fixture", "candidate.json", baseline, "changed", {})
        candidate["proposed_edges"][0]["evidence_status"] = "verified"
        with self.assertRaisesRegex(ValueError, "cannot be promoted"):
            cleanup.normalize_candidate(candidate, "fixture", "candidate.json", baseline, digest, {})

    def node(self):
        return {"id": "n", "kg_id": "n", "type": "Ingredient", "entity_type": "Ingredient", "name": "Example",
                "display_name": "Example", "aliases": ["example", "Second", " second ", ""], "source_ids": ["s", "s"],
                "description": "", "review_status": "needs-review", "properties": {"id": "n", "unknown": {"value": False}},
                "zero": 0}

    def test_equal_mirrors_and_aliases_removed_without_losing_nonempty_fields_or_status(self):
        original = self.node(); before = deepcopy(original); events = []
        result = cleanup.normalize_record(original, "node", events)
        self.assertEqual(original, before)
        self.assertEqual(result["aliases"], ["Second"])
        self.assertEqual(result["source_ids"], ["s"])
        self.assertEqual(result["review_status"], "needs-review")
        self.assertEqual(result["attributes"], {"zero": 0, "unknown": {"value": False}})
        self.assertNotIn("description", result)

    def test_distinct_display_wording_and_properties_are_retained(self):
        original = self.node()
        original["display_name"] = "Distinct display wording"
        original["properties"]["review_status"] = "legacy-status"
        result = cleanup.normalize_record(original, "node", [])
        self.assertEqual(result["attributes"]["display_name"], "Distinct display wording")
        self.assertEqual(result["attributes"]["properties"]["review_status"], "legacy-status")
        self.assertEqual(result["review_status"], "needs-review")

    def test_empty_records_and_exact_duplicates_cleaned_but_conflicting_ids_stop(self):
        original = self.node()
        snapshot = {"metadata": {"node_count": 99}, "nodes": [{}, original, deepcopy(original)], "edges": []}
        normalized, report = cleanup.normalize(snapshot, "fixture", {})
        self.assertEqual(len(normalized["nodes"]), 1)
        self.assertEqual(normalized["metadata"]["node_count"], 1)
        self.assertEqual(normalized["metadata"]["source_reported_counts"]["node_count"], 99)
        self.assertEqual(normalized["sources"], [{"id": "s", "references": [], "resolution_status": "unresolved"}])
        self.assertEqual(report["actions"]["removed_equal_duplicate_record"], 1)
        snapshot["nodes"][-1]["name"] = "Different meaning"
        with self.assertRaisesRegex(ValueError, "conflicting duplicate"):
            cleanup.normalize(snapshot, "fixture", {})

    def test_dangling_or_duplicate_semantic_edges_require_review_instead_of_silent_merging(self):
        snapshot = {"nodes": [self.node()], "edges": [{"id": "e", "source": "n", "target": "missing", "relation": "HAS_FUNCTION", "source_ids": []}]}
        with self.assertRaisesRegex(ValueError, "dangling"):
            cleanup.normalize(snapshot, "fixture", {})
        snapshot["edges"][0]["target"] = "n"
        snapshot["edges"].append({**snapshot["edges"][0], "id": "different-evidence-id"})
        with self.assertRaisesRegex(ValueError, "reconcile evidence"):
            cleanup.normalize(snapshot, "fixture", {})

    def test_real_normalized_data_is_idempotent_and_preserves_all_centers_public_edges_and_alias_lookups(self):
        normalized = json.loads(cleanup.OUTPUT.read_text())
        again, report = cleanup.normalize(normalized, "unused", {})
        self.assertEqual(again, normalized); self.assertEqual(report["events"], [])
        original = seed.KnowledgeSeedRepository(cleanup.INPUT)
        current = seed.KnowledgeSeedRepository(cleanup.OUTPUT)
        self.assertEqual(set(original.nodes), set(current.nodes))
        self.assertEqual(len(current.edges), len(original.edges))
        self.assertEqual(current.status()["node_count"], 65)
        for identifier, original_node in original.nodes.items():
            before = view.apply_graph_view(reviewed_graph(original.neighborhood(identifier, depth=1, limit=120)))
            after = view.apply_graph_view(reviewed_graph(current.neighborhood(identifier, depth=1, limit=120)))
            fields = ("id", "source", "target", "relation", "relation_label", "display_label_zh", "evidence_status", "source_ids")
            project = lambda graph: [{key: edge.get(key) for key in fields} for edge in graph["edges"]]
            self.assertEqual(project(before), project(after), identifier)
            for term in [original_node["name"], *original_node.get("aliases", []), original_node.get("name_en", "")]:
                if term:
                    expected = {node["id"] for node in original.search(term, limit=30)}
                    self.assertEqual(expected, {node["id"] for node in current.search(term, limit=30)}, term)
        self.assertEqual(hashlib.sha256(cleanup.INPUT.read_bytes()).hexdigest(), normalized["metadata"]["source_sha256"])


if __name__ == "__main__":
    signal.signal(signal.SIGALRM, lambda *_: (_ for _ in ()).throw(TimeoutError("offline budget exceeded")))
    signal.alarm(10)
    unittest.main()
