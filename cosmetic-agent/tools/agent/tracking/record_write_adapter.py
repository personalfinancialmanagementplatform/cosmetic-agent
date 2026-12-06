"""Trusted in-process confirmed write adapter; caller must authenticate the user."""
from copy import deepcopy

from app.services.mcp_registry import DEFAULT_MCP_REGISTRY
from tools.agent.tracking.skin_save_tool import save_skin_record


def write_confirmed_skin_record(store, payload, *, image_confidence=None, registry=DEFAULT_MCP_REGISTRY):
    payload = deepcopy(payload)
    def persist():
        result = save_skin_record(store, payload["user_id"], payload["record"],
                                  idempotency_key=payload["idempotency_key"])
        return result
    return registry.call(agent_id="skin-tracking", server_id="blink-skin-records",
                         tool_id="record.write", payload=payload, handler=persist,
                         image_confidence=image_confidence)
