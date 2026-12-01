"""Bounded ownership/evidence regression; no sockets, models, or databases."""
from copy import deepcopy
import json
from pathlib import Path
import signal
import socket
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import build_topic_a_candidate as builder


class TopicACandidateTests(unittest.TestCase):
    def setUp(self):
        self.no_network = patch.object(socket, "socket", side_effect=AssertionError("network forbidden"))
        self.no_network.start()
        self.addCleanup(self.no_network.stop)
        self.baseline, self.digest = builder.read(builder.BASELINE)
        self.ownership, _ = builder.read(builder.OWNERSHIP)
        self.proposals = [builder.read(p)[0] for p in builder.PROPOSALS]

    def assemble(self):
        return builder.assemble(self.baseline, self.digest, self.ownership, self.proposals)

    def test_checked_in_delta_preserves_owners_limits_and_pending_state(self):
        before = deepcopy(self.baseline)
        candidate, normalized, report, markdown = builder.build()
        self.assertEqual(candidate, json.loads(builder.CANDIDATE.read_text()))
        self.assertEqual(normalized, json.loads(builder.NORMALIZED.read_text()))
        self.assertEqual(markdown, builder.DOCUMENT.read_text())
        self.assertEqual((report["new_nodes"], report["new_edges"]), (6, 14))
        self.assertEqual(set(candidate["ownership"]["cross_owner_targets"]),
                         {"care_gentle_noncomedogenic_routine", "need_hydration"})
        self.assertEqual(self.baseline, before)
        self.assertTrue(all(e["evidence_status"] == "needs-review" and e["attributes"]["scope_limits"] for e in normalized["edges"]))
        hydration = next(e for e in normalized["edges"] if e["source"] == "ingredient_salicylic_acid_curated")
        self.assertEqual(hydration["relation"], "RELEVANT_TO_CARE")
        self.assertFalse(any(e["relation"] == "HAS_TRIGGER" and e["target"] == "trigger_sunlight" for e in normalized["edges"]))
        for n in normalized["nodes"]:
            if n["id"] in {p["id"] for p in candidate["proposed_nodes"]}:
                self.assertEqual((n["review_status"], n["publication_status"]), ("needs-review", "draft"))
                self.assertEqual(n["attributes"]["owner"], "A")
                self.assertIn(n["attributes"]["work_package"], {"A1", "A2"})

    def test_new_owner_registration_and_reserved_b_names_are_enforced(self):
        node = self.proposals[0]["proposed_nodes"][0]
        node["owner"] = "B"
        with self.assertRaisesRegex(ValueError, "not registered to A"):
            self.assemble()
        node["owner"] = "A"
        node["name"] = self.ownership["reserved_candidate_nodes"][0]["name"]
        with self.assertRaisesRegex(ValueError, "name/alias needs reconciliation"):
            self.assemble()

    def test_wrong_owner_or_existing_node_identity_is_rejected(self):
        edge = self.proposals[0]["proposed_edges"][0]
        original = edge["source"]
        edge["source"] = "concern_dry_flaky_skin"
        with self.assertRaisesRegex(ValueError, "B-owned"):
            self.assemble()
        edge["source"] = original
        self.proposals[0]["proposed_nodes"][0]["id"] = "symptom_visible_flaking"
        with self.assertRaisesRegex(ValueError, "another owner"):
            self.assemble()

    def test_source_coverage_stale_baseline_and_duplicate_relationship_fail(self):
        original = deepcopy(self.proposals)
        self.proposals[0]["edge_reviews"] = []
        with self.assertRaisesRegex(ValueError, "per-source review"):
            self.assemble()
        self.proposals = deepcopy(original)
        self.proposals[0]["baseline_sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "baseline changed"):
            self.assemble()
        self.proposals = deepcopy(original)
        duplicate = deepcopy(self.proposals[0]["proposed_edges"][0])
        duplicate["id"] = "different-id-same-relationship"
        self.proposals[0]["proposed_edges"].append(duplicate)
        with self.assertRaisesRegex(ValueError, "duplicates"):
            self.assemble()

    def test_all_candidate_centers_expand_with_correct_direction_without_public_promotion(self):
        from audit_knowledge_neighborhood import seed, view, reviewed_graph
        repository = seed.KnowledgeSeedRepository(builder.NORMALIZED)
        document = json.loads(builder.NORMALIZED.read_text())
        for node in document["nodes"]:
            with self.subTest(center=node["id"]):
                graph = repository.neighborhood(node["id"], depth=1, limit=120)
                projected = view.apply_graph_view(graph, expandable_edge_limit=30)
                expected = {e["id"] for e in document["edges"] if node["id"] in (e["source"], e["target"])}
                self.assertEqual({e["id"] for e in projected["edges"]}, expected)
                for edge in projected["edges"]:
                    direction = "outgoing" if edge["source"] == node["id"] else "incoming"
                    self.assertEqual(edge["direction_from_center"], direction)
                    self.assertTrue(edge["display_label_zh"])
                    self.assertEqual(edge["evidence_status"], "needs-review")
                # Passing a typed preview is not permission to publish candidate claims.
                self.assertFalse(reviewed_graph(graph)["edges"])


if __name__ == "__main__":
    signal.signal(signal.SIGALRM, lambda *_: (_ for _ in ()).throw(TimeoutError("offline budget exceeded")))
    signal.alarm(10)
    unittest.main()
