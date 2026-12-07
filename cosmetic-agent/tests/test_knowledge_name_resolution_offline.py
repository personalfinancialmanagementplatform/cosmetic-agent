"""New lookup cases only; real pipeline AST, fake repositories/models, no sockets."""
from __future__ import annotations

import importlib.util
import os
from pathlib import Path
import signal
import socket
from types import SimpleNamespace
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location(
    "knowledge_contract_fixtures", Path(__file__).with_name("test_knowledge_interpreter_contract_offline.py")
)
fixtures = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fixtures)
Pipeline, NotResolved = fixtures.Pipeline, fixtures.NotResolved


class NameResolution(unittest.TestCase):
    def setUp(self):
        for name in ("socket", "create_connection"):
            guard = patch.object(socket, name, side_effect=AssertionError("Network prohibited"))
            guard.start()
            self.addCleanup(guard.stop)

    def cloud(self, *, mode="graph-only", output=None):
        scar = [fixtures.node("凹陷型痘疤", "SkinConcern", "scar-low"),
                fixtures.node("凸起型痘疤", "SkinConcern", "scar-high")]
        exact = {"痘疤": scar, **{n["name"]: [n] for n in scar}}
        p, trace = fixtures.fixture(output or fixtures.response(["凹陷型痘疤"], "concern"), exact=exact)
        reads = []
        def search(query, **kwargs):
            reads.append(query)
            return exact.get(query, [])
        p.explorer.cloud_only = True
        p.explorer.repository.curated_search = search
        p.explorer.repository.search = lambda *a, **k: self.fail("Duplicate cloud search")
        p.explorer.seed_repository.search = lambda *a, **k: self.fail("No local fallback")
        p = Pipeline(p.explorer, embedding_client=None, reranker_client=None,
                     query_interpreter=p.query_interpreter, retrieval_mode=mode, admission=SimpleNamespace())
        return p, trace, reads

    def test_scar_returns_real_choices_then_selected_center_expands(self):
        p, trace, reads = self.cloud()
        with self.assertRaises(NotResolved) as error:
            p.resolve("痘疤")
        self.assertEqual(error.exception.code, "knowledge_query_needs_selection")
        self.assertEqual(set(error.exception.terms), {"凹陷型痘疤", "凸起型痘疤"})
        self.assertEqual(reads, ["痘疤"])
        self.assertEqual(trace.expanded, [])
        result = p.resolve("凹陷型痘疤")
        self.assertEqual(result["center"]["id"], "scar-low")
        self.assertEqual(trace.expanded, ["scar-low"])
        self.assertEqual(trace.calls, [])
        self.assertEqual(trace.embedded, [])

    def test_partial_choices_respect_category(self):
        p, _, _ = self.cloud()
        with self.assertRaises(fixtures.ENV["KnowledgeCategoryMismatch"]):
            p.resolve("痘疤", category="ingredient")

    def test_description_match_is_not_an_entity_match(self):
        unrelated = fixtures.node("防曬", "CareNeed")
        unrelated["description"] = "痘疤"
        self.assertEqual(Pipeline._name_suggestions("痘疤", [unrelated]), [])
        self.assertEqual(Pipeline._name_suggestions("痘疤", [fixtures.node("痘疤提醒", "FactNote")]), [])

    def test_string_alias_and_duplicate_ids(self):
        n = fixtures.node("疤痕主題", "SkinConcern")
        n["properties"] = {"aliases": "凹陷型痘疤"}
        self.assertEqual(Pipeline._name_suggestions("痘疤", [n, n]), [n])
        self.assertTrue(Pipeline._is_exact("凹陷型痘疤", n))

    def test_llm_graph_maps_question_to_existing_center_without_embedding(self):
        p, trace, reads = self.cloud(mode="llm-graph")
        result = p.resolve("我想了解臉上的凹洞")
        self.assertEqual(result["center"]["id"], "scar-low")
        self.assertEqual(len(trace.calls), 1)
        self.assertEqual(trace.calls[0]["timeout_seconds"], 8.0)
        self.assertEqual(trace.embedded, [])
        self.assertEqual(reads, ["我想了解臉上的凹洞", "凹陷型痘疤"])

    def test_llm_invented_node_never_expands(self):
        p, trace, _ = self.cloud(mode="llm-graph", output=fixtures.response(["模型杜撰節點"], "concern"))
        with self.assertRaises(NotResolved) as error:
            p.resolve("我的膚況怎麼了")
        self.assertEqual(error.exception.code, "knowledge_term_not_indexed")
        self.assertEqual(trace.expanded, [])
        self.assertEqual(trace.embedded, [])

    def test_llm_ambiguity_only_suggests_verified_nodes(self):
        p, trace, _ = self.cloud(mode="llm-graph", output=fixtures.response(
            ["凹陷型痘疤", "凸起型痘疤", "杜撰"], "concern", mode="clarify"))
        with self.assertRaises(NotResolved) as error:
            p.resolve("想知道留下來的痕跡是什麼")
        self.assertEqual(set(error.exception.terms), {"凹陷型痘疤", "凸起型痘疤"})
        self.assertEqual(trace.expanded, [])

    def test_parser_timeout_does_not_retry_or_fall_back_to_gpu(self):
        p, trace, _ = self.cloud(mode="llm-graph", output=TimeoutError("fixture"))
        with self.assertRaises(fixtures.ENV["KnowledgeQueryUnavailable"]):
            p.resolve("我的膚況怎麼了")
        self.assertEqual(len(trace.calls), 1)
        self.assertEqual(trace.embedded, [])

    def test_llm_broad_term_also_preserves_subtype_choices(self):
        p, trace, reads = self.cloud(mode="llm-graph", output=fixtures.response(["痘疤"], "concern"))
        with self.assertRaises(NotResolved) as error:
            p.resolve("我想了解痘痘留下的疤痕")
        self.assertEqual(error.exception.code, "knowledge_query_needs_selection")
        self.assertEqual(set(error.exception.terms), {"凹陷型痘疤", "凸起型痘疤"})
        self.assertEqual(reads, ["我想了解痘痘留下的疤痕", "痘疤"])
        self.assertEqual(trace.expanded, [])

    def test_unverified_clarification_cannot_become_a_semantic_diagnosis(self):
        p, trace, _ = self.cloud(mode="llm-graph", output=fixtures.response(["杜撰"], "concern", mode="clarify"))
        with self.assertRaises(NotResolved) as error:
            p.resolve("我有什麼膚況")
        self.assertEqual(error.exception.code, "knowledge_term_not_indexed")
        self.assertEqual(trace.expanded, [])
        self.assertEqual(trace.embedded, [])

    def test_cloud_failure_is_not_reported_as_missing_term(self):
        p, _, _ = self.cloud()
        def fail(*a, **k):
            raise RuntimeError("fixture database unavailable")
        p.explorer.repository.curated_search = fail
        with self.assertRaises(RuntimeError):
            p.resolve("痘疤")

    def test_factories_and_status_keep_gpu_clients_absent(self):
        constructed = []
        def forbidden(*a, **k):
            self.fail("GPU model client/health must not be constructed/called")
        def interpreter():
            constructed.append("terra")
            return SimpleNamespace()
        with patch.dict(fixtures.ENV, {
            "EmbeddingClient": SimpleNamespace(from_env=forbidden),
            "RerankerClient": SimpleNamespace(from_env=forbidden),
            "TerraCompletionClient": SimpleNamespace(from_env=interpreter, DEFAULT_MODEL="fixture"),
            "check_reranker_ready": forbidden,
            "_admission_from_env": lambda *a: SimpleNamespace(),
            "query_pipeline_enabled": lambda: True,
        }), patch.dict(os.environ, {"KNOWLEDGE_QUERY_LLM_ENABLED": "1", "RERANKER_BASE_URL": "https://unused.invalid"}):
            for mode in ("graph-only", "llm-graph"):
                with patch.dict(os.environ, {"KNOWLEDGE_QUERY_RETRIEVAL_MODE": mode}):
                    p = Pipeline.from_env(SimpleNamespace(cloud_only=True))
                    state = p.status()
                    self.assertIsNone(p.embedding_client)
                    self.assertIsNone(p.reranker_client)
                    self.assertIsNone(state["accelerator_target"])
                    self.assertEqual(state["query_understanding"]["enabled"], mode == "llm-graph")
            self.assertEqual(constructed, ["terra"])


if __name__ == "__main__":
    signal.alarm(30)
    unittest.main()
