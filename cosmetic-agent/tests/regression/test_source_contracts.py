"""BLINK AI 離線回歸測試。

只讀取 Python 原始碼，不 import 專案、不連線資料庫、GetZep 或模型。
目的：在重啟 API 前，先攔截語法錯誤、端點消失及 Root Agent
關鍵分流順序遭到意外修改等問題。
"""

from __future__ import annotations

import ast
import unittest
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]
API_FILE = PROJECT_ROOT / "api" / "api_server.py"
ORCHESTRATOR_FILE = PROJECT_ROOT / "agents" / "root" / "orchestrator.py"
OBSERVABILITY_FILE = PROJECT_ROOT / "core" / "observability.py"
CHAT_GUARD_FILE = PROJECT_ROOT / "app" / "security" / "chat_guard.py"
MEMORY_SERVICE_FILE = PROJECT_ROOT / "tools" / "getzep" / "conversation_memory_service.py"
GUEST_SESSION_ROUTE_FILE = PROJECT_ROOT / "app" / "api" / "routes" / "guest_session.py"
CONVERSATION_ROUTE_FILE = PROJECT_ROOT / "app" / "api" / "routes" / "conversations.py"
CHAT_ROUTE_FILE = PROJECT_ROOT / "app" / "api" / "routes" / "chat.py"


def read_source(path: Path) -> str:
    if not path.is_file():
        raise AssertionError(f"找不到必要檔案：{path}")
    return path.read_text(encoding="utf-8")


class PythonSyntaxContracts(unittest.TestCase):
    def test_critical_files_compile(self) -> None:
        for path in (
            API_FILE,
            ORCHESTRATOR_FILE,
            OBSERVABILITY_FILE,
            CHAT_GUARD_FILE,
            MEMORY_SERVICE_FILE,
            GUEST_SESSION_ROUTE_FILE,
            CONVERSATION_ROUTE_FILE,
            CHAT_ROUTE_FILE,
        ):
            with self.subTest(file=str(path.relative_to(PROJECT_ROOT))):
                source = read_source(path)
                compile(source, str(path), "exec")


class ApiContracts(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.source = read_source(API_FILE)
        cls.guest_session_source = read_source(GUEST_SESSION_ROUTE_FILE)
        cls.conversation_route_source = read_source(CONVERSATION_ROUTE_FILE)
        cls.chat_route_source = read_source(CHAT_ROUTE_FILE)

    def test_existing_critical_routes_still_exist(self) -> None:
        expected_main_contracts = (
            ("health", ("/api/v1/health", "create_health_router")),
            ("identity", ("/api/auth/identity", "app.include_router(auth_router)")),
        )
        for route_name, markers in expected_main_contracts:
            with self.subTest(route=route_name):
                self.assertTrue(any(marker in self.source for marker in markers))
        self.assertIn("create_conversation_router(", self.source)
        self.assertIn('@router.get("/api/chat/history")', self.conversation_route_source)
        self.assertIn('@router.post("/api/chat/message")', self.chat_route_source)
        self.assertIn('@router.post("/api/v1/session/clear")', self.chat_route_source)
        self.assertIn("create_chat_router(", self.source)

    def test_observability_is_installed(self) -> None:
        self.assertIn(
            "from core.observability import install_observability",
            self.source,
        )
        self.assertIn("install_observability(", self.source)

    def test_chat_response_keeps_frontend_contract(self) -> None:
        self.assertIn('result["route"]', self.chat_route_source)
        self.assertIn('result["sessionId"]', self.chat_route_source)

    def test_chat_security_is_applied_to_every_paid_route(self) -> None:
        self.assertEqual(self.chat_route_source.count("await deps.begin_chat_security(request, req, user_id)"), 3)
        self.assertEqual(
            self.chat_route_source.count("await deps.guard_conversation_creation(request, user_id)"),
            3,
        )
        self.assertIn('request.headers.get("idempotency-key"', self.source)
        self.assertIn("await deps.finish_chat_security(guard_ticket)", self.chat_route_source)
        self.assertIn("finish_chat_security=_CHAT_GUARD.finish", self.source)
        self.assertIn("CHAT_SECURITY_LOG_HMAC_SECRET", self.source)
        self.assertIn("hmac.new(", self.source)

    def test_guest_identity_comes_from_signed_cookie(self) -> None:
        self.assertIn("create_guest_session_router(", self.source)
        self.assertIn('@router.post("/api/auth/guest-session")', self.guest_session_source)
        self.assertIn("signer.verify(cookie)", self.guest_session_source)
        self.assertIn("httponly=True", self.guest_session_source)
        self.assertIn('samesite="lax"', self.guest_session_source)


class OrchestratorContracts(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.source = read_source(ORCHESTRATOR_FILE)
        cls.tree = ast.parse(cls.source)

    def unique_node(self, nodes, predicate, description):
        matches = [node for node in nodes if predicate(node)]
        self.assertEqual(len(matches), 1, f"預期唯一的 Root 流程節點：{description}")
        return matches[0]

    def method(self, name):
        root = self.unique_node(
            self.tree.body,
            lambda node: isinstance(node, ast.ClassDef) and node.name == "RootAgentOrchestrator",
            "RootAgentOrchestrator",
        )
        return self.unique_node(
            root.body, lambda node: isinstance(node, ast.FunctionDef) and node.name == name, name,
        )

    @staticmethod
    def expression_matches(node, expression):
        return ast.dump(node) == ast.dump(ast.parse(expression, mode="eval").body)

    def test_root_routing_priority_is_preserved(self) -> None:
        method = self.method("_process_current_turn")

        def call(expression):
            return self.unique_node(
                ast.walk(method),
                lambda node: isinstance(node, ast.Call) and self.expression_matches(node, expression),
                expression,
            )

        def waiting_branch(flag, handler):
            # Match the actual state-consuming branch, not an earlier assignment
            # that resets stale state when switching to explicit consultation.
            branch = self.unique_node(
                method.body,
                lambda node: isinstance(node, ast.If)
                and self.expression_matches(node.test, f"self.state.{flag}"),
                flag,
            )
            self.assertTrue(any(
                isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and self.expression_matches(node.func, f"self.{handler}")
                for statement in branch.body for node in ast.walk(statement)
            ), f"{flag} 未交回 {handler}")
            return branch

        steps = [
            call("guard_input(user_input)"),
            call('user_input.startswith("cycle_")'),
            waiting_branch("is_waiting_skin_tracking", "_handle_skin_tracking_input"),
            call("self._is_experience_topic_switch(user_input)"),
            call("looks_like_experience(user_input)"),
            waiting_branch("is_waiting_rank_feedback", "_handle_rank_feedback_reply"),
            waiting_branch("is_waiting_confirm", "_handle_confirm_reply"),
            waiting_branch("is_waiting_clarification", "_handle_clarification_reply"),
            call("self._do_dispatch(self.state.intent)"),
        ]
        positions = [node.lineno for node in steps]
        self.assertEqual(positions, sorted(positions), "Root Agent 實際分支順序被改動")

    def test_skin_tracking_stays_a_priority_flow(self) -> None:
        self.assertIn(
            'elif action == "cycle_skin_tracking"',
            self.source,
        )
        self.assertIn(
            'return self._handle_skin_tracking_input("開始記錄膚況")',
            self.source,
        )

    def test_experience_topic_switch_returns_to_intent_parser(self) -> None:
        self.assertIn("EXPERIENCE_TOPIC_SWITCH_MARKERS", self.source)
        self.assertIn("ignore_history=True", self.source)

    def test_knowledge_intent_calls_knowledge_agent(self) -> None:
        branch = self.unique_node(
            ast.walk(self.method("_dispatch")),
            lambda node: isinstance(node, ast.If) and self.expression_matches(
                node.test, "intent.intent_type == IntentType.KNOWLEDGE_QUERY",
            ),
            "KNOWLEDGE_QUERY dispatch",
        )
        named_product = self.unique_node(
            branch.body,
            lambda node: isinstance(node, ast.If)
            and self.expression_matches(node.test, "should_search_named_product(intent)"),
            "named product evidence branch",
        )
        for statements in (branch.body, named_product.body):
            # Require both paths to generate through the shared validation/error
            # boundary; a call in a different intent or nested path is insufficient.
            assignment = self.unique_node(
                statements,
                lambda node: isinstance(node, ast.Assign) and isinstance(node.value, ast.Call)
                and self.expression_matches(node.value.func, "_run_knowledge_agent"),
                "knowledge response wrapper call",
            )
            arguments = {item.arg: item.value for item in assignment.value.keywords}
            self.assertTrue(self.expression_matches(arguments["user_query"], "intent.raw_query"))
            self.assertTrue(self.expression_matches(arguments["parsed_intent"], "intent"))
            self.assertIn("on_delta", arguments)

        wrapper = self.unique_node(
            self.tree.body,
            lambda node: isinstance(node, ast.FunctionDef) and node.name == "_run_knowledge_agent",
            "knowledge response wrapper",
        )
        self.assertTrue(any(
            isinstance(node, ast.Call) and self.expression_matches(node.func, "knowledge_agent_run")
            for node in ast.walk(wrapper)
        ))

    def test_agent_monitoring_decorator_remains_enabled(self) -> None:
        self.assertIn(
            "from core.observability import monitor_agent_turn",
            self.source,
        )
        self.assertIn("@monitor_agent_turn\n    def process", self.source)


class ProductEmbeddingContracts(unittest.TestCase):
    def test_product_worker_never_loads_embedding_model_in_process(self) -> None:
        product_agent = PROJECT_ROOT / "agents" / "product" / "product_agent.py"
        source = read_source(product_agent)
        self.assertNotIn("from FlagEmbedding import BGEM3FlagModel", source)
        self.assertNotIn("BGEM3FlagModel(", source)
        self.assertIn("product embedding service unavailable", source)




if __name__ == "__main__":
    unittest.main(verbosity=2)
