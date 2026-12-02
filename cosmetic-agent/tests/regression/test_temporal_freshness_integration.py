import asyncio
from pathlib import Path
import socket
from unittest.mock import patch


def test_freshness_gate_runs_before_input_guard():
    source = Path("agents/root/orchestrator.py").read_text(encoding="utf-8")
    assert source.index("classify_freshness_query(user_input)") < source.index("guard = guard_input(user_input)")


def test_freshness_gate_is_reversible_by_environment_flag():
    source = Path("agents/root/orchestrator.py").read_text(encoding="utf-8")
    assert "TEMPORAL_FRESHNESS_GUARD_ENABLED" in source
    assert '"freshness_grounded" if grounded_reply else "freshness_guard"' in source


def test_all_chat_entrypoints_prepare_context_before_sync_agent_execution():
    # Evaluate the real route definitions with fake dependencies, not the app.
    # This covers forwarding through the SSE worker without counting call sites.
    from tests import test_chat_flow_regression_offline as fixtures

    async def check_entrypoints():
        fixture = fixtures.ChatEndpointRegression()
        message = "今天的天氣如何？"
        for path in ("/api/v1/chat", "/api/chat/message", "/api/chat/message/stream"):
            for context in ({"provider": "offline-fixture", "observed_at": "fixture-time"}, None):
                events = []

                async def prepare(raw_message):
                    assert raw_message == message
                    events.append("prepare-started")
                    await asyncio.sleep(0)  # The route must await completion.
                    events.append("prepare-completed")
                    return context

                def process(raw_message, **kwargs):
                    assert raw_message == message
                    assert events == ["prepare-started", "prepare-completed"]
                    assert "freshness_context" in kwargs
                    assert kwargs["freshness_context"] is context
                    events.append("agent-called")
                    return {"reply": "fixture reply", "stage": "fixture"}

                router, _ = fixture.router(process)
                router.routes[path].__globals__["prepare_freshness_context"] = prepare
                await fixture.call(router, path, message)
                # SSE catches producer exceptions, so verify outside the worker too.
                assert events == ["prepare-started", "prepare-completed", "agent-called"]

    with patch.object(socket.socket, "connect", side_effect=AssertionError("Network prohibited")), \
         patch.object(socket.socket, "connect_ex", side_effect=AssertionError("Network prohibited")), \
         patch.object(socket, "create_connection", side_effect=AssertionError("Network prohibited")):
        async def bounded():
            await asyncio.wait_for(check_entrypoints(), timeout=5)
        asyncio.run(bounded())


def test_all_external_freshness_domains_fail_closed_without_a_provider():
    source = Path("agents/root/orchestrator.py").read_text(encoding="utf-8")
    assert 'freshness_decision["domain"] == "weather"' not in source
    assert 'and freshness_decision["requires_external_data"]' in source
