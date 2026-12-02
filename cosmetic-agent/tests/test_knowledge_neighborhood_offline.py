"""Bounded stdlib tests of real pure graph functions; no app/model/DB imports."""

from copy import deepcopy
import importlib.util
import json
from pathlib import Path
import signal
import socket
import tempfile
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("neighborhood_audit", ROOT / "scripts/audit_knowledge_neighborhood.py")
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)


def deny_network(*args, **kwargs):
    raise AssertionError("Network prohibited in neighborhood audit")


def node(identifier, kind):
    return {"id": identifier, "name": identifier, "type": kind}


def edge(relation, source="center", target="other", identifier="e"):
    return {"id": identifier, "source": source, "target": target, "relation": relation,
            "evidence_status": "verified", "source_ids": ["fixture-reviewed-source"],
            "source_locator": "offline fixture only", "evidence_reference": "offline fixture only",
            "reviewed_at": "2026-11-30"}


def graph(kind="SkinConcern", other_kind="Symptom", relation="HAS_SYMPTOM", incoming=False):
    center, other = node("center", kind), node("other", other_kind)
    relation_edge = edge(relation, *(('other', 'center') if incoming else ('center', 'other')))
    return {"center": center, "nodes": [center, other], "edges": [relation_edge]}


REPRESENTATIVE_CONTRACTS = {
    "SkinConcern": ("HAS_SYMPTOM", "Symptom", False),
    "Symptom": ("HAS_SYMPTOM", "SkinConcern", True),
    "Trigger": ("HAS_TRIGGER", "SkinConcern", True),
    "SafetyWarning": ("REQUIRES_CAUTION", "SkinConcern", True),
    "CareNeed": ("REQUIRES_FUNCTION", "Function", False),
    "Function": ("HAS_FUNCTION", "Ingredient", True),
    "Ingredient": ("HAS_FUNCTION", "Function", False),
    "IngredientCategory": ("BELONGS_TO_CATEGORY", "Ingredient", True),
    "DrugActiveIngredient": ("ACTIVE_IN", "DrugProduct", False),
    "DrugProduct": ("ACTIVE_IN", "DrugActiveIngredient", True),
    "AliasTerm": ("MAY_REFER_TO", "DrugActiveIngredient", False),
    "ConcernCategory": ("BELONGS_TO_CATEGORY", "SkinConcern", True),
    "RiskRule": ("APPLIES_TO_RULE", "Ingredient", True),
    "ApprovedIndication": ("HAS_APPROVED_INDICATION", "DrugProduct", True),
    "Manufacturer": ("MANUFACTURED_BY", "DrugProduct", True),
    "DrugClass": ("BELONGS_TO_DRUG_CLASS", "DrugProduct", True),
    "Category": ("BELONGS_TO_CATEGORY", "Product", True),
    "Product": ("CONTAINS", "Ingredient", False),
}


class NeighborhoodTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with patch.object(socket, "socket", side_effect=deny_network), patch.object(socket, "create_connection", side_effect=deny_network):
            cls.repository = audit.seed.KnowledgeSeedRepository(audit.SNAPSHOT)
            cls.report = audit.build_report()

    def setUp(self):
        for name in ("socket", "create_connection"):
            guard = patch.object(socket, name, side_effect=deny_network)
            guard.start()
            self.addCleanup(guard.stop)

    def assert_complete(self, result):
        ids = {n["id"] for n in result["nodes"]}
        self.assertIn(result["center"]["id"], ids)
        for relation in result["edges"]:
            self.assertTrue({relation["source"], relation["target"]}.issubset(ids))

    def test_edge_limit_includes_last_neighbor_at_both_depths(self):
        data = {"nodes": [node("a", "SkinConcern"), node("b", "Symptom"), node("c", "CareNeed")],
                "edges": [edge("HAS_SYMPTOM", "a", "b", "ab"), edge("RELEVANT_TO_CARE", "b", "c", "bc")]}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "knowledge_neighborhood_fixture.json"
            path.write_text(json.dumps(data))
            repository = audit.seed.KnowledgeSeedRepository(path)
            for depth, limit, expected_ids in [(1, 1, {"a", "b"}), (2, 1, {"a", "b"}), (2, 2, {"a", "b", "c"})]:
                with self.subTest(depth=depth, limit=limit):
                    result = repository.neighborhood("a", depth=depth, limit=limit)
                    self.assertEqual({n["id"] for n in result["nodes"]}, expected_ids)
                    self.assertEqual(len(result["edges"]), limit)
                    self.assert_complete(result)

    def test_all_snapshot_centers_have_complete_bounded_depth_one_graphs(self):
        for identifier in self.repository.nodes:
            with self.subTest(center=identifier):
                result = self.repository.neighborhood(identifier, depth=1, limit=60)
                self.assert_complete(result)
                self.assertTrue(all(identifier in (e["source"], e["target"]) for e in result["edges"]))
                self.assert_complete(audit.filter_graph(result))
                self.assert_complete(audit.filter_graph(audit.reviewed_graph(result)))

    def test_cloud_evidence_required_fields_are_enforced(self):
        baseline = graph()
        self.assertEqual(len(audit.reviewed_graph(baseline)["edges"]), 1)
        mutations = {"source_ids": [], "source_locator": " ", "evidence_reference": "",
                     "reviewed_at": "not-a-date", "evidence_status": "needs-review", "id": ""}
        for field, value in mutations.items():
            candidate = deepcopy(baseline)
            candidate["edges"][0][field] = value
            with self.subTest(field=field):
                self.assertEqual(audit.reviewed_graph(candidate)["edges"], [])

    def test_cloud_and_pipeline_relation_policy_are_distinct(self):
        candidate = graph("Ingredient", "SkinConcern", "RELATED_CONCERN")
        self.assertEqual(len(audit.filter_graph(candidate)["edges"]), 1)
        self.assertEqual(audit.reviewed_graph(candidate)["edges"], [])
        for relation in ("MAY_CAUSE", "SUPPORT_WITH"):
            self.assertEqual(audit.filter_graph(graph("Ingredient", "SkinConcern", relation))["edges"], [])

    def test_ambiguous_alias_keeps_candidates_instead_of_silent_canonicalization(self):
        terms = self.report["alias_terms"]
        self.assertTrue(terms)
        for term in terms:
            with self.subTest(alias=term["name"]):
                self.assertTrue(term["ambiguous"])
                self.assertEqual(term["search_result_ids"][0], term["id"])
                candidate = audit.filter_graph(self.repository.neighborhood(term["id"], depth=1))
                self.assertGreaterEqual(len(candidate["edges"]), 2)
                self.assertTrue(all(e["relation"] == "MAY_REFER_TO" for e in candidate["edges"]))

    def test_unambiguous_alias_canonicalizes_and_normalizes_without_translation(self):
        data = {"nodes": [node("alias", "AliasTerm"), node("canonical", "Ingredient")],
                "edges": [edge("ALIAS_OF", "alias", "canonical")]}
        data["nodes"][0].update(name="ＢＨＡ", aliases=["BHA"])
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "knowledge_neighborhood_alias.json"
            path.write_text(json.dumps(data))
            repository = audit.seed.KnowledgeSeedRepository(path)
            self.assertEqual(repository.search(" bha ")[0]["id"], "canonical")
            self.assertEqual(repository.search("不存在的詞"), [])

    def test_existing_edges_are_visible_from_previously_missing_profiles(self):
        cases = [graph("SkinConcern", "Function", "REQUIRES_FUNCTION"),
                 graph("Ingredient", "SkinConcern", "REQUIRES_CAUTION", True),
                 graph("DrugProduct", "AliasTerm", "MAY_REFER_TO", True)]
        for candidate in cases:
            with self.subTest(kind=candidate["center"]["type"]):
                result = audit.filter_graph(audit.reviewed_graph(candidate))
                self.assertEqual(len(result["edges"]), 1)
                projected = result["edges"][0]
                self.assertEqual(projected["source"], candidate["edges"][0]["source"])
                self.assertEqual(projected["target"], candidate["edges"][0]["target"])
                if projected["direction_from_center"] == "incoming":
                    self.assertEqual(projected["display_label_zh"], projected["inverse_label_zh"])

    def test_related_concern_inverse_does_not_call_a_concern_an_ingredient(self):
        candidate = graph("SkinConcern", "SkinConcern", "RELATED_CONCERN", True)
        self.assertEqual(audit.filter_graph(candidate)["edges"][0]["display_label_zh"], "相關膚況")
        candidate["nodes"][1]["type"] = "Ingredient"
        self.assertEqual(audit.filter_graph(candidate)["edges"][0]["display_label_zh"], "相關成分")

    def test_retinol_caution_remains_a_warning_from_both_endpoints(self):
        relation = next(e for e in self.repository.edges if e["id"] == "dry-flaky-skin-caution-retinol")
        for identifier in (relation["source"], relation["target"]):
            result = audit.filter_graph(self.repository.neighborhood(identifier, depth=1))
            projected = next(e for e in result["edges"] if e["id"] == relation["id"])
            self.assertEqual(projected["display_group"], "注意事項")
            self.assertEqual(projected["relation_label"], "使用／判讀注意")
            self.assertEqual(projected["source"], relation["source"])

    def test_unknown_profile_and_relation_do_not_create_edges(self):
        self.assertEqual(audit.filter_graph(graph("UnknownType"))["edges"], [])
        self.assertEqual(audit.filter_graph(graph(relation="INVENTED_CURE"))["edges"], [])

    def test_report_covers_all_snapshot_types_and_all_profile_types(self):
        self.assertEqual(set(self.report["representative_graphs"]), {n["type"] for n in self.repository.nodes.values()})
        self.assertEqual({p["center_type"] for p in self.report["center_profiles"]}, set(REPRESENTATIVE_CONTRACTS))
        self.assertEqual(sum(row["count"] for row in self.report["relation_matrix"]), len(self.repository.edges))
        self.assertEqual(len(self.report["centers"]), len(self.repository.nodes))


def profile_test(kind, relation, other_kind, incoming):
    def check(self):
        candidate = graph(kind, other_kind, relation, incoming)
        result = audit.filter_graph(candidate)
        self.assertEqual(len(result["edges"]), 1)
        projected = result["edges"][0]
        self.assertEqual(projected["direction_from_center"], "incoming" if incoming else "outgoing")
        self.assertEqual(projected["source"], candidate["edges"][0]["source"])
        self.assertEqual(projected["target"], candidate["edges"][0]["target"])
        self.assertEqual(projected["display_label_zh"], projected["inverse_label_zh"] if incoming else projected["label_zh"])
        self.assert_complete(result)
        # A relation outside the center profile is filtered, never replaced.
        candidate["edges"][0]["relation"] = "INVENTED_CURE"
        self.assertEqual(audit.filter_graph(candidate)["edges"], [])
    return check


for kind, specification in REPRESENTATIVE_CONTRACTS.items():
    setattr(NeighborhoodTests, "test_profile_" + kind, profile_test(kind, *specification))


if __name__ == "__main__":
    signal.signal(signal.SIGALRM, lambda *args: (_ for _ in ()).throw(TimeoutError("30-second offline bound")))
    signal.alarm(30)
    result = unittest.main(exit=False)
    if result.result.wasSuccessful():
        audit.write_report(NeighborhoodTests.report)
    raise SystemExit(not result.result.wasSuccessful())
