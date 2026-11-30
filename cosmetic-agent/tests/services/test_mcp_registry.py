import pytest

from app.services.mcp_registry import (
    DEFAULT_MCP_REGISTRY,
    MCPInputValidationError,
    MCPPermissionDenied,
    MCPToolNotFound,
)


def test_authorized_mcp_call_runs_through_harness() -> None:
    result = DEFAULT_MCP_REGISTRY.call(
        agent_id="product-recommendation",
        server_id="blink-knowledge",
        tool_id="risk.check",
        payload={"query": "敏感肌可以用水楊酸嗎"},
        handler=lambda: {
            "risk_level": "HIGH",
            "conflict_ingredients": ["水楊酸"],
            "regulatory_flag": False,
            "evidence_node_ids": ["KG_884"],
        },
    )
    assert result.status == "completed"
    assert result.output["risk_level"] == "HIGH"


def test_unlisted_agent_tool_pair_is_denied() -> None:
    with pytest.raises(MCPPermissionDenied):
        DEFAULT_MCP_REGISTRY.call(
            agent_id="product-recommendation",
            server_id="blink-skin",
            tool_id="record.write",
            payload={},
            handler=lambda: {"written": True},
        )


def test_unknown_tool_is_rejected() -> None:
    with pytest.raises(MCPToolNotFound):
        DEFAULT_MCP_REGISTRY.call(
            agent_id="root-orchestrator",
            server_id="blink-knowledge",
            tool_id="delete.everything",
            payload={},
            handler=lambda: None,
        )


def test_tool_input_schema_is_enforced_before_handler() -> None:
    with pytest.raises(MCPInputValidationError):
        DEFAULT_MCP_REGISTRY.call(
            agent_id="knowledge-agent",
            server_id="blink-knowledge",
            tool_id="risk.check",
            payload={},
            handler=lambda: {"must_not": "run"},
        )
