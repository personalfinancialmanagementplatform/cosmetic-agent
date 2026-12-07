"""Offline tests: no app startup, database connection or model imports.

Integration tests compile the actual methods with dependency stubs, retaining
production call sites and error handling rather than importing GPU clients.
"""
import ast
import asyncio
import copy
from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context
from pathlib import Path
from threading import Barrier
from types import SimpleNamespace
from unittest.mock import Mock
import time

import pytest

from app.services.tool_call_budget import (
    FAILURE_NOTICE, ManagedToolError, LIMIT_NOTICE, ToolCallBudget, ToolCallLimitExceeded, call_managed_tool,
    finalize_tool_budget, tool_call_turn, with_tool_call_budget,
)
from app.services.mcp_registry import invoke_tool
from app.services.knowledge_errors import KnowledgeServiceUnavailable
from core.turn_data import with_turn_data, turn_value

@pytest.fixture(autouse=True)
def enable_legacy_limits(monkeypatch):
    monkeypatch.setenv("TOOL_CALL_LIMITS_ENABLED", "1")


ROOT = Path(__file__).resolve().parents[2]


def load_functions(path, names, namespace):
    """Use exact function bodies, including actual decorator ordering."""
    tree = ast.parse((ROOT / path).read_text())
    selected = [copy.deepcopy(n) for n in ast.walk(tree)
                if isinstance(n, ast.FunctionDef) and n.name in names]
    assert len(selected) == len(names)
    module = ast.Module(body=selected, type_ignores=[])
    exec(compile(ast.fix_missing_locations(module), str(path), "exec"), namespace)
    return namespace


def test_fifth_call_never_executes_even_after_new_nested_context():
    handler = Mock(return_value="ok")
    with tool_call_turn() as outer:
        for _ in range(4):
            with tool_call_turn(max_calls=100) as child:
                assert child is outer
                assert call_managed_tool("different.agent", handler) == "ok"
        with pytest.raises(ToolCallLimitExceeded):
            call_managed_tool("fifth", handler)
        assert handler.call_count == 4
    with tool_call_turn() as next_turn:
        call_managed_tool("new.turn", handler)
        assert next_turn.calls == 1


def test_exception_cleanup_and_failed_attempts_count():
    with pytest.raises(ValueError):
        with tool_call_turn(max_calls=1):
            call_managed_tool("fail", Mock(side_effect=ValueError("failure")))
    with tool_call_turn(max_calls=1) as budget:
        with pytest.raises(ValueError):
            call_managed_tool("fail", Mock(side_effect=ValueError()))
        with pytest.raises(ToolCallLimitExceeded):
            call_managed_tool("retry", Mock())
        assert budget.calls == 1
    # Tools outside Root do not inherit the ended turn's exhausted budget.
    assert call_managed_tool("standalone", lambda: 42) == 42


def test_caught_limit_still_marks_partial_results_once():
    @with_tool_call_budget
    def process():
        for _ in range(4):
            call_managed_tool("tool", lambda: None)
        try:
            call_managed_tool("fifth", lambda: pytest.fail("must not execute"))
        except ToolCallLimitExceeded:
            pass
        return finalize_tool_budget({"reply": "partial", "products": [{"id": "test"}]})
    result = process()
    assert result["status"] == "degraded"
    assert result["error_code"] == "tool_call_limit_exceeded"
    assert result["reply"].count(LIMIT_NOTICE) == 1
    assert result["products"] == [{"id": "test"}]


def test_separate_threads_have_independent_turns():
    barrier = Barrier(2)
    def request():
        with tool_call_turn() as budget:
            barrier.wait(timeout=3)
            for _ in range(4):
                call_managed_tool("tool", lambda: None)
            return budget.calls
    with ThreadPoolExecutor(2) as pool:
        jobs = [pool.submit(request) for _ in range(2)]
        assert [j.result(timeout=5) for j in jobs] == [4, 4]


def test_parallel_children_cannot_race_past_shared_limit():
    with tool_call_turn() as budget:
        def child():
            try:
                call_managed_tool("child", lambda: None)
                return True
            except ToolCallLimitExceeded:
                return False
        with ThreadPoolExecutor(8) as pool:
            jobs = [pool.submit(copy_context().run, child) for _ in range(16)]
            assert sum(job.result(timeout=5) for job in jobs) == 4
        assert budget.calls == 4


def test_separate_async_requests_have_independent_contexts():
    async def request():
        with tool_call_turn() as budget:
            for _ in range(4):
                await asyncio.sleep(0)
                call_managed_tool("tool", lambda: None)
            return budget.calls
    async def run():
        return await asyncio.gather(request(), request())
    assert asyncio.run(run()) == [4, 4]


@pytest.mark.parametrize("limit", [-1, True, 1.2, "4"])
def test_invalid_limits_rejected(limit):
    with pytest.raises(ValueError):
        ToolCallBudget(max_calls=limit)


def test_zero_limit_blocks_before_side_effect():
    handler = Mock()
    with tool_call_turn(max_calls=0), pytest.raises(ToolCallLimitExceeded):
        call_managed_tool("write", handler)
    handler.assert_not_called()


def root_process_namespace():
    noop = lambda fn: fn
    ns = dict(with_tool_call_budget=with_tool_call_budget, with_turn_data=with_turn_data,
              with_turn_memory=noop, shared_conversation_state=noop,
              _with_knowledge_stream=noop, monitor_agent_turn=noop,
              invoke_tool=invoke_tool, ManagedToolError=ManagedToolError,
              call_managed_tool=call_managed_tool, finalize_tool_budget=finalize_tool_budget,
              ToolCallLimitExceeded=ToolCallLimitExceeded, time=time,
              observe_pipeline_stage=lambda *a, **k: None,
              _clean_internal_user_message=lambda x: x)
    return load_functions("agents/root/orchestrator.py", {"process"}, ns)


def fake_agent(dispatch):
    return SimpleNamespace(
        state=SimpleNamespace(active_flow="auto"), user_id="guest-offline-test",
        basic_profile={}, _pending_profile_sync=None,
        _prepare_profile_context=Mock(return_value=None), user_analysis_bridge=SimpleNamespace(load=Mock(return_value={})),
        title_service=SimpleNamespace(maybe_title_conversation=Mock(return_value=False)),
        memory=SimpleNamespace(durable_sync=False),
        memory_service=SimpleNamespace(finish_turn=Mock(), finish_error_turn=Mock()),
        _log=Mock(), _process_current_turn=dispatch,
    )


def test_actual_root_turn_limits_and_saves_degraded_reply():
    calls = Mock()
    def dispatch(*a, **kw):
        for _ in range(3):
            call_managed_tool("downstream", calls)
        return {"reply": "must not reach"}
    agent = fake_agent(dispatch)
    process = root_process_namespace()["process"]
    result = process(agent, "offline test")
    # Member context + preferences consumed two, so only two more can execute.
    assert calls.call_count == 2
    assert result["status"] == "degraded"
    assert LIMIT_NOTICE in result["reply"]
    assert agent.memory_service.finish_turn.call_args.args[0] == result["reply"]
    assert agent.memory_service.finish_turn.call_args.kwargs["metadata"]["trace_id"] == result["trace_id"]
    calls.reset_mock()
    process(agent, "next turn")
    assert calls.call_count == 2


def test_actual_root_normal_four_call_reply_unchanged():
    def dispatch(*a, **kw):
        call_managed_tool("product", lambda: None)
        call_managed_tool("knowledge", lambda: None)
        return {"reply": "normal reply", "products": []}
    agent = fake_agent(dispatch)
    result = root_process_namespace()["process"](agent, "offline test")
    assert result["reply"] == "normal reply"
    assert result["products"] == []
    assert result["trace_id"]
    assert "status" not in result


def test_actual_knowledge_wrapper_preserves_limit_error():
    handler = Mock(return_value={"reply": "answer"})
    ns = load_functions("agents/root/orchestrator.py", {"_run_knowledge_agent"}, dict(
        invoke_tool=invoke_tool, ManagedToolError=ManagedToolError,
              call_managed_tool=call_managed_tool, knowledge_agent_run=handler,
        KnowledgeServiceUnavailable=KnowledgeServiceUnavailable,
        ToolCallLimitExceeded=ToolCallLimitExceeded))
    with tool_call_turn(max_calls=0), pytest.raises(ToolCallLimitExceeded):
        ns["_run_knowledge_agent"](user_query="offline")
    handler.assert_not_called()


def test_actual_skin_handler_does_not_clear_or_save_blocked_draft():
    handler = Mock()
    ns = load_functions("agents/root/orchestrator.py", {"_handle_skin_tracking_input"}, dict(
        invoke_tool=invoke_tool, ManagedToolError=ManagedToolError,
              call_managed_tool=call_managed_tool, skin_tracking_run=handler,
        ToolCallLimitExceeded=ToolCallLimitExceeded))
    draft = {"phase": "confirm"}
    agent = SimpleNamespace(state=SimpleNamespace(skin_session=draft),
                            memory=SimpleNamespace(user_id="test"),
                            _clear_skin_tracking_state=Mock())
    with tool_call_turn(max_calls=0), pytest.raises(ToolCallLimitExceeded):
        ns["_handle_skin_tracking_input"](agent, "confirm", action="record_confirm")
    handler.assert_not_called()
    agent._clear_skin_tracking_state.assert_not_called()
    assert agent.state.skin_session is draft


def test_actual_a2a_safety_fifth_call_preserves_products_and_marks_degraded():
    product = Mock(return_value={"products": [{"id": "offline-product"}], "warnings": []})
    knowledge = Mock(return_value={"status": "success", "payload": {}})
    ns = load_functions("tools/a2a/productknowledge_orchestrator.py",
        {"run", "_call_knowledge_agent_for_safety"}, dict(
            IntentParseResult=object, product_agent_run=product, knowledge_agent_run=knowledge,
            product_knowledge_gate=SimpleNamespace(needs_knowledge_agent=lambda _: {"reason": "test", "decision": True}),
            invoke_tool=invoke_tool, ManagedToolError=ManagedToolError,
              call_managed_tool=call_managed_tool, ToolCallLimitExceeded=ToolCallLimitExceeded,
            LIMIT_NOTICE=LIMIT_NOTICE, FAILURE_NOTICE=FAILURE_NOTICE))
    intent = SimpleNamespace(raw_query="offline test", skin_type=SimpleNamespace(value="normal"))
    with tool_call_turn() as budget:
        for _ in range(3):
            call_managed_tool("context", lambda: None)
        result = call_managed_tool("product.search", ns["run"], intent)
        result = finalize_tool_budget(result)
        assert budget.calls == 4
        assert result["products"] == [{"id": "offline-product"}]
        assert result["status"] == "degraded"
        assert LIMIT_NOTICE in result["warnings"]
    knowledge.assert_not_called()
    product.assert_called_once()


def test_actual_history_cache_only_reserves_on_cache_miss():
    from copy import deepcopy
    loader = Mock(return_value={"concern_hints": ["offline"], "risk_flags": []})
    ns = load_functions("tools/a2a/skin_product_bridge.py", {"get_skin_context"}, dict(
        Any=object, deepcopy=deepcopy, turn_value=turn_value,
        invoke_tool=invoke_tool, ManagedToolError=ManagedToolError,
              call_managed_tool=call_managed_tool, _load_skin_context=loader))
    @with_turn_data
    def request():
        with tool_call_turn() as budget:
            ns["get_skin_context"]("user-a")
            ns["get_skin_context"]("user-a")
            assert budget.calls == 1
    request()
    request()
    assert loader.call_count == 2


def test_actual_knowledge_reported_error_keeps_original_task():
    handler = Mock(return_value={"status": "error", "reply": "temporarily unavailable"})
    ns = load_functions("agents/root/orchestrator.py", {"_run_knowledge_agent"}, dict(
        invoke_tool=invoke_tool, knowledge_agent_run=handler,
        KnowledgeServiceUnavailable=KnowledgeServiceUnavailable, ManagedToolError=ManagedToolError))
    with tool_call_turn() as turn, pytest.raises(KnowledgeServiceUnavailable) as caught:
        ns["_run_knowledge_agent"](user_query="offline")
    assert caught.value._managed_failure == turn.failures[0]
    assert caught.value._managed_failure["error_code"] == "knowledge_generation_unavailable"
    assert len(turn.failures) == 1



def test_actual_preference_failure_is_explicit_in_managed_mode():
    from typing import Any
    ns = load_functions("tools/user/user_analysis_context_bridge.py", {"load"}, dict(
        Any=Any, postgres_connection=Mock(side_effect=RuntimeError("private database error"))))
    bridge = SimpleNamespace(enabled=True)
    assert ns["load"](bridge, {"skin_type": "dry"}) == {"skin_type": "dry"}
    with pytest.raises(RuntimeError, match="^Preference context unavailable$"):
        ns["load"](bridge, strict=True)


def test_actual_history_database_failure_is_not_empty_success():
    from typing import Any
    ns = load_functions("tools/a2a/skin_product_bridge.py", {"_load_skin_context"}, dict(
        Any=Any, postgres_skin_record_store=SimpleNamespace(query=Mock(side_effect=RuntimeError("private")))))
    with pytest.raises(RuntimeError, match="^Skin history unavailable$"):
        ns["_load_skin_context"]("fixture", "test")


def test_disabled_limits_keep_counting_and_do_not_retry_automatically(monkeypatch):
    monkeypatch.delenv("TOOL_CALL_LIMITS_ENABLED", raising=False)
    handler = Mock(return_value={"status": "error"})
    with tool_call_turn() as budget:
        for _ in range(8):
            call_managed_tool("failed.tool", handler)
        assert budget.calls == 8
        assert budget.retries == 7
        assert not budget.blocked
    assert handler.call_count == 8


def test_disabled_actual_root_retains_trace_without_limit_degradation(monkeypatch):
    monkeypatch.setenv("TOOL_CALL_LIMITS_ENABLED", "0")
    calls = Mock()
    def dispatch(*args, **kwargs):
        for _ in range(8):
            call_managed_tool("downstream", calls)
        return {"reply": "complete"}
    agent = fake_agent(dispatch)
    result = root_process_namespace()["process"](agent, "offline test")
    assert calls.call_count == 8
    assert result["reply"] == "complete"
    assert result["trace_id"]
    assert "error_code" not in result


def test_retry_limit_can_be_reenabled():
    from app.services.tool_call_budget import ToolRetryLimitExceeded
    handler = Mock(return_value={"status": "error"})
    with tool_call_turn(max_calls=100) as budget:
        for _ in range(3):
            call_managed_tool("failed.tool", handler)
        with pytest.raises(ToolRetryLimitExceeded):
            call_managed_tool("failed.tool", handler)
        assert budget.retries == 2
    assert handler.call_count == 3
