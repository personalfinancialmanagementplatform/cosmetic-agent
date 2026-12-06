"""Actual route handlers, in-memory replay store and injected local failures."""
import json
from decimal import Decimal
from unittest.mock import Mock
import pytest
from fastapi import HTTPException
from app.api.routes.chat import create_chat_router
from app.schemas.chat import ChatRequest
from app.services.chat_job_store import ChatJobStore
from app.services.mcp_registry import invoke_tool
from app.services.tool_call_budget import with_tool_call_budget
from test_chat_routes import _AdmissionTicket, _stream_dependencies, _request


@pytest.fixture(autouse=True)
def no_remote_freshness(monkeypatch):
    async def freshness(*args):
        return {}
    monkeypatch.setattr("app.api.routes.chat.prepare_freshness_context", freshness)


def router_for(process):
    ticket = _AdmissionTicket()
    calls, finished = [], []
    agent = type("Agent", (), {"process": staticmethod(process)})()
    deps = _stream_dependencies(ticket=ticket, get_agent=lambda **kw: agent, calls=calls, finished=finished)
    return create_chat_router(deps), ticket, finished


def endpoint(router, path):
    return next(r.endpoint for r in router.routes if r.path == path)


def partial_process(*args, **kwargs):
    try:
        invoke_tool("knowledge.safety", Mock(side_effect=RuntimeError("PRIVATE_CANARY")),
            agent_id="product-recommendation", payload={"query": "test"})
    except RuntimeError:
        pass
    return {"reply": "partial answer", "products": [{"price": Decimal("300.50")}], "internal_debug": "private"}


@pytest.mark.asyncio
@pytest.mark.parametrize("path", ["/api/v1/chat", "/api/chat/message"])
async def test_http_partial_failure_is_503_with_trace_and_content(path):
    router, ticket, finished = router_for(with_tool_call_budget(partial_process))
    response = await endpoint(router, path)(ChatRequest(message="test", user_id="user-1"), _request())
    assert response.status_code == 503
    data = json.loads(response.body)
    assert data["status"] == "degraded"
    assert data["trace_id"] and data["task_id"]
    assert data["products"] == [{"price": 300.5}]
    assert "partial answer" in data["message"]
    assert "PRIVATE_CANARY" not in str(data) and "internal_debug" not in data
    assert ticket.release_count == 1 and finished == ["guard-1"]


@pytest.mark.asyncio
@pytest.mark.parametrize("mode", ["partial", "exception", "success"])
async def test_stream_job_and_replay_agree_without_rerunning(monkeypatch, mode):
    def process(*args, **kwargs):
        if mode == "exception":
            invoke_tool("knowledge.safety", Mock(side_effect=RuntimeError("PRIVATE_CANARY")),
                agent_id="product-recommendation", payload={"query": "test"})
        if mode == "partial":
            return partial_process()
        return {"reply": "answer", "products": []}
    process = Mock(wraps=with_tool_call_budget(process))
    router, ticket, finished = router_for(process)
    store = ChatJobStore()
    monkeypatch.setattr("app.api.routes.chat.chat_job_store", store)
    req = ChatRequest(message="test", user_id="user-1", conversation_id="fixture")
    stream = endpoint(router, "/api/chat/message/stream")
    response = await stream(req, _request(("Idempotency-Key", "fixture-request")))
    chunks = [x async for x in response.body_iterator]
    body = "".join(x.decode() if isinstance(x, bytes) else x for x in chunks)
    expected = "done" if mode == "success" else "error"
    block = next(b for b in body.split("\n\n") if f"event: {expected}" in b)
    payload = json.loads(next(line[6:] for line in block.splitlines() if line.startswith("data: ")))
    job = await store.get("fixture-request", user_id="user-1")
    assert job["status"] == ("completed" if mode == "success" else "failed")
    # The store keeps domain numeric values; wire serialization is JSON compatible.
    from fastapi.encoders import jsonable_encoder
    assert jsonable_encoder(job["result"]) == payload
    assert payload["trace_id"]
    if mode != "success":
        assert payload["task_id"] and payload["status"] == "degraded"
        assert "event: done" not in body
    assert "PRIVATE_CANARY" not in body
    replay = await stream(req, _request(("Idempotency-Key", "fixture-request"), ("Last-Event-ID", "0")))
    replay_text = "".join([x async for x in replay.body_iterator])
    assert payload["trace_id"] in replay_text
    assert f"event: {expected}" in replay_text
    process.assert_called_once()
    assert ticket.release_count == 1 and finished == ["guard-1"]


@pytest.mark.asyncio
async def test_http_auth_error_not_relabelled_as_service_failure():
    def denied(*args, **kwargs):
        raise HTTPException(status_code=401, detail="login required")
    router, ticket, finished = router_for(denied)
    with pytest.raises(HTTPException) as error:
        await endpoint(router, "/api/chat/message")(ChatRequest(message="test"), _request())
    assert error.value.status_code == 401
    assert ticket.release_count == 1
