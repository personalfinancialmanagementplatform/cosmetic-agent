"""Offline checks for source binding and the separate draft preview artifact."""
import hashlib
from copy import deepcopy
from html.parser import HTMLParser
import json
from pathlib import Path
import signal
import socket
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
with patch.object(socket, "create_connection", side_effect=AssertionError("network prohibited")):
    import build_knowledge_demo as builder
    import knowledge_data_sources as source_helpers


class Elements(HTMLParser):
    def __init__(self):
        super().__init__(); self.tags = []; self.text = []
    def handle_starttag(self, tag, attrs): self.tags.append((tag, dict(attrs)))
    def handle_data(self, data): self.text.append(data)


class DemoBuildTests(unittest.TestCase):
    def setUp(self):
        for name in ("socket", "create_connection"):
            guard = patch.object(socket, name, side_effect=AssertionError("network prohibited"))
            guard.start()
            self.addCleanup(guard.stop)

    def test_evidence_hold_rejects_changed_review_and_unknown_records(self):
        snapshot = json.loads(builder.SNAPSHOT.read_text())
        holds = json.loads(builder.EVIDENCE_HOLDS.read_text())
        baseline = hashlib.sha256(builder.SNAPSHOT.read_bytes()).hexdigest()
        review = hashlib.sha256(builder.EVIDENCE_REVIEW.read_bytes()).hexdigest()
        with self.assertRaisesRegex(ValueError, "changed baseline/review"):
            builder.validate_evidence_holds(snapshot, holds, baseline, "0" * 64)
        holds["withheld_edges"][0]["edge_id"] = "unknown-edge"
        with self.assertRaisesRegex(ValueError, "unknown record"):
            builder.validate_evidence_holds(snapshot, holds, baseline, review)

    def test_evidence_hold_removes_both_directions_and_description_without_promoting_candidates(self):
        bundle = builder.build()
        holds = json.loads(builder.EVIDENCE_HOLDS.read_text())
        blocked = {item["edge_id"] for item in holds["withheld_edges"]}
        self.assertEqual(len(blocked), 2)
        self.assertEqual(bundle, json.loads(builder.OUTPUT.read_text()))
        for graph in bundle["graphs"].values():
            self.assertFalse(blocked.intersection(edge["id"] for edge in graph["edges"]))
            for node in graph["nodes"]:
                if node["id"] in holds["withheld_node_descriptions"]:
                    self.assertEqual(node["description"], "")
        self.assertEqual({edge["id"] for edge in bundle["graphs"]["ingredient_retinol"]["edges"]},
                         {"dry-flaky-skin-caution-retinol"})
        self.assertFalse(bundle["graphs"]["concern_seborrheic_dermatitis"]["edges"])
        self.assertGreater(len(bundle["graphs"]["concern_closed_comedones"]["edges"]), 2)
        self.assertGreater(len(bundle["graphs"]["ingredient_salicylic_acid_curated"]["edges"]), 2)
        self.assertGreater(len(bundle["graphs"]["concern_dry_flaky_skin"]["edges"]), 2)
        care = json.loads(builder.CLEANSING_CANDIDATE.read_text())["proposed_edges"][0]
        self.assertEqual(care["evidence_status"], "needs-review")
        self.assertFalse(any(care["id"] == edge["id"] for graph in bundle["graphs"].values() for edge in graph["edges"]))

    def draft_inputs(self):
        raw = builder.CANDIDATE.read_bytes()
        return (json.loads(raw), json.loads(builder.CANDIDATE_REVIEW.read_text()),
                hashlib.sha256(builder.SNAPSHOT.read_bytes()).hexdigest(), hashlib.sha256(raw).hexdigest())

    def test_review_badge_rejects_stale_candidate_or_baseline(self):
        candidate, review, baseline_hash, candidate_hash = self.draft_inputs()
        builder.validate_candidate_preview(candidate, review, baseline_hash, candidate_hash)
        for actual_baseline, actual_candidate in [("0" * 64, candidate_hash), (baseline_hash, "0" * 64)]:
            with self.assertRaisesRegex(ValueError, "stale"):
                builder.validate_candidate_preview(candidate, review, actual_baseline, actual_candidate)

    def test_review_badge_rejects_same_size_reversed_or_retyped_graph(self):
        candidate, review, baseline_hash, candidate_hash = self.draft_inputs()
        changed = deepcopy(candidate)
        edge = changed["proposed_edges"][0]
        edge["source"], edge["target"] = edge["target"], edge["source"]
        with self.assertRaisesRegex(ValueError, "endpoints/directions"):
            builder.validate_candidate_preview(changed, review, baseline_hash, candidate_hash)
        changed = deepcopy(candidate); changed["proposed_edges"][0]["relation"] = "DIAGNOSES"
        with self.assertRaisesRegex(ValueError, "endpoints/directions"):
            builder.validate_candidate_preview(changed, review, baseline_hash, candidate_hash)

    def test_review_badge_requires_each_edge_review_and_pending_status(self):
        candidate, review, baseline_hash, candidate_hash = self.draft_inputs()
        review["edge_reviews"].pop()
        with self.assertRaisesRegex(ValueError, "matching supported"):
            builder.validate_candidate_preview(candidate, review, baseline_hash, candidate_hash)
        candidate["review_status"] = "verified"
        with self.assertRaisesRegex(ValueError, "explicitly pending"):
            builder.validate_candidate_preview(candidate, review, baseline_hash, candidate_hash)

    def test_source_bindings_are_not_guessed_from_mismatched_arrays(self):
        snapshot = {"nodes": [{"id": "n", "source_ids": ["a", "b"],
                               "evidence_urls": ["https://example.test/a"]}], "edges": []}
        self.assertEqual(source_helpers.source_catalog(snapshot, {"sources": []}), {})

    def test_source_links_reject_credentials_and_non_https(self):
        for value in ["https://user:secret@example.test/", "javascript:alert(1)", "http://example.test", "https://example.test/a b"]:
            self.assertIsNone(source_helpers.public_url(value))

    def test_candidate_preview_is_accessible_and_explicitly_not_published(self):
        parser = Elements(); parser.feed(builder.candidate_preview())
        content = "".join(parser.text)
        self.assertIn("尚未正式發布", content)
        self.assertIn("自動來源複核不等於醫療專業簽核", content)
        self.assertIn("不能據此確診", content)
        self.assertEqual(sum(tag == "tr" for tag, _ in parser.tags), 5)
        self.assertFalse(any(tag in {"script", "iframe"} for tag, _ in parser.tags))
        self.assertTrue(any(tag == "svg" and attrs.get("aria-label") for tag, attrs in parser.tags))
        links = [attrs["href"] for tag, attrs in parser.tags if tag == "a" and attrs.get("target") == "_blank"]
        self.assertEqual(len(links), 6)
        self.assertTrue(all(link.startswith("https://www.aad.org/") for link in links))
        self.assertIn("新增照護候選", content)
        self.assertIn("不將本自我照護頁建議擴及嬰兒", content)

    def test_built_bundle_pins_original_snapshot_and_leaves_candidates_pending(self):
        bundle = json.loads(builder.OUTPUT.read_text())
        self.assertEqual(bundle["sourceHash"], hashlib.sha256(builder.SNAPSHOT.read_bytes()).hexdigest())
        candidate = json.loads((ROOT / "data/knowledge_audits/symptom_enrichment_candidate_2026-11-30.json").read_text())
        self.assertEqual(candidate["review_status"], "needs-review")
        self.assertIsNone(candidate["reviewer"])
        self.assertTrue(all(node["id"] not in bundle["graphs"] for node in candidate["proposed_nodes"]))
        self.assertEqual(len(bundle["sources"]), 34)
        self.assertIn("aad-rosacea-symptoms-2026", bundle["sources"])
        self.assertFalse(bundle["regulatoryVerification"]["individualRecordsVerified"])
        self.assertEqual(len(bundle["regulatoryVerification"]["unverifiedNodeIds"]), 4)


if __name__ == "__main__":
    signal.signal(signal.SIGALRM, lambda *_: (_ for _ in ()).throw(TimeoutError("offline budget exceeded")))
    signal.alarm(10)
    unittest.main()
