import pytest

from app.services.mcp_registry import (
    DEFAULT_MCP_REGISTRY,
    MCPInputValidationError,
    MCPOutputValidationError,
    MCPPermissionDenied,
    MCPRegistry,
    MCPServerSpec,
    MCPToolSpec,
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


def test_server_catalog_is_split_by_data_source_and_owner() -> None:
    servers = {server.id: server for server in DEFAULT_MCP_REGISTRY.server_catalog()}

    assert set(servers) == {
        "blink-member-profile",
        "blink-product-catalog",
        "blink-product-reviews",
        "blink-knowledge-graph",
        "blink-ingredient-policy",
        "blink-skin-history",
        "blink-skin-observation",
        "blink-skin-records",
    }
    assert [tool.id for tool in servers["blink-product-catalog"].tools] == [
        "catalog.search"
    ]
    assert [tool.id for tool in servers["blink-product-reviews"].tools] == [
        "review.read"
    ]
    assert servers["blink-skin-history"].data_source == "PostgreSQL skin_records"
    assert servers["blink-skin-records"].owner == "Skin Tracking"
    assert servers["blink-skin-records"].tools[0].read_only is False


def test_agent_allowlists_are_canonical_and_least_privilege() -> None:
    assert DEFAULT_MCP_REGISTRY.allowed_tools("root-orchestrator") == {
        "blink-member-profile:profile.read",
        "blink-member-profile:preference.read",
        "blink-skin-history:context.read",
    }
    assert DEFAULT_MCP_REGISTRY.allowed_tools("product-recommendation") == {
        "blink-member-profile:preference.read",
        "blink-product-catalog:catalog.search",
        "blink-product-reviews:review.read",
        "blink-ingredient-policy:risk.check",
        "blink-skin-history:context.read",
    }
    assert DEFAULT_MCP_REGISTRY.allowed_tools("knowledge-agent") == {
        "blink-knowledge-graph:knowledge.search",
        "blink-ingredient-policy:risk.check",
    }
    assert DEFAULT_MCP_REGISTRY.allowed_tools("skin-observation") == {
        "blink-skin-observation:photo.observe",
        "blink-skin-history:context.read",
    }
    assert DEFAULT_MCP_REGISTRY.allowed_tools("skin-tracking") == {
        "blink-skin-history:context.read",
        "blink-skin-records:record.write",
    }


def test_legacy_tool_names_resolve_without_expanding_permissions() -> None:
    assert DEFAULT_MCP_REGISTRY.resolve_tool(
        server_id="blink-knowledge", tool_id="risk.check"
    ) == ("blink-ingredient-policy", "risk.check")

    result = DEFAULT_MCP_REGISTRY.call(
        agent_id="product-recommendation",
        server_id="blink-knowledge",
        tool_id="risk.check",
        payload={"query": "維他命 A 醇"},
        handler=lambda: {
            "risk_level": "MEDIUM", "conflict_ingredients": [],
            "regulatory_flag": False, "evidence_node_ids": [],
        },
    )

    assert result.output == {
        "risk_level": "MEDIUM", "conflict_ingredients": [],
        "regulatory_flag": False, "evidence_node_ids": [],
    }
    assert "blink-knowledge:risk.check" not in DEFAULT_MCP_REGISTRY.allowed_tools(
        "product-recommendation"
    )


def test_risk_check_rejects_incomplete_output_through_legacy_alias() -> None:
    with pytest.raises(MCPOutputValidationError):
        DEFAULT_MCP_REGISTRY.call(
            agent_id="product-recommendation", server_id="blink-knowledge",
            tool_id="risk.check", payload={"query": "維他命 A 醇"},
            handler=lambda: {"risk_level": "MEDIUM"},
        )


def test_registry_rejects_permission_references_to_unknown_canonical_tools() -> None:
    with pytest.raises(ValueError, match="unknown canonical tools"):
        MCPRegistry(
            servers=(
                MCPServerSpec(
                    id="source-owned",
                    description="test source",
                    tools=(MCPToolSpec("read", "test", {"type": "object"}),),
                ),
            ),
            permissions={"agent": {"source-owned:missing"}},
        )
