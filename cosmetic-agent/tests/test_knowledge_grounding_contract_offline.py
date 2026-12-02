"""Actual route/grounding methods with synchronous async fakes; no model or I/O."""
from __future__ import annotations
import ast
import copy
from datetime import date
import hashlib
import json
import os
import re
import signal
import socket
import time
import unicodedata
from types import SimpleNamespace
import unittest
from unittest.mock import patch

# Relative imports share one harness under pytest; script execution has no package.
if __package__:
    from . import test_knowledge_interpreter_contract_offline as fixtures
else:
    import test_knowledge_interpreter_contract_offline as fixtures


def finish(coroutine):
    try:
        coroutine.send(None)
    except StopIteration as result:
        return result.value
    finally:
        coroutine.close()
    raise AssertionError("Offline fake unexpectedly scheduled work")


route = {}
fixtures.selected_source("app/api/routes/knowledge_explorer.py", {
    "_COMPARE_MARKERS", "_ORAL_RETINOID_MARKERS", "_compact_query",
    "_mentioned_comparison_terms", "_comparison_terms", "_canonical_single_query",
}, route)


public_evidence = {"deepcopy": copy.deepcopy, "date": date}
fixtures.selected_source("app/repositories/reviewed_cloud_repository.py", {
    "APPROVED_STATUSES", "PUBLIC_RELATIONS", "reviewed_graph",
}, public_evidence)


async def wait_for(awaitable, **kwargs):
    return await awaitable


def explainer(output):
    namespace = {"os": os, "json": json, "re": re, "time": time, "hashlib": hashlib,
        "asyncio": SimpleNamespace(wait_for=wait_for, TimeoutError=TimeoutError),
        "explanation_provider": lambda: "terra", "explanation_model": lambda provider: "fixture-model",
        "reviewed_graph": public_evidence["reviewed_graph"], "apply_graph_view": fixtures.view["apply_graph_view"]}
    fixtures.selected_source("app/services/knowledge_explorer_service.py", {
        "_EXPLANATION_FOCUSES", "_EXPLANATION_SECTION_LABELS", "_EXPLAINER_SYSTEM_PROMPT",
    }, namespace)
    methods = {"explain", "_viewer_context", "_clean_model_text", "_format_sections", "_short_section",
        "_ensure_required_notice", "_relabel_sections", "_sections_from_text", "_citations", "_fallback",
        "_explanation_graph", "_messages", "_evidence", "_explain_with_terra", "_explain_with_taide"}
    tree = ast.parse((fixtures.ROOT / "app/services/knowledge_explorer_service.py").read_text())
    selected = [copy.deepcopy(node) for node in ast.walk(tree)
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in methods]
    assert len(selected) == len(methods)
    module = ast.Module(body=[ast.ImportFrom(module="__future__", names=[ast.alias(name="annotations")], level=0),
        ast.ClassDef(name="Explorer", bases=[], keywords=[], decorator_list=[], body=selected)], type_ignores=[])
    exec(compile(ast.fix_missing_locations(module), "offline_explorer", "exec"), namespace)
    namespace["KnowledgeExplorerService"] = namespace["Explorer"]
    service = namespace["Explorer"]()
    center = fixtures.node("水楊酸", ident="center")
    graph = {"center": center, "nodes": [center, fixtures.node("去角質", "Function", "target")], "edges": [
        {"id": "edge", "source": "center", "target": "target", "relation": "HAS_FUNCTION", "evidence_status": "verified",
         "source_ids": ["fixture-source"], "source_locator": "page 1", "evidence_reference": "fixture-reference", "reviewed_at": "2026-11-30"},
    ]}
    calls = []
    async def graph_read(*args, **kwargs):
        return graph
    async def model_call(*args, **kwargs):
        calls.append({**kwargs, "graph": args[0], "messages": service._messages(
            args[0], viewer_context=kwargs.get("viewer_context"), focus=kwargs.get("focus", "overview"))})
        return output
    class Lock:
        async def __aenter__(self): return self
        async def __aexit__(self, *args): return None
        async def acquire(self): return True
        def release(self): pass
    service._graph_gate = SimpleNamespace(run=graph_read)
    service.neighborhood = lambda *a, **k: graph
    service._explain_with_terra = model_call
    service._cache_lock, service._semaphore = Lock(), Lock()
    service._cache = {}
    return service, graph, calls


class GroundingAndRoute(unittest.TestCase):
    def test_source_hold_filters_both_centers_preserves_caution_and_original_snapshot(self):
        snapshot = json.loads((fixtures.ROOT / "data/knowledge_graph/v1/knowledge_map.json").read_text())
        nodes = {node["id"]: node for node in snapshot["nodes"]}
        held = [edge for edge in snapshot["edges"] if edge["id"] in {
            "retinol-has-function-surface-renewal",
            "concern_seborrheic_dermatitis-relevant_to_care-need_soothing",
        }]
        self.assertEqual(len(held), 2)
        for edge in held:
            for center in [edge["source"], edge["target"]]:
                graph = {"center": nodes[center], "nodes": snapshot["nodes"], "edges": snapshot["edges"]}
                before = copy.deepcopy(graph)
                result = public_evidence["reviewed_graph"](graph)
                self.assertNotIn(edge["id"], {item["id"] for item in result["edges"]})
                self.assertEqual(graph, before)
                if center == "ingredient_retinol":
                    self.assertIn("dry-flaky-skin-caution-retinol", {item["id"] for item in result["edges"]})
                if center == "function_support_surface_skin_renewal":
                    self.assertEqual(result["center"]["description"], "")

    def test_source_hold_explanation_skips_model_when_only_held_evidence_exists(self):
        snapshot = json.loads((fixtures.ROOT / "data/knowledge_graph/v1/knowledge_map.json").read_text())
        nodes = {node["id"]: node for node in snapshot["nodes"]}
        for identifier in ["retinol-has-function-surface-renewal", "concern_seborrheic_dermatitis-relevant_to_care-need_soothing"]:
            service, graph, calls = explainer("must not be requested")
            held = next(edge for edge in snapshot["edges"] if edge["id"] == identifier)
            graph.clear(); graph.update(center=nodes[held["source"]], nodes=[nodes[held["source"]], nodes[held["target"]]], edges=[held])
            result = finish(service.explain(held["source"]))
            self.assertEqual(calls, [])
            self.assertEqual(result["reason"], "no_reviewed_relations")
            self.assertEqual(result["citations"]["edge_ids"], [])

    def test_source_hold_search_does_not_leak_unsubstantiated_function_description(self):
        namespace = {"unicodedata": unicodedata}
        fixtures.selected_source("app/repositories/reviewed_cloud_repository.py", {
            "lookup_key", "is_exact", "ReviewedCloudRepository",
        }, namespace)
        held = fixtures.node("幫助表層肌膚更新", "Function", "function_support_surface_skin_renewal")
        held["description"] = "unsubstantiated description"
        normal = fixtures.node("視黃醇", "Ingredient", "ingredient_retinol")
        repository = SimpleNamespace(curated_search=lambda *a, **k: [held, normal])
        public = namespace["ReviewedCloudRepository"](repository)
        self.assertEqual([node["id"] for node in public.curated_search("視黃醇")], ["ingredient_retinol"])
        self.assertEqual(held["description"], "unsubstantiated description")

    def setUp(self):
        for name in ("socket", "create_connection"):
            guard = patch.object(socket, name, side_effect=AssertionError("Network prohibited"))
            guard.start()
            self.addCleanup(guard.stop)

    def test_route_keeps_conjunction_and_compatibility_questions_intact(self):
        for query in ["BHA和retinol可以搭配嗎", "水楊酸跟A醇能一起用嗎", "BHA與retinol有什麼風險"]:
            self.assertEqual(route["_comparison_terms"](query), [])
            self.assertEqual(route["_canonical_single_query"](query), query)

    def test_route_preserves_explicit_comparison_and_single_alias(self):
        for query in ["BHA跟retinol有什麼差別", "比較BHA和A醇", "BHA vs retinol", "BHA還是retinol"]:
            self.assertEqual(route["_comparison_terms"](query), ["BHA", "retinol"])
        for alias in ["BHA", " bha ", "salicylic acid", "SALICYLIC ACID"]:
            self.assertEqual(route["_canonical_single_query"](alias), "BHA")

    def test_alias_questions_preserve_partners_outside_comparison_vocabulary(self):
        for query in ["BHA和甘油可以一起用嗎", "BHA與阿達帕林可以搭配嗎", "salicylic acid和甘油怎麼搭配"]:
            with self.subTest(query=query):
                self.assertEqual(route["_canonical_single_query"](query), query)

    def test_alias_questions_preserve_safety_and_symptom_context(self):
        for query in ["BHA刺激怎麼辦", "BHA是什麼", "乾肌用BHA後又紅又熱", "salicylic acid洗完很緊怎麼辦"]:
            with self.subTest(query=query):
                self.assertEqual(route["_canonical_single_query"](query), query)

    def pipeline_result(self, result):
        pipeline, _ = fixtures.fixture(fixtures.response([]))
        async def explain(_): return result
        pipeline.explorer.explain = explain
        pipeline.explorer._fallback = lambda graph, reason: {"fallback": True, "reason": reason}
        return finish(pipeline.explain({"center": {"id": "center"}, "nodes": [{"id": "center"}, {"id": "target"}],
                                       "edges": [{"id": "edge"}]}))

    def valid(self):
        return {"node_id": "center", "explanation": "圖譜提供的說明", "citations": {"node_ids": ["center", "target"], "edge_ids": ["edge"]}}

    def test_unknown_or_unrelated_nodes_edges_and_wrong_center_fall_back(self):
        for key, value in [("node_ids", ["center", "invented"]), ("node_ids", ["target"]), ("edge_ids", ["real-but-other-graph-edge"])]:
            item = self.valid(); item["citations"][key] = value
            self.assertEqual(self.pipeline_result(item)["reason"], "relation_policy_violation")
        item = self.valid(); item["node_id"] = "other-center"
        self.assertEqual(self.pipeline_result(item)["reason"], "relation_policy_violation")

    def test_missing_empty_and_nonstring_explanation_fall_back(self):
        for item in [[], {}, {"explanation": " "}, {"explanation": {"text": "fake"}}]:
            self.assertEqual(self.pipeline_result(item)["reason"], "invalid_explanation")

    def test_invalid_citation_structures_fall_back(self):
        for citation in [None, [], {}, {"node_ids": "center", "edge_ids": []}, {"node_ids": ["center"], "edge_ids": [1]}]:
            item = self.valid(); item["citations"] = citation
            self.assertEqual(self.pipeline_result(item)["reason"], "invalid_explanation_citations")

    def test_valid_contained_citations_are_preserved(self):
        item = self.valid()
        self.assertEqual(self.pipeline_result(item), item)

    def test_real_explainer_marks_context_provenance_without_claim_verification(self):
        service, graph, calls = explainer("簡單說｜水楊酸是保養成分。\n重要關聯｜圖譜列有去角質功能。")
        result = finish(service.explain("center"))
        self.assertFalse(result["fallback"])
        self.assertEqual(result["citations"]["edge_ids"], ["edge"])
        self.assertEqual(result["grounding"], {"scope": "supplied_graph_context", "claim_verification": "not_performed"})
        self.assertEqual(len(calls), 1)

    def test_explanation_evidence_requires_public_review_direct_edge_and_profile(self):
        service, graph, _ = explainer("fixture")
        base = graph["edges"][0]
        graph["nodes"].extend([fixtures.node("其他節點", ident="other"), fixtures.node("官方功能", "Function", "official")])
        graph["edges"].extend([
            {**base, "id": "unrelated", "source": "target", "target": "other"},
            {**base, "id": "unknown-relation", "relation": "CURES"},
            {**base, "id": "wrong-profile", "relation": "HAS_SYMPTOM"},
            {**base, "id": "unreviewed", "evidence_status": "needs-review"},
            {**base, "id": "missing-source", "source_ids": []},
            {**base, "id": "official-edge", "target": "official", "evidence_status": "official-regulatory"},
        ])
        graph["data_source"] = {"backend": "json"}
        result = service._explanation_graph(graph)
        self.assertEqual({edge["id"] for edge in result["edges"]}, {"edge", "official-edge"})
        self.assertEqual({node["id"] for node in result["nodes"]}, {"center", "target", "official"})
        self.assertEqual(result["data_source"], {"backend": "json"})
        self.assertEqual(len(graph["edges"]), 7)  # Filtering does not mutate the repository graph.

    def test_direct_explain_prompt_and_citations_use_identical_filtered_edges(self):
        service, graph, calls = explainer("簡單說｜圖譜列有去角質功能。")
        graph["nodes"].append(fixtures.node("其他節點", ident="other"))
        graph["edges"].extend([
            {**graph["edges"][0], "id": "non-center", "source": "target", "target": "other"},
            {**graph["edges"][0], "id": "pending", "evidence_status": "needs-review"},
        ])
        result = finish(service.explain("center"))
        user_prompt = calls[0]["messages"][1]["content"]
        evidence = json.loads(user_prompt.split("supplied_graph_evidence=", 1)[1])
        self.assertEqual([edge["edge_id"] for edge in evidence["relations"]], result["citations"]["edge_ids"])
        self.assertEqual(result["citations"]["edge_ids"], ["edge"])
        self.assertEqual(result["citations"]["node_ids"], ["center", "target"])
        self.assertNotIn("non-center", user_prompt)
        self.assertNotIn("pending", user_prompt)

    def test_legacy_unreviewed_fixture_now_explains_center_without_edge_citation(self):
        legacy = {}
        fixtures.selected_source("tests/test_knowledge_explorer.py", {"FakeRepository"}, legacy)
        service, graph, calls = explainer("簡單說｜維他命C是抗氧化成分。")
        graph.clear()
        graph.update(legacy["FakeRepository"]().neighborhood("n1"))
        graph["edges"][0].update(relation="SUITABLE_FOR_CONCERN", evidence_status="needs-review")
        result = finish(service.explain("n1"))
        self.assertEqual(result["citations"]["node_ids"], ["n1"])
        self.assertEqual(result["citations"]["edge_ids"], [])
        self.assertEqual(calls, [])
        self.assertEqual(result["reason"], "no_reviewed_relations")
        self.assertTrue(result["fallback"])
        self.assertEqual(result["provider"], "graph-fallback")
        self.assertIsNone(result["model"])
        self.assertNotIn("抗氧化", result["explanation"])
        self.assertEqual(result["grounding"]["scope"], "insufficient_reviewed_evidence")

    def test_no_approved_edges_skips_model_and_hides_unreviewed_description(self):
        service, graph, calls = explainer("must never be used")
        graph["edges"] = []
        graph["center"]["description"] = "未審核的療效描述"
        result = finish(service.explain("center"))
        self.assertEqual(calls, [])
        self.assertEqual(result["reason"], "no_reviewed_relations")
        self.assertEqual(result["citations"]["edge_ids"], [])
        self.assertNotIn("未審核的療效描述", result["explanation"])
        self.assertEqual(result["grounding"]["scope"], "insufficient_reviewed_evidence")

    def test_explain_filters_before_provider_cache_and_model_dispatch(self):
        tree = ast.parse((fixtures.ROOT / "app/services/knowledge_explorer_service.py").read_text())
        method = next(node for node in ast.walk(tree) if isinstance(node, ast.AsyncFunctionDef) and node.name == "explain")
        filter_assignment = next(node for node in method.body if isinstance(node, ast.Assign)
            and isinstance(node.value, ast.Call) and isinstance(node.value.func, ast.Attribute)
            and node.value.func.attr == "_explanation_graph")
        self.assertEqual(ast.unparse(filter_assignment.targets[0]), "graph")
        for call in [node for node in ast.walk(method) if isinstance(node, ast.Call)
                     and isinstance(node.func, ast.Attribute) and node.func.attr in {"_explain_with_terra", "_explain_with_taide", "_citations", "_fallback"}]:
            self.assertLess(filter_assignment.lineno, call.lineno)
            self.assertIn(ast.unparse(call.args[0]), {"graph", "minimal_graph"})

    def test_malformed_empty_or_identifier_model_output_uses_graph_fallback(self):
        for output in ["", "   ", None, {"text": "fake"}, '{"node_id":"invented"}', '["fake"]',
                       '```json\n{"edge_id":"fake"}\n```', "node_id=invented", "edge_id:fake", "x"*16001]:
            with self.subTest(output=str(output)[:60]):
                service, _, calls = explainer(output)
                result = finish(service.explain("center"))
                self.assertTrue(result["fallback"])
                self.assertEqual(result["provider"], "graph-fallback")
                self.assertEqual(result["citations"]["edge_ids"], ["edge"])
                self.assertEqual(service._cache, {})
                self.assertEqual(len(calls), 1)


if __name__ == "__main__":
    signal.signal(signal.SIGALRM, lambda *_: (_ for _ in ()).throw(TimeoutError("Offline budget exceeded")))
    signal.alarm(25)
    unittest.main()
