"""Bounded regression of real routing functions with no app/model/DB imports.

Only selected AST definitions are executed. All external dependencies are fakes;
the pure dialogue classifier is loaded from source. No server is started.
"""
from __future__ import annotations

import ast
import asyncio
import copy
import importlib.util
import json
import os
from pathlib import Path
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from fastapi.encoders import jsonable_encoder
from app.services.knowledge_errors import KnowledgeServiceUnavailable
from app.services.tool_call_budget import ManagedToolError, failure_payload

ROOT = Path(__file__).resolve().parents[1]


def definitions(path, names, namespace, *, cls=None):
    sources = [ROOT / path]
    if path == "agents/root/orchestrator.py":
        sources.extend(ROOT / "agents/root" / name for name in (
            "conversation_prompts.py", "clarification.py", "profile_context.py", "turn_routing.py",
        ))
    tree = ast.Module(body=[node for source in sources for node in ast.parse(source.read_text()).body], type_ignores=[])
    selected = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.name in names:
            node = copy.deepcopy(node)
            node.decorator_list = []
            selected.append(node)
    if len(selected) != len(names):
        raise AssertionError(f"Missing source definitions: {names}")
    if cls:
        selected = [ast.ClassDef(name=cls, bases=[], keywords=[], body=selected, decorator_list=[])]
    module = ast.fix_missing_locations(ast.Module(body=selected, type_ignores=[]))
    exec(compile(module, str(ROOT / path), "exec"), namespace)
    if path == "agents/root/orchestrator.py" and cls:
        namespace[cls].turn_services = property(lambda self: SimpleNamespace(**namespace))


def pure_module(path):
    spec = importlib.util.spec_from_file_location("offline_dialogue", ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module



class FakeRouter:
    def __init__(self):
        self.routes = {}

    def post(self, path):
        def register(function):
            self.routes[path] = function
            return function
        return register

    get = post


class FakeResponse:
    def __init__(self, content=None, *, status_code=200, **kwargs):
        self.status_code = status_code
        self.body_iterator = content
        self.body = json.dumps(content).encode() if isinstance(content, dict) else None
        self.background = kwargs.get("background")


async def noop(*args, **kwargs):
    return None


async def fake_threadpool(function, *args, **kwargs):
    return function(*args, **kwargs)


class ChatEndpointRegression(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        asyncio.get_running_loop().slow_callback_duration = 1.0

    def router(self, process):
        namespace = {
            "asyncio": asyncio, "json": json, "time": time,
            "APIRouter": FakeRouter, "JSONResponse": FakeResponse,
            "StreamingResponse": FakeResponse, "BackgroundTask": lambda fn: fn,
            "run_in_threadpool": fake_threadpool,
            "prepare_freshness_context": noop,
            "normalize_conversation_id": lambda value: (value or "default").strip() or "default",
            "observe_pipeline_stage": lambda *args: None,
            "KnowledgeServiceUnavailable": KnowledgeServiceUnavailable,
            "ManagedToolError": ManagedToolError, "failure_payload": failure_payload,
            "jsonable_encoder": jsonable_encoder,
        }
        definitions("app/api/routes/chat.py", {"create_chat_router", "_release_stream_resources_when_done"}, namespace)
        released = []

        async def release():
            released.append("permit")

        ticket = SimpleNamespace(acquired=True, release=release)

        async def reserve():
            return ticket

        async def wait_for_ticket(ticket):
            return 0.0

        async def history(**kwargs):
            return ["existing message"]

        deps = SimpleNamespace(
            chat_user_id=lambda *args: "fixture-user", begin_chat_security=noop,
            reserve_chat_ticket=reserve, wait_for_chat_ticket=wait_for_ticket,
            get_agent_with_profile=lambda **kwargs: SimpleNamespace(process=process),
            enforce_conversation_limit=history, guard_conversation_creation=noop,
            finish_chat_security=noop, completed_conversation_limit=lambda *args: {},
            stage_to_route=lambda stage: "fixture-stage", get_agent=lambda *args: None,
        )
        return namespace["create_chat_router"](deps), released

    async def call(self, router, path, message, action=None):
        req = SimpleNamespace(uid="fixture-user", cid="fixture-chat", message=message, flow="skin_consult", action=action)
        request = SimpleNamespace(headers={})
        response = await asyncio.wait_for(router.routes[path](req, request), timeout=2)
        if path.endswith("/stream"):
            async def consume():
                return "".join([chunk async for chunk in response.body_iterator])
            return await asyncio.wait_for(consume(), timeout=2)
        return response

    async def test_raw_text_flow_and_action_are_preserved_at_all_entries(self):
        for path in ["/api/v1/chat", "/api/chat/message", "/api/chat/message/stream"]:
            for text in ["你好", "cycle_skin_tracking", "__knowledge_consult__:保濕是什麼"]:
                with self.subTest(path=path, text=text):
                    received = []
                    def process(message, **kwargs):
                        received.append((message, kwargs))
                        return {"reply": "fixture", "stage": "dispatch"}
                    router, released = self.router(process)
                    await self.call(router, path, text, "record_location")
                    self.assertEqual(received[0][0], text)
                    self.assertEqual(received[0][1]["conversation_flow"], "skin_consult")
                    self.assertEqual(received[0][1]["action"], "record_location")
                    if path.endswith("/stream"):
                        self.assertTrue(callable(received[0][1]["on_delta"]))
                    self.assertEqual(released, ["permit"])

    async def test_agent_flow_switch_is_not_overwritten_by_requested_flow(self):
        for path in ["/api/chat/message", "/api/chat/message/stream"]:
            router, _ = self.router(lambda *args, **kwargs: {"reply": "fixture", "stage": "skin_tracking", "route": "skin_record"})
            result = await self.call(router, path, "cycle_skin_tracking")
            if isinstance(result, str):
                block = next(block for block in result.split("\n\n") if "event: done" in block)
                result = json.loads(next(line[6:] for line in block.splitlines() if line.startswith("data: ")))
            self.assertEqual(result["route"], "skin_record")

    async def test_knowledge_failures_keep_structured_503_and_sse_error(self):
        def failed(*args, **kwargs):
            raise KnowledgeServiceUnavailable("embedding_unavailable")
        for path in ["/api/v1/chat", "/api/chat/message", "/api/chat/message/stream"]:
            router, released = self.router(failed)
            result = await self.call(router, path, "什麼是保濕？")
            if isinstance(result, str):
                self.assertIn("event: error", result)
                self.assertNotIn("event: done", result)
                self.assertIn('"error_code": "embedding_unavailable"', result)
            else:
                self.assertEqual(result.status_code, 503)
                self.assertEqual(json.loads(result.body)["error_code"], "embedding_unavailable")
            self.assertEqual(released, ["permit"])


class RootRoutingRegression(unittest.TestCase):
    def setUp(self):
        classifier = pure_module("tools/agent/dialogue_router.py")
        self.calls = []
        self.guard_calls = []
        self.env = patch.dict(os.environ, {"TEMPORAL_FRESHNESS_GUARD_ENABLED": "0"})
        self.env.start()
        self.addCleanup(self.env.stop)

        def knowledge(**kwargs):
            self.calls.append(kwargs)
            return {"reply": "fixture answer"}

        def guard(text):
            self.guard_calls.append(text)
            return {"allowed": True}

        self.namespace = {
            "os": os, "classify_dialogue_route": classifier.classify_dialogue_route,
            "guard_input": guard, "_run_knowledge_agent": knowledge,
            "_explicit_skin_consult_intent": lambda query: {"query": query},
            "KnowledgeServiceUnavailable": KnowledgeServiceUnavailable,
            "IntentType": SimpleNamespace(KNOWLEDGE_QUERY=SimpleNamespace(value="knowledge_query")),
        }
        definitions("agents/root/orchestrator.py", {"_clean_internal_user_message"}, self.namespace)
        definitions("agents/root/orchestrator.py", {
            "_process_current_turn", "_handle_navigation_route", "_handle_cycle_action",
            "_normalize_cycle_action", "_handle_structured_action",
        }, self.namespace, cls="IsolatedRoot")
        root = self.root = self.namespace["IsolatedRoot"]()
        root.user_id = "fixture-user"
        root.conversation_id = "fixture-chat"
        state = root.state = SimpleNamespace(
            active_flow="skin_consult", history=[], turn_count=0, intent=None,
            is_waiting_clarification=False, clarify_dimension="", is_waiting_confirm=False,
            is_waiting_rank_feedback=False, is_waiting_skin_tracking=False, skin_session=None,
            is_waiting_experience_product=False, is_waiting_experience_detail=False,
            last_products=[], seen_product_ids=set(),
        )
        def add_turn(role, text):
            state.history.append({"role": role, "text": text})
            state.turn_count += 1
        state.add_turn = add_turn
        root._log = lambda *args: None
        root._turn_memory = None
        root._handle_profile_interaction = lambda text: None
        root._routing_context = lambda: {"current_step": "idle"}
        root._current_dialogue_step = lambda: "idle"
        root._memory_prompt = lambda: "fixture-memory"
        root._emergency_result = lambda reason: {"route": "emergency"}
        def clear_experience():
            state.is_waiting_experience_product = False
            state.is_waiting_experience_detail = False
        def clear_tracking():
            state.is_waiting_skin_tracking = False
            state.skin_session = None
        root._clear_experience_state = clear_experience
        root._clear_skin_tracking_state = clear_tracking
        def track(text, **kwargs):
            state.active_flow = "skin_record"
            return {"route": "skin_record", "stage": "skin_tracking", "input": text}
        root._handle_skin_tracking_input = track

    def test_greeting_and_incomplete_input_do_not_call_guard_or_knowledge(self):
        self.root.state.is_waiting_confirm = True
        for text, stage in [("你好", "small_talk"), ("我想……", "incomplete_utterance")]:
            result = self.root._process_current_turn(text, conversation_flow="skin_consult")
            self.assertEqual(result["stage"], stage)
        self.assertEqual(self.guard_calls, [])
        self.assertEqual(self.calls, [])

    def test_cycle_quick_reply_changes_to_skin_record(self):
        result = self.root._process_current_turn("cycle_skin_tracking", conversation_flow="skin_consult")
        self.assertEqual(result["route"], "skin_record")
        self.assertEqual(self.calls, [])

    def test_natural_record_request_bypasses_stale_product_confirmation(self):
        self.root.state.is_waiting_confirm = True
        result = self.root._process_current_turn("幫我記錄今天臉很乾燥", conversation_flow="skin_consult")
        self.assertEqual(result["route"], "skin_record")
        self.assertFalse(self.root.state.is_waiting_confirm)
        self.assertEqual(self.calls, [])

    def test_explicit_consult_bypasses_stale_states_and_keeps_stream_callback(self):
        for field in ["is_waiting_clarification", "is_waiting_confirm", "is_waiting_rank_feedback", "is_waiting_skin_tracking", "is_waiting_experience_product"]:
            setattr(self.root.state, field, True)
        callback = lambda text: None
        text = "保濕成分有什麼差別？"
        result = self.root._process_current_turn(text, conversation_flow="skin_consult", on_delta=callback)
        self.assertEqual(result["route"], "skin_consult")
        self.assertEqual(self.calls[0]["user_query"], text)
        self.assertIs(self.calls[0]["on_delta"], callback)
        self.assertFalse(self.root.state.is_waiting_skin_tracking)
        self.assertFalse(self.root.state.is_waiting_confirm)

    def test_legacy_consult_quick_reply_keeps_clean_query(self):
        result = self.root._process_current_turn("__knowledge_consult__:保濕是什麼", conversation_flow="product_search")
        self.assertEqual(self.calls[0]["user_query"], "保濕是什麼")
        self.assertEqual(result["route"], "skin_consult")

    def test_explicit_action_and_emergency_win_before_consult(self):
        result = self.root._process_current_turn("左臉", conversation_flow="skin_consult", explicit_action="record_location")
        self.assertEqual(result["route"], "skin_record")
        result = self.root._process_current_turn("嘴唇腫而且喘不過氣", conversation_flow="skin_consult")
        self.assertEqual(result["route"], "emergency")
        self.assertEqual(self.calls, [])

    def test_explicit_knowledge_error_propagates_without_success_fallback(self):
        def fail(**kwargs):
            raise KnowledgeServiceUnavailable("graph_search_unavailable")
        self.namespace["_run_knowledge_agent"] = fail
        with self.assertRaises(KnowledgeServiceUnavailable):
            # This isolated fixture covers the explicit consultation path. Free text
            # now uses the semantic parser; its dispatch failures have a separate test.
            self.root._process_current_turn("__knowledge_consult__:保濕是什麼？", conversation_flow="skin_consult")


if __name__ == "__main__":
    import signal
    signal.signal(signal.SIGALRM, lambda *_: (_ for _ in ()).throw(TimeoutError("Offline test budget exceeded")))
    signal.alarm(25)
    unittest.main()
