"""Regression for the real entry/clarification path; no model or DB imports."""
import ast
import re
import signal
import unittest
from pathlib import Path
from types import SimpleNamespace
from typing import Optional
from unittest.mock import patch

from schemas.intent import IntentParseResult, IntentType, calculate_routing_confidence, calculate_task_completeness
from tools.agent.product_turn_resolver import resolve_product_turn
from app.services.product_candidate_guards import apply_product_hard_guards
from app.services.mcp_registry import invoke_tool
from agents.root.product_constraints import current_preferences

ROOT = Path(__file__).resolve().parents[1]
QUERY = '這是功能驗收測試，不代表我的個人膚況。請找一款適合乾性肌膚、無香精、預算 500 元內的保濕產品，並說明推薦依據。'


def selected(path, names, namespace, cls=None):
    nodes = [n for n in ast.walk(ast.parse((ROOT / path).read_text())) if isinstance(n, ast.FunctionDef) and n.name in names]
    assert len(nodes) == len(names)
    if cls:
        nodes = [ast.ClassDef(name=cls, bases=[], keywords=[], body=nodes, decorator_list=[])]
    exec(compile(ast.fix_missing_locations(ast.Module(body=nodes, type_ignores=[])), path, 'exec'), namespace)


class ProductEntry(unittest.TestCase):
    def test_category_clarification_preserves_budget_skin_and_fragrance_screen(self):
        ns = dict(globals())
        selected('agents/root/orchestrator.py', {'_handle_resolved_product_turn', '_refresh_intent_scores', '_update_intent', '_fix_unclear_intent', '_handle_clarification_reply', '_run_product_agent'}, ns, 'Agent')
        selected('agents/product/product_agent.py', {'_normalized_ingredient_text', '_filter_disliked_ingredients'}, ns)
        received = []
        def run(intent, **kwargs):
            received.append((intent, kwargs))
            return {'products': []}
        ns['product_agent_run'] = run
        ns['product_stable_key'] = lambda p: p['id']
        a = ns['Agent']()
        a.state = SimpleNamespace(intent=None, seen_product_ids=set())
        a._log = lambda *args: None
        def clarify(dimension):
            a.state.clarify_dimension = dimension
            a.state.is_waiting_clarification = True
            return {'clarify': dimension}
        a._ask_clarification = clarify
        a._do_dispatch = a._run_product_agent
        a.memory = {}
        a.basic_profile = {}
        a.user_analysis_context = {}
        a._memory_prompt = lambda: ''
        a._product_personalization_context = lambda *args, **kwargs: {'applied': []}
        a.user_analysis_bridge = SimpleNamespace(build_prompt_context=lambda _: '')
        r = resolve_product_turn(QUERY, conversation_flow='auto')
        self.assertEqual(a._handle_resolved_product_turn(QUERY, r), {'clarify': 'product_category'})
        self.assertEqual(a.state.intent.budget_range, '500')
        a._handle_clarification_reply('乳液')
        intent, kwargs = received[0]
        self.assertEqual(intent.budget_range, '500')
        self.assertEqual(intent.skin_type.value, 'dry')
        self.assertIn('保濕', intent.concern)
        self.assertIn('香料', kwargs['disliked_ingredients'])
        base = dict(brand='Fixture', price=400, currency='TWD', ingredient_evidence_level='full_inci', inci_status='full', recommendation_scope='full_formula', ingredients_inci=['Aqua', 'Glycerin'], ingredient_source_url='https://example.test/inci', formula_market='TW')
        candidates = [dict(base, id='valid'), dict(base, id='over', price=501), dict(base, id='fragrance', ingredients_inci=['Aqua', 'Parfum']), dict(base, id='unknown', ingredients_inci=[])]
        rows = apply_product_hard_guards(candidates, budget_max=float(intent.budget_range), disliked_ingredients=kwargs['disliked_ingredients'], stable_key=lambda p: p['id'], ingredient_filter=ns['_filter_disliked_ingredients'])
        self.assertEqual([p['id'] for p in rows], ['valid'])
        self.assertEqual(a.memory, {}, 'Request constraints must not become saved profile data here')

    def test_vague_request_still_only_asks_category(self):
        r = resolve_product_turn('請推薦一個', conversation_flow='auto')
        self.assertTrue(r['needs_clarification'])
        self.assertEqual(r['intent_patch'], {})


if __name__ == '__main__':
    signal.signal(signal.SIGALRM, lambda *_: (_ for _ in ()).throw(TimeoutError('Offline deadline')))
    signal.alarm(20)
    with patch('socket.socket.connect', side_effect=AssertionError('Network prohibited')):
        unittest.main()
