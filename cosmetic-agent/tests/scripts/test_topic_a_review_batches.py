"""Bounded offline review-plan contracts; no DB, models, or network."""
from copy import deepcopy
from pathlib import Path
import signal
import socket
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import build_topic_a_candidate as builder
import plan_topic_a_review_batches as planner


class TopicAReviewBatchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.no_network = patch.object(socket, "socket", side_effect=AssertionError("network forbidden"))
        cls.no_network.start()
        cls.addClassCleanup(cls.no_network.stop)
        cls.candidate, _, _, _ = builder.build()
        cls.baseline, cls.baseline_hash = builder.read(builder.BASELINE)
        cls.ownership, cls.ownership_hash = builder.read(builder.OWNERSHIP)
        cls.holds, cls.holds_hash = builder.read(planner.HOLDS)

    def make_plan(self, candidate=None):
        return planner.make_plan(candidate or self.candidate, self.baseline, self.ownership, self.holds,
                                 baseline_sha256=self.baseline_hash, holds_sha256=self.holds_hash,
                                 ownership_sha256=self.ownership_hash)

    def test_every_candidate_edge_and_new_node_is_planned_exactly_once(self):
        plan = self.make_plan()
        batches = plan["batches"]
        self.assertEqual([b["work_package"] for b in batches], list(planner.PACKAGES))
        for field, records in (("edge_ids", self.candidate["proposed_edges"]),
                               ("new_node_ids", self.candidate["proposed_nodes"])):
            planned = [item for batch in batches for item in batch[field]]
            self.assertEqual(len(planned), len(set(planned)))
            self.assertEqual(set(planned), {record["id"] for record in records})

    def test_dependencies_and_source_lists_are_exact_for_each_batch(self):
        new_nodes = {n["id"]: n for n in self.candidate["proposed_nodes"]}
        edges = {e["id"]: e for e in self.candidate["proposed_edges"]}
        baseline_ids = {n["id"] for n in self.baseline["nodes"]}
        previous = set()
        for batch in self.make_plan()["batches"]:
            created = set(batch["new_node_ids"])
            endpoints = {edges[eid][key] for eid in batch["edge_ids"] for key in ("source", "target")}
            self.assertEqual(set(batch["previous_batch_reference_ids"]), endpoints & previous)
            self.assertEqual(set(batch["existing_baseline_reference_ids"]), endpoints & baseline_ids)
            self.assertEqual(created | set(batch["previous_batch_reference_ids"])
                             | set(batch["existing_baseline_reference_ids"]), endpoints)
            expected_sources = {sid for eid in batch["edge_ids"] for sid in edges[eid]["source_ids"]}
            expected_sources |= {sid for nid in created for sid in new_nodes[nid]["source_ids"]}
            self.assertEqual(set(batch["source_ids"]), expected_sources)
            for key in planner.LIMITS:
                self.assertLessEqual(batch["counts"][key], planner.LIMITS[key])
            previous |= created

    def test_later_package_reuses_earlier_warning_without_recreating_it(self):
        candidate = deepcopy(self.candidate)
        shared_warning = "warning_acne_persistent_or_deep_seek_assessment"
        edge = deepcopy(next(e for e in candidate["proposed_edges"] if e["target"] == shared_warning))
        edge.update(id="review-fixture-cross-package-warning", source="concern_post_acne_pigmentation", work_package="A2")
        # Synthetic dependency fixture only; never saved or treated as medical evidence.
        candidate["proposed_edges"].append(edge)
        batches = {b["work_package"]: b for b in self.make_plan(candidate)["batches"]}
        self.assertIn(shared_warning, batches["A1"]["new_node_ids"])
        self.assertIn(shared_warning, batches["A2"]["previous_batch_reference_ids"])
        self.assertNotIn(shared_warning, batches["A2"]["new_node_ids"])

    def test_holds_are_excluded_without_inventing_connecting_edges(self):
        before = deepcopy((self.candidate, self.baseline, self.holds))
        projection = self.make_plan()["review_projection"]
        held = {h["edge_id"] for h in self.holds["withheld_edges"]}
        expected = {e["id"] for e in self.baseline["edges"] + self.candidate["proposed_edges"]} - held
        self.assertEqual(set(projection["edge_ids"]), expected)
        self.assertFalse(set(projection["edge_ids"]) & held)
        self.assertEqual(projection["edges_added_for_connectivity"], 0)
        self.assertIn("function_support_surface_skin_renewal", projection["a_zero_degree_node_ids"])
        self.assertGreater(projection["component_count"], 1)
        self.assertEqual((self.candidate, self.baseline, self.holds), before)

    def test_source_limit_counts_only_used_sources_and_rejects_oversized_batch(self):
        candidate = deepcopy(self.candidate)
        extra = [{"id": f"fixture-source-{i}"} for i in range(planner.LIMITS["sources"] + 1)]
        candidate["sources"].extend(extra)
        original = self.make_plan()["batches"]
        self.assertEqual(self.make_plan(candidate)["batches"], original)
        candidate["proposed_edges"][0]["source_ids"] = [s["id"] for s in extra]
        with self.assertRaisesRegex(ValueError, "exceeds review batch limits"):
            self.make_plan(candidate)

    def test_pending_plan_cannot_be_misreported_as_publication_or_live_rollback(self):
        plan = self.make_plan()
        self.assertFalse(plan["approval"])
        self.assertFalse(plan["publishable"])
        self.assertFalse(plan["approved_writer_patch"])
        self.assertEqual(plan["database_writes"], 0)
        self.assertIn("not a public graph", plan["scope"])
        self.assertEqual(plan["candidate_sha256"], planner.digest(self.candidate))
        self.assertEqual(plan["baseline_sha256"], self.baseline_hash)
        self.assertEqual(plan["evidence_holds_sha256"], self.holds_hash)
        self.assertIn("live-rollback-not-verified", {b["id"] for b in plan["blockers"]})
        candidate = deepcopy(self.candidate)
        candidate["review_status"] = "approved"
        with self.assertRaisesRegex(ValueError, "pending candidates only"):
            self.make_plan(candidate)


if __name__ == "__main__":
    signal.signal(signal.SIGALRM, lambda *_: (_ for _ in ()).throw(TimeoutError("review plan tests exceeded 15 seconds")))
    signal.alarm(15)
    unittest.main()
