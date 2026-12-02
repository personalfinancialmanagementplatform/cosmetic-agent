"""Bounded category and node-id expansion contracts with actual route methods.

Only FastAPI/Pydantic and AST-selected project code load. Repositories, models,
thread workers and admission fixtures are isolated; sockets cannot connect.
"""
from __future__ import annotations
import asyncio
import copy
from datetime import date
import inspect
import json
from pathlib import Path
import signal
import socket
from types import SimpleNamespace
from typing import Callable, Literal
import unittest
from unittest.mock import patch

from fastapi import APIRouter, HTTPException, Query, status
from pydantic import BaseModel, Field, ValidationError
# Relative imports share one harness under pytest; script execution has no package.
if __package__:
    from . import test_knowledge_interpreter_contract_offline as fixtures
else:
    import test_knowledge_interpreter_contract_offline as fixtures

Mismatch = fixtures.ENV["KnowledgeCategoryMismatch"]
select = fixtures.ENV["select_category_candidates"]
work = {"asyncio": asyncio, "inspect": inspect}
exec(compile((fixtures.ROOT / "app/services/knowledge_async_work.py").read_text(), "knowledge_async_work.py", "exec"), work)
Busy, Gate = work["KnowledgeReadBusy"], work["KnowledgeReadGate"]
public = {"deepcopy": copy.deepcopy, "date": date}
fixtures.selected_source("app/repositories/reviewed_cloud_repository.py", {"reviewed_graph", "APPROVED_STATUSES", "PUBLIC_RELATIONS"}, public)


class FakeGate:
    def __init__(self, **kwargs): self.calls = []
    async def run(self, fn, *args, **kwargs):
        self.calls.append((fn, args, kwargs))
        return fn(*args, **kwargs)


def graph():
    center = fixtures.node("水楊酸", ident="center")
    target = fixtures.node("去角質", "Function", "target")
    return {"center": center, "nodes": [center, target], "edges": [{
        "id": "edge", "source": "center", "target": "target", "relation": "HAS_FUNCTION",
        "evidence_status": "verified", "source_ids": ["fixture-source"],
        "source_locator": "page 1", "evidence_reference": "fixture", "reviewed_at": "2026-12-01",
    }]}


def routes(service=None, pipeline=None, gate=None):
    def forbidden(*args, **kwargs): raise AssertionError("Model/provider access prohibited")
    async def thread(function, *args, **kwargs): return function(*args, **kwargs)
    namespace = {
        "__name__": "offline_knowledge_route", "asyncio": asyncio, "Callable": Callable, "Literal": Literal,
        "BaseModel": BaseModel, "Field": Field, "APIRouter": APIRouter, "HTTPException": HTTPException,
        "Query": Query, "status": status, "KnowledgeReadGate": FakeGate, "KnowledgeReadBusy": Busy,
        "KnowledgeCategoryMismatch": Mismatch, "KnowledgeQueryNotResolved": fixtures.NotResolved,
        "KnowledgeQueryUnavailable": fixtures.ENV["KnowledgeQueryUnavailable"],
        "KnowledgeExplorerService": object, "KnowledgeQueryPipeline": object, "KnowledgeExplorerRepository": object,
        "_default_service_provider": forbidden, "_default_query_pipeline_provider": forbidden,
        "_default_ingredient_repository_provider": forbidden, "_require_feature": lambda: None,
        "query_pipeline_enabled": lambda: True, "run_in_threadpool": thread,
        "reviewed_graph": public["reviewed_graph"], "apply_graph_view": fixtures.view["apply_graph_view"],
    }
    fixtures.selected_source("app/api/routes/knowledge_explorer.py", {
        "ViewerContext", "ExplainRequest", "IngredientSuggestionsRequest", "KnowledgeQueryRequest",
        "_INGREDIENT_QUESTION_MARKERS", "_COMPARE_MARKERS", "_URGENT_MARKERS", "_ORAL_RETINOID_MARKERS",
        "_compact_query", "_urgent_medical_query", "_canonical_single_query", "_mentioned_comparison_terms",
        "_comparison_terms", "_merge_comparison_graphs", "_public_node_graph", "create_knowledge_explorer_router",
    }, namespace)
    for name in ["ViewerContext", "ExplainRequest", "IngredientSuggestionsRequest", "KnowledgeQueryRequest"]:
        namespace[name].model_rebuild(_types_namespace=namespace)
    router = namespace["create_knowledge_explorer_router"](
        service_provider=lambda: service or SimpleNamespace(),
        query_pipeline_provider=(lambda: pipeline) if pipeline else forbidden,
        ingredient_repository_provider=forbidden,
        node_read_gate=gate or FakeGate(),
    )
    return {route.path: route.endpoint for route in router.routes}, namespace


class CategorySelection(unittest.TestCase):
    def test_all_preserves_existing_ranking(self):
        candidates = [fixtures.node("需求", "CareNeed", "care"), fixtures.node("需求", "Ingredient", "ingredient")]
        p, trace = fixtures.fixture("must not call", exact={"需求": candidates})
        result = p.resolve("需求")
        self.assertEqual(result["center"]["id"], "care")
        self.assertEqual(result["resolution"]["category"], "all")
        self.assertEqual(trace.calls, [])

    def test_category_selects_existing_same_type_center_without_model_or_relabeling(self):
        candidates = [fixtures.node("需求", "CareNeed", "care"), fixtures.node("需求", "Ingredient", "ingredient")]
        p, trace = fixtures.fixture("must not call", exact={"需求": candidates})
        result = p.resolve("需求", category="ingredient")
        self.assertEqual(result["center"]["id"], "ingredient")
        self.assertEqual(result["center"]["type"], "Ingredient")
        self.assertEqual(result["resolution"]["category"], "ingredient")
        self.assertEqual(result["nodes"][1]["type"], "Function")  # Cross-category neighbor remains.
        self.assertEqual(trace.calls, [])
        self.assertEqual(trace.embedded, [])

    def test_every_supported_type_maps_without_alias_guessing(self):
        for category, kinds in fixtures.ENV["CATEGORY_TYPES"].items():
            for kind in kinds:
                candidate = fixtures.node("fixture", kind)
                self.assertEqual(select([candidate], category, "query"), [candidate])
        with self.assertRaises(Mismatch): select([fixtures.node("A酸", "AliasTerm")], "drug", "A酸")
        with self.assertRaises(ValueError): select([], "admin", "query")

    def test_mismatch_preserves_query_and_known_candidates_before_graph_read(self):
        p, trace = fixtures.fixture(fixtures.response(["水楊酸"]), exact={"水楊酸": [fixtures.node("水楊酸")]})
        with self.assertRaises(Mismatch) as error: p.resolve("水楊酸刺激怎麼辦", category="care")
        self.assertEqual(error.exception.query, "水楊酸刺激怎麼辦")
        self.assertEqual(error.exception.candidate_entities[0]["type"], "Ingredient")
        self.assertEqual(trace.expanded, [])

    def test_repository_center_type_is_rechecked(self):
        p, _ = fixtures.fixture("must not call", exact={"藥": [fixtures.node("藥", "DrugProduct")]})
        p.explorer.neighborhood = lambda *a, **k: graph()
        with self.assertRaises(Mismatch): p.resolve("藥", category="drug")


class RouteContracts(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        for owner, name in [(socket.socket, "connect"), (socket.socket, "connect_ex"), (socket, "create_connection")]:
            guard = patch.object(owner, name, side_effect=AssertionError("Network prohibited"))
            guard.start(); self.addCleanup(guard.stop)

    async def run_actual_async_pipeline(self, category):
        candidates = [fixtures.node("需求", "CareNeed", "care"), fixtures.node("需求", "Ingredient", "ingredient")]
        pipeline, _ = fixtures.fixture("must not call", exact={"需求": candidates})
        released, forwarded = [], []
        async def release(): released.append(True)
        async def wait(timeout): pass
        async def reserve(): return SimpleNamespace(wait=wait, release=release)
        async def worker(function, *args, on_complete, registry, **kwargs):
            forwarded.append(kwargs)
            try: return function(*args, **kwargs)
            finally: await on_complete()
        pipeline.admission = SimpleNamespace(reserve=reserve)
        with patch.dict(fixtures.ENV, {"run_shielded_worker": worker}):
            result = await pipeline.resolve_async("需求", category=category)
        self.assertEqual(released, [True])
        self.assertEqual(forwarded[0]["category"], category)
        return result

    async def test_actual_async_pipeline_forwards_category(self):
        result = await self.run_actual_async_pipeline("ingredient")
        self.assertEqual(result["center"]["id"], "ingredient")

    async def test_actual_async_pipeline_keeps_mismatch_structured(self):
        with self.assertRaises(Mismatch):
            await self.run_actual_async_pipeline("drug")

    async def test_schema_default_and_invalid_category(self):
        _, namespace = routes()
        schema = namespace["KnowledgeQueryRequest"]
        self.assertEqual(schema(query="水楊酸").category, "all")
        with self.assertRaises(ValidationError): schema(query="水楊酸", category="diagnose")

    async def test_category_query_preserves_full_sentence_and_threads_category(self):
        calls = []
        async def resolve(query, **kwargs): calls.append((query, kwargs)); return graph()
        endpoints, namespace = routes(pipeline=SimpleNamespace(resolve_async=resolve))
        payload = namespace["KnowledgeQueryRequest"](query="BHA跟A醇有什麼差別", category="ingredient")
        result = await endpoints["/api/knowledge/query"](payload)
        self.assertEqual(calls[0][0], payload.query)
        self.assertEqual(calls[0][1]["category"], "ingredient")
        self.assertEqual(len(calls), 1)
        self.assertEqual(result["resolution"]["category"], "ingredient")

    async def test_category_mismatch_is_422_with_original_input(self):
        async def resolve(query, **kwargs): raise Mismatch("care", "normalized", [fixtures.node("水楊酸")])
        endpoints, namespace = routes(pipeline=SimpleNamespace(resolve_async=resolve))
        payload = namespace["KnowledgeQueryRequest"](query=" BHA刺激怎麼辦 ", category="care")
        with self.assertRaises(HTTPException) as error: await endpoints["/api/knowledge/query"](payload)
        self.assertEqual(error.exception.status_code, 422)
        self.assertEqual(error.exception.detail["code"], "knowledge_category_mismatch")
        self.assertEqual(error.exception.detail["query"], payload.query)

    async def test_node_id_expansion_uses_only_bounded_repository_gate_and_keeps_neighbors(self):
        calls = []
        def neighborhood(ident, **kwargs): calls.append((ident, kwargs)); return graph()
        gate = FakeGate()
        endpoints, _ = routes(service=SimpleNamespace(neighborhood=neighborhood), gate=gate)
        result = await endpoints["/api/knowledge/nodes/{node_id:path}"]("center", limit=30)
        self.assertEqual(calls, [("center", {"depth": 1, "limit": 30})])
        self.assertEqual(len(gate.calls), 1)
        self.assertEqual(result["center"]["id"], "center")
        self.assertEqual(result["nodes"][1]["type"], "Function")
        self.assertIsNone(result["expansion"]["empty_reason"])
        self.assertEqual(result["expansion"]["strategy"], "node-id")

    async def test_node_expansion_distinguishes_filtered_missing_and_empty(self):
        for mode, reason in [("empty", "no_relations"), ("pending", "no_reviewed_relations"), ("profile", "no_visible_relations")]:
            with self.subTest(mode=mode):
                raw = graph()
                if mode == "empty": raw["edges"] = []
                elif mode == "pending": raw["edges"][0]["evidence_status"] = "needs-review"
                else: raw["edges"][0]["relation"] = "HAS_SYMPTOM"
                endpoints, _ = routes(service=SimpleNamespace(neighborhood=lambda *a, **k: raw))
                result = await endpoints["/api/knowledge/nodes/{node_id:path}"]("center", limit=18)
                self.assertTrue(result["ok"])
                self.assertEqual(result["expansion"]["empty_reason"], reason)
                self.assertEqual(result["edges"], [])
        endpoints, _ = routes(service=SimpleNamespace(neighborhood=lambda *a, **k: None))
        with self.assertRaises(HTTPException) as error: await endpoints["/api/knowledge/nodes/{node_id:path}"]("missing", limit=18)
        self.assertEqual(error.exception.status_code, 404)
        self.assertEqual(error.exception.detail["code"], "knowledge_node_not_found")

    async def test_node_limit_and_public_filter_are_enforced(self):
        raw = graph(); base = raw["edges"][0]
        raw["nodes"].append(fixtures.node("other", "Function", "other"))
        raw["edges"].extend([{**base, "id": "unrelated", "source": "target", "target": "other"},
                             {**base, "id": "unsupported", "relation": "CURES"}])
        calls = []
        def neighborhood(*args, **kwargs): calls.append(kwargs); return raw
        endpoints, _ = routes(service=SimpleNamespace(neighborhood=neighborhood))
        result = await endpoints["/api/knowledge/nodes/{node_id:path}"]("center", limit=500)
        self.assertEqual(calls[0]["limit"], 30)
        self.assertEqual(result["expansion"]["filtered_edge_count"], 2)
        self.assertEqual([e["id"] for e in result["edges"]], ["edge"])

    async def test_node_busy_timeout_and_repository_failure_have_distinct_status(self):
        for exception, code, retryable in [(Busy(), "knowledge_node_busy", True), (TimeoutError(), "knowledge_node_timeout", False), (RuntimeError(), "knowledge_node_backend_unavailable", True)]:
            class FailureGate:
                async def run(self, *args): raise exception
            endpoints, _ = routes(service=SimpleNamespace(), gate=FailureGate())
            with self.assertRaises(HTTPException) as error: await endpoints["/api/knowledge/nodes/{node_id:path}"]("center", limit=18)
            self.assertEqual(error.exception.status_code, 503)
            self.assertEqual(error.exception.detail, {"code": code, "retryable": retryable})

    async def test_cancelled_worker_keeps_gate_until_actual_completion(self):
        gate = Gate(concurrency=1, wait_seconds=0.01)
        entered, release = asyncio.Event(), asyncio.Event()
        async def deferred_thread(function, *args, **kwargs):
            entered.set(); await release.wait(); return function(*args, **kwargs)
        with patch.object(asyncio, "to_thread", deferred_thread):
            request = asyncio.create_task(gate.run(lambda: "finished"))
            await asyncio.wait_for(entered.wait(), 1)
            request.cancel()
            with self.assertRaises(asyncio.CancelledError): await request
            self.assertEqual(gate._slots._value, 0)
            with self.assertRaises(Busy): await gate.run(lambda: "must not run")
            release.set()
            await asyncio.wait_for(asyncio.gather(*gate._pending), 1)
            self.assertEqual(gate._slots._value, 1)


if __name__ == "__main__":
    signal.signal(signal.SIGALRM, lambda *_: (_ for _ in ()).throw(TimeoutError("Offline budget exceeded")))
    signal.alarm(25)
    unittest.main()
