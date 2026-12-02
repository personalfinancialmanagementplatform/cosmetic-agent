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
        self.assertEqual((report["new_nodes"], report["new_edges"]), (31, 52))
        self.assertEqual(report["candidate_edges_by_package"], {"A1": 23, "A2": 11, "A3": 10, "A4": 5, "A5": 3})
        self.assertEqual(set(candidate["ownership"]["cross_owner_targets"]),
                         {"care_gentle_noncomedogenic_routine", "need_hydration", "symptom_burning_stinging"})
        self.assertEqual(self.baseline, before)
        self.assertTrue(all(e["evidence_status"] == "needs-review" and e["attributes"]["scope_limits"] for e in normalized["edges"]))
        hydration = next(e for e in normalized["edges"] if e["id"] == "topic-a-salicylic-care-hydration")
        self.assertEqual(hydration["relation"], "RELEVANT_TO_CARE")
        solar_triggers = [e for e in normalized["edges"] if e["relation"] == "HAS_TRIGGER" and e["target"] == "trigger_sunlight"]
        self.assertEqual([e["source"] for e in solar_triggers], ["concern_sunburn"])
        self.assertEqual(solar_triggers[0]["attributes"]["label"], "過量日曬紫外線暴露")
        for n in normalized["nodes"]:
            if n["id"] in {p["id"] for p in candidate["proposed_nodes"]}:
                self.assertEqual((n["review_status"], n["publication_status"]), ("needs-review", "draft"))
                self.assertEqual(n["attributes"]["owner"], "A")
                self.assertIn(n["attributes"]["work_package"], {"A1", "A2", "A3", "A4", "A5"})

    def test_new_topic_relationships_preserve_meaning_and_evidence_limits(self):
        document = json.loads(builder.NORMALIZED.read_text())
        nodes = {n["id"]: n for n in document["nodes"]}
        pairs = {
            "HAS_SYMPTOM": ({"SkinConcern"}, {"Symptom"}),
            "HAS_TRIGGER": ({"SkinConcern"}, {"Trigger"}),
            "REQUIRES_CAUTION": ({"SkinConcern", "Ingredient", "DrugActiveIngredient"}, {"SafetyWarning"}),
            "RELEVANT_TO_CARE": ({"SkinConcern", "Ingredient"}, {"CareNeed"}),
        }
        # Candidate-only contract, not a universal graph taxonomy whitelist.
        for edge in document["edges"]:
            with self.subTest(edge=edge["id"]):
                source_types, target_types = pairs[edge["relation"]]
                self.assertIn(nodes[edge["source"]]["type"], source_types)
                self.assertIn(nodes[edge["target"]]["type"], target_types)
                self.assertTrue(edge["attributes"]["scope_limits"])
        outgoing = lambda center: {e["relation"] for e in document["edges"] if e["source"] == center}
        self.assertEqual(outgoing("concern_sunburn"), {"HAS_SYMPTOM", "RELEVANT_TO_CARE", "REQUIRES_CAUTION", "HAS_TRIGGER"})
        for center in ("concern_skin_aging_appearance", "concern_oily_skin_appearance"):
            self.assertEqual(outgoing(center), {"HAS_SYMPTOM", "RELEVANT_TO_CARE"})
        retinol = [e for e in document["edges"] if e["source"] == "ingredient_retinol"]
        self.assertEqual({e["relation"] for e in retinol}, {"REQUIRES_CAUTION", "RELEVANT_TO_CARE"})
        self.assertTrue(any("tretinoin" in limit for e in retinol for limit in e["attributes"]["scope_limits"]))

    def test_new_topics_resolve_aliases_and_keep_diagnostic_limits(self):
        from audit_knowledge_neighborhood import seed
        repository = seed.KnowledgeSeedRepository(builder.NORMALIZED)
        for alias, expected in (("毛孔粗大", "concern_visible_facial_pores"),
                                ("黃褐斑", "concern_melasma"),
                                ("ＭＥＬＡＳＭＡ", "concern_melasma")):
            with self.subTest(alias=alias):
                self.assertEqual(repository.search(alias)[0]["id"], expected)
        melasma = repository.neighborhood("concern_melasma", depth=1, limit=30)
        self.assertEqual({e["target"] for e in melasma["edges"]}, {
            "symptom_patchy_darker_skin", "need_uv_protection",
            "care_melasma_visible_light_protection", "warning_pigment_changes_need_assessment"})
        visible_light = next(e for e in melasma["edges"] if e["id"] == "topic-a-melasma-visible-light-protection")
        self.assertTrue(any("螢幕" in limit for limit in visible_light["scope_limits"]))
        pores = repository.neighborhood("concern_visible_facial_pores", depth=1, limit=30)
        self.assertFalse(any(e["relation"] in {"TREATS", "HAS_SYMPTOM", "HAS_TRIGGER"} for e in pores["edges"]))
        self.assertIn("warning_pore_exfoliation_suitability", {n["id"] for n in pores["nodes"]})

    def test_drug_precautions_keep_active_ingredient_and_route_distinct(self):
        document = json.loads(builder.NORMALIZED.read_text())
        edges = [e for e in document["edges"] if e["attributes"]["work_package"] == "A5"]
        self.assertEqual(len(edges), 3)
        self.assertEqual({e["source"] for e in edges}, {"drug_active_tretinoin", "drug_active_adapalene_curated"})
        self.assertTrue(all(e["relation"] == "REQUIRES_CAUTION" for e in edges))
        self.assertEqual(len({e["target"] for e in edges}), 3)
        self.assertTrue(all(e["evidence_status"] == "needs-review" for e in edges))
        self.assertFalse({"ingredient_retinol", "drug_active_isotretinoin"} & {e["source"] for e in edges})

    def test_remaining_concerns_do_not_turn_appearance_into_diagnosis(self):
        document = json.loads(builder.NORMALIZED.read_text())
        edges = {e["id"]: e for e in document["edges"]}
        assessment = edges["topic-a-severe-acne-seek-assessment"]
        self.assertEqual((assessment["relation"], assessment["target"]),
                         ("REQUIRES_CAUTION", "warning_acne_persistent_or_deep_seek_assessment"))
        self.assertTrue(any("分級" in limit for limit in assessment["attributes"]["scope_limits"]))
        pigment = edges["topic-a-post-acne-pigmentation-flat-pigmented-spot"]
        self.assertEqual((pigment["source"], pigment["relation"], pigment["target"]),
                         ("concern_post_acne_pigmentation", "HAS_SYMPTOM", "symptom_flat_post_acne_pigmented_spot"))
        self.assertTrue(any("肝斑" in limit for limit in pigment["attributes"]["scope_limits"]))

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
