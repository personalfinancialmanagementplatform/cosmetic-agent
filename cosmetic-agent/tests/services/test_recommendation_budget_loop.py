"""Offline integration tests; no agent providers or environment files are loaded."""
import importlib.util
import ast
import re
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import patch

from app.services.agent_harness import AgentHarness, ExecutionBudgetExceeded, HandoffBudget, HarnessPolicy


SOURCE = Path(__file__).resolve().parents[2] / "tools/a2a/productknowledge_orchestrator.py"


class RecommendationLoopTests(unittest.TestCase):
    def test_real_ingredient_filter_distinguishes_conflict_from_unknown(self):
        source = SOURCE.parents[2] / "agents/product/product_agent.py"
        tree = ast.parse(source.read_text(encoding="utf-8"))
        names = {"product_stable_key", "_normalized_ingredient_text", "_filter_disliked_ingredients", "_conflicted_candidate_ids"}
        selected = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name in names]
        namespace = {"re": re}
        exec(compile(ast.Module(body=selected, type_ignores=[]), str(source), "exec"), namespace)
        products = [{"id": "conflict", "ingredients_list": ["香精"]}, {"id": "unknown"}]
        self.assertEqual(namespace["_filter_disliked_ingredients"](products, ["香料"], []), [])
        self.assertEqual(namespace["_conflicted_candidate_ids"](products, []), ["conflict"])

    def load_orchestrator(self, product, knowledge, gate):
        modules = {
            "schemas.intent": types.SimpleNamespace(IntentParseResult=object),
            "agents.product.product_agent": types.SimpleNamespace(run=product),
            "agents.knowledge.knowledge_sub_agent": types.SimpleNamespace(run=knowledge),
            "tools.a2a.product_knowledge_gate": types.SimpleNamespace(product_knowledge_gate=gate),
        }
        spec = importlib.util.spec_from_file_location("offline_recommendation_loop", SOURCE)
        module = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, modules):
            spec.loader.exec_module(module)
        return module

    def test_retries_actual_conflicts_and_counts_knowledge_handoff(self):
        selections, knowledge_calls, contexts = [], [], []

        def product(intent, **kwargs):
            selections.append(kwargs["excluded_product_ids"])
            if len(selections) < 3:
                return {"products": [], "warnings": [], "_ingredient_conflict_ids": [str(len(selections))]}
            return {"products": [{"id": "safe"}], "warnings": []}

        def knowledge(**kwargs):
            knowledge_calls.append(kwargs)
            return {"status": "success", "payload": {"warnings": ["注意"]}}

        gate = types.SimpleNamespace(needs_knowledge_agent=lambda query: {"decision": True, "reason": "test"})
        module = self.load_orchestrator(product, knowledge, gate)
        original_call = module.DEFAULT_MCP_REGISTRY.call

        def capture(**kwargs):
            contexts.append((kwargs["handoffs"], kwargs["conflict_retries"], kwargs["trace_id"]))
            return original_call(**kwargs)

        intent = types.SimpleNamespace(raw_query="test", skin_type=types.SimpleNamespace(value="normal"))
        with patch.object(module.DEFAULT_MCP_REGISTRY, "call", side_effect=capture):
            result = module.run(intent, disliked_ingredients=["x"], excluded_product_ids=["existing"])
        self.assertEqual(selections, [["existing"], ["1", "existing"], ["1", "2", "existing"]])
        self.assertEqual(result["products"], [{"id": "safe"}])
        self.assertEqual(result["warnings"], ["注意"])
        self.assertEqual(contexts[0][:2], (4, 2))
        self.assertTrue(contexts[0][2])
        self.assertEqual(len(knowledge_calls), 1)

    def test_conflict_limit_stops_before_fourth_search(self):
        calls = []
        def product(intent, **kwargs):
            calls.append(kwargs)
            return {"products": [], "warnings": [], "message": "no safe product", "_ingredient_conflict_ids": [str(len(calls))]}
        gate = types.SimpleNamespace(needs_knowledge_agent=lambda query: {"decision": False, "reason": "test"})
        module = self.load_orchestrator(product, lambda **kw: self.fail("unexpected knowledge call"), gate)
        result = module.run(types.SimpleNamespace(raw_query="test"), disliked_ingredients=["x"])
        self.assertEqual(len(calls), 3)
        self.assertEqual(result["products"], [])
        self.assertNotIn("_ingredient_conflict_ids", result)

    def test_unknown_only_does_not_trigger_retry(self):
        calls = []
        def product(intent, **kwargs):
            calls.append(1)
            return {"products": [], "warnings": [], "_ingredient_conflict_ids": []}
        gate = types.SimpleNamespace(needs_knowledge_agent=lambda query: {"decision": False, "reason": "test"})
        module = self.load_orchestrator(product, lambda **kw: None, gate)
        module.run(types.SimpleNamespace(raw_query="test"))
        self.assertEqual(len(calls), 1)

    def test_budget_rejects_before_incrementing(self):
        budget = HandoffBudget(AgentHarness(HarnessPolicy(max_handoffs=1)))
        budget.handoff("product-recommendation")
        with self.assertRaises(ExecutionBudgetExceeded):
            budget.handoff("knowledge-agent")
        self.assertEqual(budget.handoffs, 1)


if __name__ == "__main__":
    unittest.main()
