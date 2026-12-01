"""Bounded AST-isolated checks of real query parsing; no SDK/app/DB/model imports.

Fixtures evaluate routing contracts, not the accuracy of any real LLM.
"""
from __future__ import annotations
import ast
import asyncio
import json
import os
from pathlib import Path
import signal
import socket
from types import SimpleNamespace
import unicodedata
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]

def selected_source(path, names, namespace):
    tree = ast.parse((ROOT / path).read_text())
    selected = []
    for node in tree.body:
        if getattr(node, "name", None) in names or (
            isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id in names for t in node.targets)
        ):
            selected.append(node)
    assert len(selected) == len(names)
    selected.insert(0, ast.ImportFrom(module="__future__", names=[ast.alias(name="annotations")], level=0))
    exec(compile(ast.fix_missing_locations(ast.Module(body=selected, type_ignores=[])), path, "exec"), namespace)

ENV = {"json": json, "os": os, "asyncio": asyncio, "unicodedata": unicodedata,
       "logger": SimpleNamespace(warning=lambda *a, **k: None),
       "TerraCompletionClient": SimpleNamespace(DEFAULT_MODEL="gpt-5.6-terra")}
selected_source("app/repositories/knowledge_seed_repository.py", {"normalize_lookup"}, ENV)
# This graph projection imports only typing and has no I/O initialization.
view = {}
exec(compile((ROOT / "app/services/knowledge_graph_view.py").read_text(), "knowledge_graph_view.py", "exec"), view)
ENV["apply_graph_view"] = view["apply_graph_view"]
selected_source("app/services/knowledge_query_pipeline.py", {
    "KnowledgeQueryPipeline", "KnowledgeQueryNotResolved", "KnowledgeQueryUnavailable",
    "ALLOWED_KNOWLEDGE_RELATIONS", "_QUERY_INTERPRETER_SYSTEM_PROMPT",
}, ENV)
selected_source("app/services/knowledge_categories.py", {
    "CATEGORY_TYPES", "KnowledgeCategoryMismatch", "select_category_candidates",
}, ENV)
Pipeline = ENV["KnowledgeQueryPipeline"]
NotResolved = ENV["KnowledgeQueryNotResolved"]


def node(name, kind="Ingredient", ident=None):
    return {"id": ident or name, "name": name, "type": kind, "properties": {}, "semantic_score": 0.9}


def response(terms, intent="ingredient", **extra):
    return json.dumps({"terms": terms, "intent": intent, **extra}, ensure_ascii=False)


def fixture(output, *, exact=None, semantic=None):
    calls, embedded, expanded = [], [], []
    exact, semantic = exact or {}, semantic or {}
    nodes = {item["id"]: item for items in [*exact.values(), *semantic.values()] for item in items}
    def complete(**kwargs):
        calls.append(kwargs)
        if isinstance(output, Exception):
            raise output
        return output
    def embed(query):
        embedded.append(query)
        return [query]
    def neighborhood(ident, **kwargs):
        expanded.append(ident)
        center = nodes[ident]
        return {"center": center, "nodes": [center, node("照護功能", "Function", "target")], "edges": [
            {"id": "allowed", "source": ident, "target": "target", "relation": "HAS_FUNCTION", "evidence_status": "verified"},
        ]}
    explorer = SimpleNamespace(cloud_only=False, source_mode="legacy",
        seed_repository=SimpleNamespace(search=lambda query, **k: exact.get(query, [])),
        repository=SimpleNamespace(search=lambda *a, **k: [], semantic_search=lambda vector, **k: semantic.get(vector[0], [])),
        neighborhood=neighborhood)
    pipeline = Pipeline(explorer, embedding_client=SimpleNamespace(embed_query=embed),
        reranker_client=SimpleNamespace(rerank=lambda query, docs, **k: [{"index": i, "score": 0.95} for i in range(len(docs))]),
        query_interpreter=SimpleNamespace(complete=complete), admission=SimpleNamespace())
    return pipeline, SimpleNamespace(calls=calls, embedded=embedded, expanded=expanded)


class InterpreterContract(unittest.TestCase):
    def setUp(self):
        for name in ("socket", "create_connection"):
            guard = patch.object(socket, name, side_effect=AssertionError("Network prohibited"))
            guard.start()
            self.addCleanup(guard.stop)

    def test_valid_typos_resolve_only_verified_nodes(self):
        for query, term in [("水揚酸怎麼用", "水楊酸"), ("內包粉次是什麼", "閉鎖性粉刺")]:
            with self.subTest(query=query):
                p, trace = fixture(response([term]), exact={term: [node(term, ident="verified")]})
                result = p.resolve(query)
                self.assertEqual(result["center"]["id"], "verified")
                self.assertEqual(trace.embedded, [])
                self.assertEqual(len(trace.calls), 1)
                self.assertEqual(trace.calls[0]["max_tokens"], 200)
                self.assertEqual(trace.calls[0]["messages"][1]["role"], "user")

    def test_exact_alias_avoids_model(self):
        p, trace = fixture(AssertionError("must not call"), exact={"水楊酸": [node("水楊酸")]})
        p.resolve("水楊酸")
        self.assertEqual(trace.calls, [])
        self.assertEqual(trace.embedded, [])

    def test_plain_and_fenced_json_are_supported(self):
        for output in [response(["水楊酸"]), "```json\n"+response(["水楊酸"])+"\n```", "```\n"+response(["水楊酸"])+"\n```"]:
            p, _ = fixture(output)
            self.assertTrue(p._interpret_query("查成分")["parsed"])

    def test_invalid_schema_is_not_authoritative_out_of_scope(self):
        outputs = ["{}", "[]", '[{"terms":[],"intent":"unknown"}]',
            '{"terms":"水楊酸","intent":"ingredient"}', '{"terms":[2],"intent":"ingredient"}',
            '{"terms":[""],"intent":"unknown"}', '{"terms":[],"intent":null}',
            '{"terms":[],"intent":"product"}', '{"terms":[],"intent":"unknown","mode":"delete"}',
            'preface '+response([]), 'not-json', "{"*8001, {"terms": []},
            response(["a"*41])]
        for output in outputs:
            with self.subTest(output=str(output)[:80]):
                p, trace = fixture(output)
                parsed = p._interpret_query("查成分")
                self.assertFalse(parsed["parsed"])
                self.assertTrue(parsed["available"])
                self.assertEqual(len(trace.calls), 1)

    def test_malformed_output_uses_original_query_for_verified_fallback(self):
        p, trace = fixture("{}", semantic={"修護屏障": [node("神經醯胺")]})
        result = p.resolve("修護屏障")
        self.assertEqual(trace.embedded, ["修護屏障"])
        self.assertEqual(result["resolution"]["strategy"], "bge-m3-plus-reranker")

    def test_model_failure_does_not_retry(self):
        p, trace = fixture(RuntimeError("fixture unavailable"), semantic={"保濕": [node("玻尿酸")]})
        self.assertEqual(p.resolve("保濕")["center"]["name"], "玻尿酸")
        self.assertEqual(len(trace.calls), 1)
        self.assertEqual(trace.embedded, ["保濕"])

    def test_unknown_empty_terms_cannot_become_semantic_false_positive(self):
        p, trace = fixture(response([], "unknown"), semantic={"今天天氣": [node("水楊酸")]})
        with self.assertRaises(NotResolved) as error:
            p.resolve("今天天氣")
        self.assertEqual(error.exception.code, "knowledge_query_out_of_scope")
        self.assertEqual(trace.embedded, [])

    def test_unindexed_term_has_distinct_outcome(self):
        p, trace = fixture(response(["不存在的成分"]))
        with self.assertRaises(NotResolved) as error:
            p.resolve("這個成分是什麼")
        self.assertEqual(error.exception.code, "knowledge_term_not_indexed")
        self.assertEqual(error.exception.terms, ["不存在的成分"])
        self.assertEqual(trace.expanded, [])

    def test_terms_are_deduplicated_and_bounded_primary_must_be_member(self):
        p, _ = fixture(response([" ＡＨＡ ", "aha", "水楊酸", "保濕", "乾燥", "第六個"], primary_term="幻覺主詞"))
        result = p._interpret_query("查成分")
        self.assertEqual(result["terms"], ["ＡＨＡ", "水楊酸", "保濕", "乾燥"])
        self.assertEqual(result["primary_term"], "")

    def test_conjunction_does_not_force_comparison(self):
        p, _ = fixture(response(["乾燥", "水楊酸"], mode="single"))
        self.assertEqual(p._interpret_query("乾燥和泛紅可以用水楊酸嗎")["mode"], "single")
        self.assertEqual(p._interpret_query("水楊酸跟乾燥有關嗎")["mode"], "single")

    def test_explicit_comparison_preserves_two_verified_entities(self):
        p, _ = fixture(response(["A酸", "視黃醇"], mode="single"),
            exact={"A酸": [node("A酸")], "視黃醇": [node("視黃醇")]})
        result = p.resolve("A酸跟A醇有什麼差別")
        self.assertEqual(result["resolution"]["query_mode"], "compare")
        self.assertEqual(len(result["resolution"]["candidate_entities"]), 2)
        self.assertTrue(result["resolution"]["ambiguous"])
        self.assertEqual([e["id"] for e in result["edges"]], ["allowed"])

    def test_compare_with_one_term_is_single(self):
        p, _ = fixture(response(["水楊酸"], mode="compare"))
        self.assertEqual(p._interpret_query("比較看看")["mode"], "single")

    def test_partial_semantic_resolution_keeps_unresolved_terms(self):
        p, _ = fixture(response(["修護屏障", "不存在成分"]), semantic={"修護屏障": [node("神經醯胺")]})
        result = p.resolve("想知道保養方向")
        self.assertEqual(result["resolution"]["unresolved_terms"], ["不存在成分"])
        self.assertTrue(result["resolution"]["ambiguous"])

    def test_actual_drug_types_win_intent_tie(self):
        for kind in ["DrugProduct", "DrugActiveIngredient"]:
            with self.subTest(kind=kind):
                p, _ = fixture(response(["保濕成分", "藥品名稱"], "drug"), exact={
                    "保濕成分": [node("保濕成分")], "藥品名稱": [node("藥品名稱", kind)]})
                self.assertEqual(p.resolve("這個藥物是什麼")["center"]["type"], kind)

    def test_explicit_entity_beats_model_primary_modifier(self):
        p, _ = fixture(response(["乾燥", "水楊酸"], "concern", primary_term="乾燥"), exact={
            "乾燥": [node("乾燥", "SkinConcern")], "水楊酸": [node("水楊酸")]})
        self.assertEqual(p.resolve("水楊酸怎麼用")["center"]["name"], "水楊酸")

    def test_model_ids_edges_and_categories_are_never_trusted(self):
        p, trace = fixture(response(["水楊酸"], node_id="invented", entity_category="admin",
            edges=[{"id": "fake", "relation": "CURES"}]), exact={"水楊酸": [node("水楊酸", ident="real")]})
        result = p.resolve("查詢成分資訊")
        self.assertEqual(trace.expanded, ["real"])
        self.assertEqual(result["center"]["entity_category"], "ingredient")
        self.assertEqual([e["id"] for e in result["edges"]], ["allowed"])
        self.assertNotIn("invented", json.dumps(result))

    def test_relation_allowlist_drops_unknown_relations_and_dangling_ids(self):
        p, _ = fixture(response([]))
        center = node("水楊酸", ident="center")
        graph = {"center": center, "nodes": [center, node("功能", "Function", "target")], "edges": [
            {"id": "ok", "source": "center", "target": "target", "relation": "HAS_FUNCTION"},
            {"id": "fake", "source": "center", "target": "target", "relation": "CURES"},
            {"id": "dangling", "source": "center", "target": "missing", "relation": "HAS_FUNCTION"},
        ]}
        result = p._filter_graph(graph)
        self.assertEqual([e["id"] for e in result["edges"]], ["ok"])
        self.assertEqual(result["relation_policy"]["rejected_edge_count"], 2)

    def test_unknown_repository_category_is_marked_unknown_not_invented(self):
        p, _ = fixture(response([]))
        center = node("未知類別節點", "UnsupportedType")
        result = p._filter_graph({"center": center, "nodes": [center], "edges": []})
        self.assertEqual(result["center"]["entity_category"], "unknown")
        self.assertEqual(result["edges"], [])

    def test_model_configuration_precedence_is_consistent(self):
        keys = ["KNOWLEDGE_QUERY_TERRA_MODEL", "KNOWLEDGE_TERRA_MODEL", "TERRA_MODEL"]
        with patch.dict(os.environ, {key: "" for key in keys}):
            p, _ = fixture(response([]))
            self.assertEqual(p.query_interpreter_model, "gpt-5.6-terra")
            for key, expected in reversed(list(zip(keys, ["query", "knowledge", "shared"]))):
                os.environ[key] = expected
                p, _ = fixture(response([]))
                self.assertEqual(p.query_interpreter_model, expected)

    def test_explanation_rejects_citations_outside_filtered_graph(self):
        p, _ = fixture(response([]))
        async def explain(_):
            return {"node_id": "center", "explanation": "fixture", "citations": {"node_ids": ["center"], "edge_ids": ["invented"]}}
        p.explorer.explain = explain
        p.explorer._fallback = lambda graph, reason: {"fallback": True, "reason": reason}
        coroutine = p.explain({"center": {"id": "center"}, "edges": [{"id": "allowed"}]})
        with self.assertRaises(StopIteration) as finished:
            coroutine.send(None)  # Fake explainer completes without scheduling or sockets.
        result = finished.exception.value
        self.assertEqual(result["reason"], "relation_policy_violation")


if __name__ == "__main__":
    signal.signal(signal.SIGALRM, lambda *_: (_ for _ in ()).throw(TimeoutError("Offline budget exceeded")))
    signal.alarm(25)
    unittest.main()
