"""Run affected original fixture/test bodies against AST-isolated real routes."""
import os
import signal
import socket
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from fastapi import HTTPException
# Relative imports share one harness under pytest; script execution has no package.
if __package__:
    from . import test_knowledge_category_expansion_offline as route_harness
    from . import test_knowledge_grounding_contract_offline as async_harness
else:
    import test_knowledge_category_expansion_offline as route_harness
    import test_knowledge_grounding_contract_offline as async_harness

fixtures = route_harness.fixtures
NAMES = {
    "test_query_route_returns_graph_and_explanation",
    "test_query_route_defaults_to_graph_first_without_waiting_for_explanation",
    "test_query_route_returns_503_when_admission_is_full",
}
legacy = {"KnowledgeQueryUnavailable": fixtures.ENV["KnowledgeQueryUnavailable"]}
fixtures.selected_source("tests/test_knowledge_explorer_routes.py", {"FakePipeline", "FakeService"} | NAMES, legacy)


class LocalClient:
    def __init__(self, pipeline=None):
        self.endpoints, self.namespace = route_harness.routes(
            service=legacy["FakeService"](), pipeline=pipeline or legacy["FakePipeline"]())
    def post(self, path, *, json):
        payload = self.namespace["KnowledgeQueryRequest"](**json)
        try:
            body = async_harness.finish(self.endpoints[path](payload))
            status = 200
        except HTTPException as error:
            body, status = {"detail": error.detail}, error.status_code
        return SimpleNamespace(status_code=status, json=lambda: body)


legacy["build_client"] = LocalClient


class Monkeypatch:
    def setenv(self, key, value): os.environ[key] = value


class LegacyRoutes(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        for owner, name in [(socket.socket, "connect"), (socket.socket, "connect_ex"), (socket, "create_connection")]:
            guard = patch.object(owner, name, side_effect=AssertionError("Network prohibited"))
            guard.start(); self.addCleanup(guard.stop)

    async def test_original_query_graph_and_explanation(self):
        with patch.dict(os.environ): legacy["test_query_route_returns_graph_and_explanation"](Monkeypatch())

    async def test_original_query_graph_first_default(self):
        with patch.dict(os.environ): legacy["test_query_route_defaults_to_graph_first_without_waiting_for_explanation"](Monkeypatch())

    async def test_original_query_busy_keeps_503_reason(self):
        with patch.dict(os.environ): legacy["test_query_route_returns_503_when_admission_is_full"](Monkeypatch())

    async def test_original_node_fixture_expands_without_503(self):
        endpoints, _ = route_harness.routes(service=legacy["FakeService"]())
        result = await endpoints["/api/knowledge/nodes/{node_id:path}"]("n1", limit=18)
        self.assertTrue(result["ok"])
        self.assertEqual(result["center"]["type"], "Ingredient")
        self.assertEqual(result["expansion"]["empty_reason"], "no_relations")

    async def test_original_pipeline_citation_test_reaches_relation_check(self):
        def pipeline(*args, **kwargs):
            return fixtures.Pipeline(*args, admission=SimpleNamespace(), **kwargs)
        namespace = {
            "pytest": SimpleNamespace(mark=SimpleNamespace(asyncio=lambda function: function)),
            "KnowledgeQueryPipeline": pipeline,
        }
        fixtures.selected_source("tests/services/test_knowledge_query_pipeline.py", {
            "FakeEmbedder", "FakeReranker", "FakeSeedRepository", "FakeRepository", "FakeExplorer",
            "test_explanation_is_rejected_if_citations_escape_allowlist",
        }, namespace)
        await namespace["test_explanation_is_rejected_if_citations_escape_allowlist"]()


if __name__ == "__main__":
    signal.signal(signal.SIGALRM, lambda *_: (_ for _ in ()).throw(TimeoutError("Offline budget exceeded")))
    signal.alarm(25)
    unittest.main()
