"""Offline fault injection: no services, model clients, secrets or network."""
from datetime import date
from decimal import Decimal
from unittest.mock import Mock
from uuid import UUID
import json
import logging
import pytest

from app.services.mcp_registry import (
    invoke_tool, MCPPermissionDenied, MCPToolNotFound,
    MCPInputValidationError, MCPOutputValidationError,
)
from app.services.tool_call_budget import (
    tool_call_turn, with_tool_call_budget, finalize_tool_budget,
    failure_payload, ToolCallLimitExceeded,
)
from core.observability import JsonFormatter


def call(handler, payload=None, **kwargs):
    return invoke_tool("product.search", handler, agent_id="product-recommendation",
        payload={"query": "find lotion"} if payload is None else payload, **kwargs)


@pytest.mark.parametrize("name,agent,error", [
    ("skin.record", "product-recommendation", MCPPermissionDenied),
    ("product.search", "untrusted", MCPPermissionDenied),
    ("not.registered", "root-orchestrator", MCPToolNotFound),
])
def test_permissions_prevent_execution(name, agent, error):
    handler = Mock()
    with tool_call_turn() as turn, pytest.raises(error):
        invoke_tool(name, handler, agent_id=agent, payload={"query": "test"})
    handler.assert_not_called()
    assert turn.calls == 0
    assert turn.failures[0]["error_code"] == error.code


@pytest.mark.parametrize("payload", [
    {}, {"query": 12}, {"query": True}, {"query": "\u200b  "},
    {"query": "a" * 4001}, {"query": "valid", "agent_id": "skin-tracking"},
    {"query": float("nan")}, {"query": "a", "extra": "x" * 65536},
    {"query": "a", "extra": object()},
])
def test_bad_inputs_do_not_execute(payload):
    handler = Mock()
    with tool_call_turn() as turn, pytest.raises(MCPInputValidationError):
        call(handler, payload)
    handler.assert_not_called()
    assert turn.calls == 0


def test_nested_and_cyclic_payloads_are_bounded():
    cyclic = {}; cyclic["self"] = cyclic
    with pytest.raises(MCPInputValidationError):
        call(Mock(), cyclic)


@pytest.mark.parametrize("output", [None, [], {}, {"products": "wrong"},
    {"products": [None]}, {"products": [], "warnings": [12]},
    {"products": [], "extra": float("inf")},
    {"products": [], "extra": "x" * (2 * 1024 * 1024)},
])
def test_bad_outputs_are_not_forwarded_or_retried(output):
    handler = Mock(return_value=output)
    with tool_call_turn() as turn, pytest.raises(MCPOutputValidationError):
        call(handler)
    handler.assert_called_once()
    assert turn.calls == 1


def test_valid_history_dates_and_decimal_preserve_original_values():
    value = {"concern_hints": [], "risk_flags": [],
             "raw": {"date": date(2026, 12, 6), "number": Decimal("300.50")}}
    assert invoke_tool("skin.history", lambda: value, agent_id="root-orchestrator",
        payload={"user_id": "fixture", "purpose": "test"}) is value


@pytest.mark.parametrize("name,agent,output", [
    ("knowledge.query", "knowledge-agent", {}),
    ("knowledge.safety", "product-recommendation", {"status": "success"}),
    ("skin.record", "skin-tracking", {"reply": "ok", "done": "yes"}),
])
def test_incomplete_domain_outputs_are_rejected(name, agent, output):
    payload = {"query": "test"} if name != "skin.record" else {"user_id": "fixture", "message": "confirm"}
    with pytest.raises(MCPOutputValidationError):
        invoke_tool(name, lambda: output, agent_id=agent, payload=payload)


def test_nested_gateway_uses_existing_shared_budget_once(monkeypatch):
    monkeypatch.setenv("TOOL_CALL_LIMITS_ENABLED", "1")
    safety = Mock(return_value={"status": "success", "payload": {}})
    def product():
        invoke_tool("knowledge.safety", safety, agent_id="product-recommendation", payload={"query": "test"})
        return {"products": []}
    with tool_call_turn() as turn:
        call(product)
        assert turn.calls == 2
        call(lambda: {"products": []})
        call(lambda: {"products": []})
        fifth = Mock()
        with pytest.raises(ToolCallLimitExceeded):
            call(fifth)
        fifth.assert_not_called()
    with tool_call_turn() as fresh:
        call(lambda: {"products": []})
        assert fresh.calls == 1
        assert fresh.trace_id != turn.trace_id


def test_caught_nested_failure_remains_degraded_with_original_trace(caplog):
    caplog.set_level(logging.INFO, logger="blink.tools")
    secret = "PRIVATE_CANARY_NOT_FOR_OUTPUT"
    @with_tool_call_budget
    def run():
        def product():
            try:
                invoke_tool("knowledge.safety", Mock(side_effect=RuntimeError(secret)),
                    agent_id="product-recommendation", payload={"query": secret})
            except RuntimeError:
                pass
            return {"products": [{"id": "fixture"}], "reply": "partial"}
        return call(product)
    result = run()
    assert result["status"] == "degraded"
    assert result["products"] == [{"id": "fixture"}]
    failures = [r for r in caplog.records if getattr(r, "event", "") == "managed_tool_failed"]
    assert len(failures) == 1
    assert failures[0].operation == "knowledge.safety"
    assert result["task_id"] == failures[0].task_id
    assert result["trace_id"] == failures[0].trace_id
    formatted = JsonFormatter().format(failures[0])
    assert json.loads(formatted)["trace_id"] == result["trace_id"]
    assert secret not in formatted + str(result) + caplog.text


def test_reported_failure_keeps_partial_content():
    with tool_call_turn():
        output = call(lambda: {"products": [{"id": "fixture"}], "status": "degraded", "reply": "partial"})
        result = finalize_tool_budget(output)
    payload = failure_payload({**result, "internal_debug": "private"})
    assert payload["products"] == [{"id": "fixture"}]
    assert payload["error_code"] == "tool_reported_failure"
    assert "partial" in payload["message"]
    assert "internal_debug" not in payload


def test_failed_write_not_advertised_as_safe_to_repeat():
    handler = Mock(return_value={"done": True})
    with tool_call_turn() as turn, pytest.raises(MCPOutputValidationError):
        invoke_tool("skin.record", handler, agent_id="skin-tracking",
            payload={"user_id": "fixture", "message": "confirm"})
    handler.assert_called_once()
    assert turn.failures[0]["retryable"] is False


def test_exception_trace_survives_turn_cleanup_and_wrapping():
    @with_tool_call_budget
    def run():
        call(Mock(side_effect=RuntimeError("private")))
    try:
        run()
    except RuntimeError as original:
        try:
            raise ValueError("outer private") from original
        except ValueError as outer:
            response = failure_payload(error=outer)
        assert response["trace_id"] == original._managed_failure["trace_id"]
        assert response["task_id"] == original._managed_failure["task_id"]
    UUID(response["trace_id"])
    UUID(response["task_id"])
    assert "private" not in str(response)


@pytest.mark.parametrize("output", [
    {"reply": "ok"},
    {"reply": "ok", "done": False, "session": None},
])
def test_skin_flow_requires_resumable_state(output):
    with pytest.raises(MCPOutputValidationError):
        invoke_tool("skin.record", lambda: output, agent_id="skin-tracking",
            payload={"user_id": "fixture", "message": "confirm"})


def test_successful_skin_contract_stays_compatible():
    value = {"reply": "saved", "done": True, "session": None}
    assert invoke_tool("skin.record", lambda: value, agent_id="skin-tracking",
        payload={"user_id": "fixture", "message": "confirm"}) is value


def test_known_knowledge_error_code_matches_trace_log(caplog):
    from app.services.knowledge_errors import KnowledgeServiceUnavailable
    with pytest.raises(KnowledgeServiceUnavailable) as error:
        invoke_tool("knowledge.query", Mock(side_effect=KnowledgeServiceUnavailable("embedding_unavailable")),
            agent_id="knowledge-agent", payload={"query": "test"})
    result = failure_payload(error=error.value)
    assert result["error_code"] == "embedding_unavailable"
    record = next(r for r in caplog.records if getattr(r, "task_id", None) == result["task_id"])
    assert record.error_code == result["error_code"]
