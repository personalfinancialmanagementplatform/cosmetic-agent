"""Direct-answer contracts with the existing GPT call replaced; no services."""
import json
from types import SimpleNamespace
import unittest
from agents.root.conversation_prompts import build_direct_answer_messages
from agents.root.profile_context import ProfileContextMixin
from core.knowledge_response_config import KnowledgeResponseConfig
if __package__:
    from .test_semantic_turn_offline import definition, FakeRoot, decision, IntentParseResult
else:
    from test_semantic_turn_offline import definition, FakeRoot, decision, IntentParseResult


class DirectAnswerTests(unittest.TestCase):
    def make_root(self, failure=False, generated=""):
        calls = []
        def complete(**kwargs):
            calls.append(kwargs)
            if failure:
                raise TimeoutError("fake")
            return "依照你剛補充的乾燥狀況與300元預算，一起討論。"
        ns = dict(
            IntentParseResult=IntentParseResult,
            _knowledge_generated_reply=SimpleNamespace(get=lambda: generated),
            build_direct_answer_messages=build_direct_answer_messages,
            TERRA_MODEL="configured-gpt",
            _terra_client=SimpleNamespace(complete=complete),
            clean_ingredient_display=lambda reply, terms: reply,
        )
        definition("agents/root/orchestrator.py", ["_compose_agent_reply"], ns, cls="Root")
        root = ns["Root"]()
        root.state = SimpleNamespace(history=[
            {"role": "user", "content": "混合肌，預算500"},
            {"role": "assistant", "content": "你要去首爾旅遊"},
            {"role": "user", "content": "最近很乾，改成300，還想知道保養順序"},
        ])
        root._profile_summary_for_prompt = lambda: "膚質：混合肌；過敏：香精"
        root._log = lambda *a: None
        return root, calls

    def test_latest_request_profile_and_combined_needs_reach_same_gpt(self):
        root, calls = self.make_root()
        root._turn_product_result = {"products": [], "message": "本次未找到", "warnings": []}
        result = root._compose_agent_reply(None, "找不到符合條件的保養品", user_query="最近很乾，改成300，還想知道保養順序",
            turn_result={"intent": {"budget_range": "300", "skin_type": "combination"}})
        self.assertIn("乾燥", result)
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0]["model"], "configured-gpt")
        self.assertEqual(calls[0]["timeout_seconds"], 20)
        payload = json.loads(calls[0]["messages"][-1]["content"])
        self.assertEqual(payload["current_constraints"]["budget_range"], "300")
        self.assertIn("香精", payload["member_profile"])
        self.assertNotIn("首爾", json.dumps(payload, ensure_ascii=False))
        self.assertEqual(payload["product_search"]["products"], [])
        self.assertIn("保養順序", payload["current_request"])

    def test_no_search_and_zero_matches_are_distinct(self):
        root, calls = self.make_root()
        root._compose_agent_reply(None, "請補充", turn_result={"stage": "clarification"})
        self.assertIsNone(json.loads(calls[0]["messages"][-1]["content"])["product_search"])

    def test_greeting_uses_gpt_even_after_a_knowledge_intent(self):
        root, calls = self.make_root()
        intent = IntentParseResult(intent_type="knowledge_query", raw_query="舊問題")
        root._compose_agent_reply(intent, "嗨", user_query="嗨", turn_result={"stage": "small_talk"})
        self.assertEqual(len(calls), 1)
        self.assertEqual(json.loads(calls[0]["messages"][-1]["content"])["current_request"], "嗨")

    def test_already_generated_knowledge_is_not_generated_again(self):
        root, calls = self.make_root(generated="GPT已回答")
        self.assertEqual(root._compose_agent_reply(None, "GPT已回答"), "GPT已回答")
        self.assertEqual(calls, [])

    def test_timeout_retains_authoritative_result_without_retry(self):
        root, calls = self.make_root(failure=True)
        self.assertEqual(root._compose_agent_reply(None, "尚未確認，沒有保存"), "尚未確認，沒有保存")
        self.assertEqual(len(calls), 1)

    def test_known_member_skin_not_asked_again(self):
        root = FakeRoot()
        root.basic_profile = {"skinType": "combination"}
        result = root._handle_semantic_intent(decision(mode="new_search", edits=[
            ("budget_range", "set", ["300"]), ("concern", "set", ["美白"])], query="美白300"))
        self.assertTrue(result["dispatched"])
        self.assertEqual(root.calls[0].skin_type.value, "combination")

    def test_explicit_changed_skin_and_unsure_override_profile(self):
        for operation, values, expected in [("set", ["dry"], "dry"), ("clear", [], "unknown")]:
            root = FakeRoot()
            root.basic_profile = {"skinType": "combination"}
            root._handle_semantic_intent(decision(mode="new_search", edits=[
                ("skin_type", operation, values), ("budget_range", "set", ["300"]),
                ("concern", "set", ["保濕"]) ]))
            self.assertEqual(root.calls[0].skin_type.value, expected)
            self.assertEqual(root.basic_profile, {"skinType": "combination"})

    def test_knowledge_receives_profile_and_new_user_statements(self):
        root = ProfileContextMixin()
        root._profile_summary_for_prompt = lambda: "會員混合肌；香精過敏"
        root._turn_memory = SimpleNamespace(prompt="長期偏好", zep_context="舊背景")
        root.state = SimpleNamespace(intent=decision(), context_reset_turn=0, history=[
            {"role": "assistant", "content": "首爾旅遊"},
            {"role": "user", "content": "最近雙頰乾而且泛紅，預算改300"}])
        context = root._memory_prompt()
        self.assertIn("會員混合肌", context)
        self.assertIn("雙頰乾而且泛紅", context)
        self.assertNotIn("首爾旅遊", context)

    def test_old_taide_override_cannot_divert_conversation_model(self):
        config = KnowledgeResponseConfig.from_env({"TERRA_MODEL": "configured-gpt",
            "KNOWLEDGE_RESPONSE_PROVIDER": "taide", "KNOWLEDGE_RESPONSE_MODEL": "taide-12b"})
        self.assertEqual((config.provider, config.model, config.max_retries), ("terra", "configured-gpt", 0))

    def test_final_answer_is_before_durable_save_and_no_dispatch_rewrite(self):
        from pathlib import Path
        import ast
        tree = ast.parse((Path(__file__).parents[1]/"agents/root/orchestrator.py").read_text())
        process = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "process")
        code = ast.unparse(process)
        self.assertLess(code.index("result['reply'] = self._compose_agent_reply"), code.index("self.memory_service.finish_turn"))
        self.assertIn("self.state.history[-1]['content'] = result['reply']", code)
        dispatch = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "_do_dispatch")
        self.assertNotIn("_compose_agent_reply", ast.unparse(dispatch))
        self.assertNotIn("constraint_summary", ast.unparse(dispatch))
