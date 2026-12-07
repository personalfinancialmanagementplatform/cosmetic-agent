"""New turn-contract regressions; fakes only, no app startup or service clients."""

import ast
import copy
import importlib.util
import json
import sys
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from schemas.intent import (
    IntentParseResult,
    IntentType,
    ProductCategory,
    SkinType,
    TexturePreference,
    ProductTurnUpdate,
    calculate_ambiguity_score,
    calculate_routing_confidence,
    calculate_task_completeness,
)
from agents.root.product_constraints import (
    apply_product_update,
    product_snapshot,
    constraint_summary,
    current_preferences,
    PRODUCT_TYPES,
)
from agents.root.conversation_state import ConversationState
from agents.root.semantic_turn import SemanticTurnMixin
from core.conversation_state import ConversationStateStore

ROOT = Path(__file__).resolve().parents[1]


def definition(path, names, ns, cls=None):
    tree = ast.parse((ROOT / path).read_text())
    nodes = [
        copy.deepcopy(n)
        for n in ast.walk(tree)
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name in names
    ]
    assert len(nodes) == len(names)
    for n in nodes:
        n.decorator_list = []
    if cls:
        nodes = [
            ast.ClassDef(name=cls, bases=[], keywords=[], body=nodes, decorator_list=[])
        ]
    exec(
        compile(
            ast.fix_missing_locations(ast.Module(body=nodes, type_ignores=[])),
            path,
            "exec",
        ),
        ns,
    )


def decision(mode="refine", edits=(), query="提高預算並換品牌", **kw):
    return IntentParseResult(
        intent_type=IntentType.FIND_PRODUCT,
        raw_query=query,
        product_turn={
            "mode": mode,
            "edits": [dict(field=f, operation=o, values=v) for f, o, v in edits],
            "resolved_query": kw.get("resolved_query"),
        },
    )


def previous():
    return IntentParseResult(
        intent_type=IntentType.FIND_PRODUCT,
        raw_query="保濕乳液500內",
        product_category="乳液",
        concern=["保濕"],
        skin_type="combination",
        budget_range="500",
        brand_preference=["原品牌"],
        texture_preference="滋潤",
        query_expansion=["舊品牌 500"],
    )


class FakeRoot(SemanticTurnMixin):
    def __init__(self):
        self.state = ConversationState()
        self.state.intent = previous()
        self.state.product_intent = previous()
        self.calls = []
        self.model = "offline-fake"

    def _refresh_intent_scores(self):
        pass

    def _do_dispatch(self, intent):
        self.calls.append(intent)
        return {"dispatched": True, "intent": intent.model_dump()}


class SemanticTurnTests(unittest.TestCase):
    def test_moisturizing_request_asks_skin_then_budget_and_recommends_without_category(self):
        root = FakeRoot()
        reply = root._handle_semantic_intent(decision(
            mode="new_search", query="我想要不粘膩的保濕產品",
            edits=[("concern", "set", ["保濕"]), ("texture_preference", "set", ["清爽"])],
        ))
        self.assertEqual(root.calls, [])
        self.assertEqual(set(root.state.product_intent.pending_product_fields), {"skin_type", "budget_range"})
        self.assertIn("你的膚質", reply["reply"])
        self.assertIn("保濕", reply["reply"])
        self.assertIn("清爽", reply["reply"])
        self.assertIn("不確定", [x["label"] for x in reply["quick_replies"]])
        self.assertNotIn("乳液", [x["label"] for x in reply["quick_replies"]])
        second = root._handle_semantic_intent(decision(
            query="混合肌", edits=[("skin_type", "set", ["combination"])],
        ))
        self.assertEqual(root.calls, [])
        self.assertIn("單品預算", second["reply"])
        self.assertNotIn("你的膚質", second["reply"])
        self.assertIn("500 元內", [x["label"] for x in second["quick_replies"]])
        root._handle_semantic_intent(decision(
            query="500內", edits=[("budget_range", "set", ["500"])],
        ))
        self.assertEqual(len(root.calls), 1)
        intent = root.calls[0]
        self.assertEqual(intent.concern, ["保濕"])
        self.assertEqual(intent.texture_preference.value, "清爽")
        self.assertEqual(intent.product_category.value, "不明")
        self.assertEqual(intent.skin_type.value, "combination")
        self.assertEqual(intent.budget_range, "500")
        self.assertIn("保濕", intent.query_expansion)
        self.assertNotIn("不明", intent.query_expansion)
        self.assertFalse(root.state.is_waiting_clarification)

    def test_complete_needs_dispatch_without_asking_user_to_choose_a_type(self):
        root = FakeRoot()
        result = root._handle_semantic_intent(decision(mode="new_search", edits=[
            ("concern", "set", ["保濕"]), ("skin_type", "set", ["dry"]),
            ("budget_range", "set", ["1000"]),
        ]))
        self.assertTrue(result["dispatched"])
        self.assertEqual(len(root.calls), 1)
        self.assertEqual(root.calls[0].product_category.value, "不明")

    def test_asking_for_help_choosing_releases_old_category_without_losing_needs(self):
        root = FakeRoot()
        result = root._handle_semantic_intent(decision(
            query="我不知道乳液還是乳霜，你幫我選",
            edits=[("product_category", "clear", [])],
        ))
        self.assertTrue(result["dispatched"])
        intent = root.calls[0]
        self.assertEqual(intent.product_category.value, "不明")
        self.assertEqual(intent.skin_type.value, "combination")
        self.assertEqual(intent.budget_range, "500")
        self.assertEqual(intent.concern, ["保濕"])
        self.assertIn("依需求挑選", constraint_summary(intent))
        self.assertNotIn("乳液", intent.query_expansion)

    def test_unsure_skin_and_unlimited_budget_are_answers_not_repeated_questions(self):
        root = FakeRoot()
        root._handle_semantic_intent(decision(mode="new_search", edits=[
            ("concern", "set", ["保濕"]), ("texture_preference", "set", ["清爽"]),
        ]))
        reply = root._handle_semantic_intent(decision(
            query="不確定膚質", edits=[("skin_type", "clear", [])],
        ))
        self.assertIn("單品預算", reply["reply"])
        self.assertNotIn("你的膚質", reply["reply"])
        root._handle_semantic_intent(decision(
            query="預算不限", edits=[("budget_range", "clear", [])],
        ))
        self.assertEqual(len(root.calls), 1)
        self.assertEqual(root.calls[0].skin_type.value, "unknown")
        self.assertIsNone(root.calls[0].budget_range)
        self.assertEqual(root.calls[0].pending_product_fields, [])

    def test_texture_refinement_does_not_reask_known_category(self):
        root = FakeRoot()
        reply = root._handle_semantic_intent(decision(
            query="我想要不粘膩的保濕產品",
            edits=[("concern", "set", ["保濕"]), ("texture_preference", "set", ["清爽"])],
        ))
        self.assertTrue(reply["dispatched"])
        self.assertEqual(len(root.calls), 1)
        self.assertEqual(root.calls[0].product_category.value, "乳液")
        self.assertEqual(root.calls[0].budget_range, "500")

    def test_guided_search_with_no_stated_goal_asks_a_need_not_a_product_type(self):
        root = FakeRoot()
        reply = root._handle_semantic_intent(decision(mode="new_search", edits=[
            ("skin_type", "clear", []), ("budget_range", "clear", []),
        ]))
        self.assertEqual(root.calls, [])
        self.assertEqual(root.state.product_intent.pending_product_fields, ["concern"])
        self.assertIn("最想改善", reply["reply"])
        self.assertNotIn("還是精華液", reply["reply"])

    def test_unknown_skin_answer_resolves_without_inventing_skin_type(self):
        root = FakeRoot()
        root._handle_semantic_intent(decision(edits=[("skin_type", "clarify", [])]))
        reply = root._handle_semantic_intent(decision(
            query="不確定膚質", edits=[("skin_type", "clear", [])],
        ))
        self.assertTrue(reply["dispatched"])
        self.assertEqual(len(root.calls), 1)
        self.assertEqual(root.calls[0].skin_type.value, "unknown")
        self.assertEqual(root.calls[0].product_category.value, "乳液")

    def test_semantic_question_dispatch_error_is_not_replaced_with_success(self):
        root = FakeRoot()
        def fail(intent):
            raise RuntimeError("isolated knowledge unavailable")
        root._do_dispatch = fail
        parsed = decision("question", resolved_query="保濕是什麼？")
        with self.assertRaisesRegex(RuntimeError, "isolated knowledge unavailable"):
            root._handle_semantic_intent(parsed)

    def test_compound_update_preserves_untouched_conditions(self):
        p = previous()
        updated = apply_product_update(
            p,
            decision(
                edits=[
                    ("budget_range", "set", ["1000"]),
                    ("brand_preference", "set", ["甲"]),
                    ("texture_preference", "set", ["清爽"]),
                    ("skin_type", "set", ["dry"]),
                ]
            ),
        )
        self.assertEqual(
            (
                updated.budget_range,
                updated.brand_preference,
                updated.texture_preference.value,
                updated.skin_type.value,
            ),
            ("1000", ["甲"], "清爽", "dry"),
        )
        self.assertEqual(updated.concern, ["保濕"])
        self.assertEqual(updated.product_category, p.product_category)
        self.assertEqual(p.budget_range, "500")
        self.assertNotIn("舊品牌 500", updated.query_expansion)

    def test_partial_edits_survive_budget_clarification(self):
        root = FakeRoot()
        a = root._handle_semantic_intent(
            decision(
                edits=[
                    ("budget_range", "clarify", []),
                    ("brand_preference", "set", ["甲"]),
                    ("texture_preference", "set", ["清爽"]),
                ]
            )
        )
        self.assertEqual(root.calls, [])
        self.assertIn("預算上限（金額）待確認", a["reply"])
        self.assertNotIn("500", a["reply"])
        root._handle_semantic_intent(
            decision(
                query="1000，也不要香精",
                edits=[
                    ("budget_range", "set", ["1000"]),
                    ("excluded_ingredients", "add", ["香料"]),
                ],
            )
        )
        self.assertEqual(len(root.calls), 1)
        self.assertEqual(root.calls[0].brand_preference, ["甲"])
        self.assertEqual(root.calls[0].excluded_ingredients, ["香料"])
        self.assertEqual(root.calls[0].pending_product_fields, [])

    def test_clear_is_persistent_and_old_preferences_cannot_return(self):
        p = apply_product_update(
            previous(),
            decision(
                edits=[
                    ("budget_range", "clear", []),
                    ("brand_preference", "clear", []),
                    ("concern", "set", ["舒緩"]),
                ]
            ),
        )
        p = apply_product_update(
            p, decision(edits=[("texture_preference", "set", ["清爽"])])
        )
        context = current_preferences(
            p,
            {
                "budget_max": 500,
                "preferred_brands": ["原品牌"],
                "preferred_effects": ["控油"],
                "avoid_ingredients": ["已確認過敏成分"],
            },
        )
        self.assertIsNone(context["budget_max"])
        self.assertEqual(context["preferred_brands"], [])
        self.assertEqual(context["preferred_effects"], ["舒緩"])
        self.assertEqual(context["avoid_ingredients"], ["已確認過敏成分"])
        self.assertIn("budget_range", p.cleared_product_fields)
        self.assertNotIn("500", constraint_summary(p))

    def test_invalid_patch_does_not_partially_change_state(self):
        root = FakeRoot()
        before = root.state.product_intent.model_dump()
        for edits in [
            [("brand_preference", "set", ["甲"]), ("budget_range", "set", ["貴一點"])],
            [("budget_range", "set", ["1000"]), ("budget_range", "clear", [])],
            [("skin_type", "add", ["dry"])],
        ]:
            with self.subTest(edits=edits):
                root._handle_semantic_intent(decision(edits=edits))
                self.assertEqual(root.calls, [])
                self.assertEqual(root.state.product_intent.model_dump(), before)

    def test_greeting_does_not_dispatch_or_read_old_preferences(self):
        root = FakeRoot()
        before = root.state.product_intent.model_dump()
        reply = root._handle_semantic_intent(decision(mode="social", query="嗨嗨嗨"))
        self.assertEqual(reply["stage"], "small_talk")
        self.assertNotIn("旅遊", reply["reply"])
        self.assertEqual(root.calls, [])
        self.assertEqual(root.state.product_intent.model_dump(), before)

    def test_denial_invalidates_topic_without_losing_independent_constraints(self):
        root = FakeRoot()
        root.state.history = [{"role": "assistant", "content": "首爾旅遊"}]
        root.state.turn_count = 3
        root._handle_semantic_intent(
            decision(mode="correction", query="我沒有要去旅遊啊")
        )
        self.assertEqual(root.state.context_reset_turn, 3)
        self.assertEqual(root.state.history[0]["content"], "我沒有要去旅遊啊")
        self.assertEqual(root.calls, [])
        self.assertEqual(root.state.product_intent.budget_range, "500")

    def test_question_preserves_shopping_and_can_update_skin(self):
        root = FakeRoot()
        root._handle_semantic_intent(
            decision(
                mode="question",
                query="現在乾肌，怎麼保濕？",
                edits=[("skin_type", "set", ["dry"])],
                resolved_query="乾性肌膚如何保濕？",
            )
        )
        self.assertEqual(root.calls[-1].intent_type, IntentType.KNOWLEDGE_QUERY)
        root._handle_semantic_intent(
            decision(edits=[("budget_range", "set", ["1000"])])
        )
        self.assertEqual(root.calls[-1].skin_type, SkinType.DRY)
        self.assertEqual(root.calls[-1].concern, ["保濕"])

    def test_new_search_does_not_inherit_old_category_or_budget(self):
        root = FakeRoot()
        root._handle_semantic_intent(
            decision(mode="new_search", edits=[("product_category", "set", ["防曬乳"])])
        )
        self.assertEqual(root.calls[-1].product_category, ProductCategory.SUNSCREEN)
        self.assertIsNone(root.calls[-1].budget_range)

    def test_missing_contract_never_dispatches(self):
        root = FakeRoot()
        root._handle_semantic_intent(
            IntentParseResult(intent_type="unclear", raw_query="?")
        )
        self.assertEqual(root.calls, [])
        self.assertEqual(root.state.product_intent.budget_range, "500")

    def test_shared_state_roundtrip_and_legacy_state(self):
        class RedisFake:
            raw = None

            def get(self, key):
                return self.raw

            def setex(self, key, ttl, raw):
                self.raw = raw

        redis = RedisFake()
        store = ConversationStateStore(redis)
        root = FakeRoot()
        root._handle_semantic_intent(
            decision(
                edits=[
                    ("budget_range", "clarify", []),
                    ("brand_preference", "set", ["甲"]),
                ]
            )
        )
        store.save("test", "conversation", root.state)
        restored = store.load("test", "conversation", ConversationState())
        self.assertEqual(
            restored.product_intent.pending_product_fields, ["budget_range"]
        )
        self.assertEqual(restored.product_intent.brand_preference, ["甲"])
        redis.raw = json.dumps(
            {"version": 1, "state": {"intent": previous().model_dump(mode="json")}}
        )
        self.assertIsNone(
            store.load("test", "legacy", ConversationState()).product_intent
        )

    def test_no_length_based_history_merge(self):
        ns = {}
        definition(
            "agents/knowledge/knowledge_sub_agent.py",
            ["_resolve_query_for_retrieval"],
            ns,
        )
        spy = SimpleNamespace(
            _get_last_user_query=lambda _: self.fail("Must not read old history")
        )
        for q in ["嗨嗨嗨", "你在講什麼啦", "我沒有要去旅遊啊"]:
            self.assertEqual(ns["_resolve_query_for_retrieval"](spy, q, "test"), q)

    def test_parser_contract_bypasses_keyword_overrides(self):
        ns = dict(
            IntentParseResult=IntentParseResult,
            IntentType=IntentType,
            calculate_ambiguity_score=calculate_ambiguity_score,
            calculate_routing_confidence=calculate_routing_confidence,
            calculate_task_completeness=calculate_task_completeness,
            _extract_json=json.loads,
            _sanitize_concerns=lambda x: x or [],
            Any=object,
        )
        for name in [
            "_apply_knowledge_query_guard",
            "_apply_obvious_product_route_guard",
            "_apply_routing_context_guard",
        ]:
            ns[name] = lambda *a, **k: self.fail("Legacy keyword override reached")
        definition("tools/agent/intent_parser.py", ["_intent_result_from_raw"], ns)
        result = ns["_intent_result_from_raw"](
            decision(edits=[("budget_range", "clarify", [])]).model_dump_json(),
            "我要更高的價格",
            {"semantic_turn": True},
        )
        self.assertEqual(result.intent_type, IntentType.FIND_PRODUCT)
        self.assertEqual(result.product_turn.edits[0].operation, "clarify")

    def test_change_conditions_button_does_not_reset(self):
        ns = {
            "PRODUCT_TYPES": PRODUCT_TYPES,
            "IntentParseResult": IntentParseResult,
            "IntentType": IntentType,
        }
        definition("agents/root/orchestrator.py", ["_handle_cycle_action"], ns)
        root = FakeRoot()
        root._log = lambda *a: None
        before = root.state.product_intent.model_dump()
        ns["_handle_cycle_action"](root, "cycle_change_condition")
        self.assertEqual(root.state.product_intent.model_dump(), before)
        self.assertEqual(root.state.active_flow, "product_search")

    def test_root_parser_passes_snapshot_and_no_fallback(self):
        parsed = decision(edits=[("budget_range", "set", ["1000"])])
        calls = []
        ns = dict(
            IntentParseResult=IntentParseResult,
            IntentType=IntentType,
            time=time,
            parse_intent=lambda **kw: calls.append(kw) or parsed,
            observe_pipeline_stage=lambda *a: None,
        )
        definition("agents/root/orchestrator.py", ["_handle_new_input"], ns)
        root = FakeRoot()
        root._log = lambda *a: None
        root._intent_memory_context = lambda: ""
        root._routing_context = lambda: {
            "semantic_turn": True,
            "product_snapshot": product_snapshot(root.state.product_intent),
        }
        root.state.add_turn("user", "預算1000")
        ns["_handle_new_input"](root, "預算1000")
        self.assertEqual(len(calls), 1)
        self.assertFalse(calls[0]["allow_reasoning_fallback"])
        self.assertEqual(
            calls[0]["routing_context"]["product_snapshot"]["budget_range"], "500"
        )
        self.assertEqual(root.calls[-1].budget_range, "1000")


class WiringTests(unittest.TestCase):
    def test_natural_compound_followup_reaches_semantics_once(self):
        from agents.root.turn_routing import TurnRoutingMixin

        root = FakeRoot()
        root._turn_memory = None
        root._log = lambda *a: None
        root._handle_profile_interaction = lambda _: None
        root._routing_context = lambda: {"current_step": "product_results"}
        root._normalize_cycle_action = lambda _: None
        got = []
        root._handle_new_input = lambda text, **kw: (
            got.append((text, kw)) or {"handled": True}
        )
        root._handle_navigation_route = lambda *a: self.fail(
            "Single-field or fixed flow intercepted edits"
        )
        root.turn_services = SimpleNamespace(
            classify_dialogue_route=lambda text, **kw: (
                {"route": "product_search", "reason": "active"} if kw else None
            ),
            classify_freshness_query=lambda _: None,
            guard_input=lambda _: {"allowed": True},
            resolve_product_turn=lambda *a, **kw: self.fail(
                "Old resolver must not consume compound turn"
            ),
        )
        root.state.is_waiting_clarification = True
        root.state.clarify_dimension = "budget_range"
        result = TurnRoutingMixin._process_current_turn(
            root, "改1000，甲品牌，清爽，最近乾肌"
        )
        self.assertTrue(result["handled"])
        self.assertEqual(len(got), 1)
        self.assertFalse(got[0][1]["allow_reasoning_fallback"])

    def test_pending_changes_cannot_be_bypassed_by_more_button(self):
        ns = {
            "PRODUCT_TYPES": PRODUCT_TYPES,
            "IntentParseResult": IntentParseResult,
            "IntentType": IntentType,
            "constraint_summary": constraint_summary,
        }
        definition("agents/root/orchestrator.py", ["_handle_cycle_action"], ns)
        root = FakeRoot()
        root._log = lambda *a: None
        root._handle_semantic_intent(decision(edits=[("budget_range", "clarify", [])]))
        root._run_product_agent = lambda *a, **k: self.fail(
            "No query until missing budget answered"
        )
        result = ns["_handle_cycle_action"](root, "cycle_more")
        self.assertEqual(result["stage"], "product_constraints_clarification")

    def test_cancel_clears_saved_product_context(self):
        ns = {"IntentType": IntentType, "IntentParseResult": IntentParseResult}
        definition("agents/root/orchestrator.py", ["_handle_structured_action"], ns)
        root = FakeRoot()
        root._log = lambda *a: None
        root._current_dialogue_step = lambda: "product_results"
        root._clear_experience_state = lambda: None
        root._clear_skin_tracking_state = lambda: None
        ns["_handle_structured_action"](root, "cancel", "取消")
        self.assertIsNone(root.state.intent)
        self.assertIsNone(root.state.product_intent)

    def test_parser_uses_one_call_without_keyword_fast_path(self):
        from typing import Any
        from pydantic import ValidationError

        result = decision(edits=[("budget_range", "set", ["1000"])])
        calls = []
        ns = dict(
            Any=Any,
            IntentParseResult=IntentParseResult,
            IntentType=IntentType,
            SkinType=SkinType,
            ProductCategory=ProductCategory,
            TexturePreference=TexturePreference,
            ValidationError=ValidationError,
            json=json,
            OPENAI_REASONING_EFFORT="none",
            OPENAI_MODEL="offline",
            _normalize_session_history=lambda x: x or [],
            _build_current_user_content=lambda **kw: "contract",
            _fast_parse_obvious_product_query=lambda _: self.fail(
                "Keyword path reached"
            ),
            _call_openai=lambda *a, **kw: calls.append(kw) or "{}",
            _intent_result_from_raw=lambda *a: result,
            _should_try_low_fallback=lambda parsed, allowed: allowed,
        )
        definition("tools/agent/intent_parser.py", ["parse_intent"], ns)
        actual = ns["parse_intent"](
            "改1000，換品牌",
            routing_context={"semantic_turn": True},
            allow_reasoning_fallback=True,
            max_retries=9,
        )
        self.assertEqual(len(calls), 1)
        self.assertEqual(actual, result)

    def test_knowledge_generation_excludes_unresolved_old_history(self):
        ns = {}
        definition(
            "agents/knowledge/knowledge_sub_agent.py",
            ["_generate_final_pharmacist_reply"],
            ns,
        )

        class StopAfterPrompt(Exception):
            pass

        def build(evidence, memory):
            self.assertEqual(memory, "本輪：我沒有要旅遊")
            raise StopAfterPrompt()

        fake = SimpleNamespace(
            _build_evidence=lambda _: "evidence",
            _get_history=lambda _: self.fail("Old knowledge history read"),
            _build_system_prompt=build,
        )
        with self.assertRaises(StopAfterPrompt):
            ns["_generate_final_pharmacist_reply"](
                fake,
                "新的問題",
                {},
                memory_context="本輪：我沒有要旅遊",
                authoritative_context=True,
            )


class ScreenshotRegressionTests(unittest.TestCase):
    def route_root(self, route_flow):
        from tools.agent.dialogue_router import classify_dialogue_route

        root = FakeRoot()
        root.state.active_flow = route_flow
        root._turn_memory = None
        root._log = lambda *a: None
        root._handle_profile_interaction = lambda _: None
        root._routing_context = lambda: {"current_step": "product_results"}
        root._normalize_cycle_action = lambda _: None
        root._handle_navigation_route = lambda route, text: {
            "route": route,
            "input": text,
        }
        root.turn_services = SimpleNamespace(
            classify_dialogue_route=classify_dialogue_route,
            classify_freshness_query=lambda _: None,
            guard_input=lambda _: {"allowed": True},
            looks_like_experience=lambda _: False,
            resolve_product_turn=lambda *a, **kw: {"requires_intent_parser": True},
        )
        root._handle_new_input = lambda text, **kw: {"semantic_input": text}
        return root

    def test_explicit_record_request_leaves_consult_flow(self):
        from agents.root.turn_routing import TurnRoutingMixin

        root = self.route_root("skin_consult")
        result = TurnRoutingMixin._process_current_turn(root, "我要膚況紀錄")
        self.assertEqual(result["route"], "skin_record")

    def test_shopping_typo_leaves_forced_consultation(self):
        from agents.root.turn_routing import TurnRoutingMixin

        root = self.route_root("skin_consult")
        result = TurnRoutingMixin._process_current_turn(root, "我像要1000內的 美白產品")
        self.assertEqual(result["semantic_input"], "我像要1000內的 美白產品")

    def test_shopping_request_keeps_budget_and_concern_while_asking_skin(self):
        root = FakeRoot()
        root.state.intent = None
        root.state.product_intent = None
        result = root._handle_semantic_intent(
            decision(
                mode="new_search",
                query="我像要1000內的 美白產品",
                edits=[("budget_range", "set", ["1000"]), ("concern", "set", ["美白"])],
            )
        )
        self.assertEqual(root.calls, [])
        self.assertEqual(root.state.product_intent.budget_range, "1000")
        self.assertEqual(root.state.product_intent.concern, ["美白"])
        self.assertEqual(
            root.state.product_intent.pending_product_fields, ["skin_type"]
        )
        self.assertIn("1000 元以內", result["reply"])
        self.assertIn("美白", result["reply"])

    def test_final_composer_cannot_reintroduce_rejected_history(self):
        from agents.root.conversation_prompts import build_direct_answer_messages
        calls = []
        ns = dict(
            IntentParseResult=IntentParseResult,
            _knowledge_generated_reply=SimpleNamespace(get=lambda: ""),
            build_direct_answer_messages=build_direct_answer_messages,
            TERRA_MODEL="configured-gpt",
            _terra_client=SimpleNamespace(complete=lambda **kw: calls.append(kw) or "回答"),
            clean_ingredient_display=lambda text, terms: text,
        )
        definition("agents/root/orchestrator.py", ["_compose_agent_reply"], ns)
        root = FakeRoot()
        root._log = lambda *a: None
        root._profile_summary_for_prompt = lambda: "混合肌"
        root.state.history = [{"role": "assistant", "content": "首爾旅遊"}]
        ns["_compose_agent_reply"](
            root, decision(mode="question", resolved_query="玻尿酸是什麼"), "回答"
        )
        payload = json.loads(calls[0]["messages"][-1]["content"])
        self.assertEqual(payload["previous_user_messages"], [])
        self.assertEqual(payload["member_profile"], "混合肌")
        self.assertEqual(calls[0]["model"], "configured-gpt")


class FinalBoundaryTests(unittest.TestCase):
    def test_current_budget_wins_even_when_user_quotes_old_unlimited_condition(self):
        tree = ast.parse((ROOT / "agents/product/product_agent.py").read_text())
        run = next(
            n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "run"
        )
        nodes = []
        taking = False
        for n in run.body:
            if isinstance(n, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id == "budget_val" for t in n.targets
            ):
                taking = True
            if isinstance(n, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id == "trend_request" for t in n.targets
            ):
                break
            if taking:
                nodes.append(n)
        intent = apply_product_update(
            previous(),
            decision(
                query="以前預算不限，現在改1000",
                edits=[("budget_range", "set", ["1000"])],
            ),
        )
        ns = {
            "intent": intent,
            "positive_amount": lambda v: v,
            "_parse_budget": lambda v: float(v) if v else None,
            "preference_context": {"budget_max": 500},
        }
        exec(
            compile(
                ast.Module(body=nodes, type_ignores=[]),
                "product_budget_boundary",
                "exec",
            ),
            ns,
        )
        self.assertEqual(ns["budget_val"], 1000)

    def test_semantic_schema_matches_provider_contract(self):
        tree = ast.parse((ROOT / "tools/agent/intent_parser.py").read_text())
        nodes = []
        for n in tree.body:
            source = ast.unparse(n)
            if isinstance(n, ast.Assign) and source.startswith(
                ("INTENT_JSON_SCHEMA =", "_CONSTRAINT_FIELDS =", "INTENT_JSON_SCHEMA[")
            ):
                nodes.append(n)
            elif isinstance(n, ast.Expr) and source.startswith("INTENT_JSON_SCHEMA["):
                nodes.append(n)
        ns = {}
        exec(
            compile(ast.Module(body=nodes, type_ignores=[]), "provider_schema", "exec"),
            ns,
        )
        schema = ns["INTENT_JSON_SCHEMA"]

        def check(obj):
            if isinstance(obj, dict):
                if obj.get("type") == "object":
                    self.assertEqual(set(obj["required"]), set(obj["properties"]))
                    self.assertFalse(obj["additionalProperties"])
                for v in obj.values():
                    check(v)
            elif isinstance(obj, list):
                for v in obj:
                    check(v)

        check(schema)
        nested = schema["properties"]["product_turn"]["anyOf"][1]
        self.assertEqual(
            set(nested["properties"]["mode"]["enum"]),
            set(ProductTurnUpdate.model_fields["mode"].annotation.__args__),
        )


class GuidedCategoryTests(unittest.TestCase):
    def test_cross_category_guidance_rejects_body_makeup_and_unknown_use(self):
        tree = ast.parse((ROOT / "agents/product/product_agent.py").read_text())
        wanted = {"_GENERIC_PRODUCT_CATEGORIES", "_CATEGORY_KEYWORDS", "_FACIAL_CATEGORIES",
                  "_BODY_PRODUCT_MARKERS", "_MAKEUP_PRODUCT_MARKERS", "_PRODUCT_TYPE_BY_CATEGORY"}
        ns = {}
        for node in tree.body:
            if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id in wanted for t in node.targets):
                exec(compile(ast.Module(body=[node], type_ignores=[]), "category_constants", "exec"), ns)
        definition("agents/product/product_agent.py", ["_matches_requested_category"], ns)
        match = ns["_matches_requested_category"]
        for category, name in [("乳液", "清爽保濕乳液"), ("乳霜", "臉部保濕乳霜"), ("精華液", "保濕精華液")]:
            with self.subTest(category=category):
                self.assertTrue(match({"category": category, "name": name}, None, facial_scope=True))
        for item in [
            {"name": "身體保濕乳液", "category": "乳液", "product_type": "lotion"},
            {"name": "護手乳霜", "category": "乳霜", "product_type": "cream_gel"},
            {"name": "保濕妝前乳", "category": "乳液", "product_type": "lotion"},
            {"name": "不明用途商品", "category": "其他"},
        ]:
            with self.subTest(item=item["name"]):
                self.assertFalse(match(item, None, facial_scope=True))
        self.assertFalse(match({"name": "保濕乳霜", "category": "乳霜", "product_type": "cream_gel"}, "乳液", facial_scope=True))
        self.assertTrue(match({"name": "保濕乳液", "category": "乳液", "product_type": "lotion"}, "乳液", facial_scope=True))


if __name__ == "__main__":
    unittest.main()
