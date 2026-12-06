"""MCP-style tool catalogue and minimum-permission enforcement.

The initial transport remains in-process so existing BLINK agents keep their
stable function interfaces.  This registry is the single authorization point
that can later be placed behind an MCP JSON-RPC transport without changing the
agents' permission model.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Callable, Iterable, Mapping, TypeVar

from app.services.agent_harness import AgentHarness, DEFAULT_HARNESS, HarnessResult, mark_degraded, traced_tool_call
from app.services.mcp_contracts import INPUTS, OUTPUTS, ContractError, bounded_json, validate, validate_output


T = TypeVar("T")
_LOGGER = logging.getLogger("blink.mcp")


class MCPToolError(RuntimeError):
    code = "mcp_tool_error"


class MCPPermissionDenied(MCPToolError):
    code = "mcp_permission_denied"


class MCPToolNotFound(MCPToolError):
    code = "mcp_tool_not_found"


class MCPInputValidationError(MCPToolError):
    code = "mcp_input_validation_error"


class MCPOutputValidationError(MCPToolError):
    code = "mcp_output_validation_error"


@dataclass(frozen=True)
class MCPToolSpec:
    id: str
    description: str
    input_schema: Mapping[str, Any]
    read_only: bool = True
    output_schema: Mapping[str, Any] | None = None


@dataclass(frozen=True)
class MCPServerSpec:
    id: str
    description: str
    tools: tuple[MCPToolSpec, ...]
    data_source: str = ""
    owner: str = ""


class MCPRegistry:
    def __init__(
        self,
        *,
        servers: Iterable[MCPServerSpec],
        permissions: Mapping[str, Iterable[str]],
        legacy_tool_aliases: Mapping[tuple[str, str], tuple[str, str]] | None = None,
        harness: AgentHarness = DEFAULT_HARNESS,
    ) -> None:
        server_list = tuple(servers)
        self._servers = {server.id: server for server in server_list}
        if len(self._servers) != len(server_list):
            raise ValueError("MCP server ids must be unique")
        self._tools = {
            f"{server.id}:{tool.id}": tool
            for server in self._servers.values()
            for tool in server.tools
        }
        if len(self._tools) != sum(len(server.tools) for server in server_list):
            raise ValueError("MCP tool ids must be unique within each server")
        self._permissions = {
            agent_id: frozenset(tool_ids)
            for agent_id, tool_ids in permissions.items()
        }
        self._legacy_tool_aliases = dict(legacy_tool_aliases or {})
        self._harness = harness
        self._validate_permissions()
        self._validate_legacy_aliases()

    def server_catalog(self) -> tuple[MCPServerSpec, ...]:
        return tuple(self._servers.values())

    def allowed_tools(self, agent_id: str) -> frozenset[str]:
        """Return canonical qualified tools; legacy names are call-only aliases."""
        return self._permissions.get(agent_id, frozenset())

    def resolve_tool(self, *, server_id: str, tool_id: str) -> tuple[str, str]:
        """Resolve one compatibility alias to its source-owned canonical tool."""
        return self._legacy_tool_aliases.get((server_id, tool_id), (server_id, tool_id))

    @traced_tool_call
    def call(
        self,
        *,
        agent_id: str,
        server_id: str,
        tool_id: str,
        payload: Mapping[str, Any],
        handler: Callable[[], T],
        trace_id: str | None = None,
        handoffs: int = 0,
        conflict_retries: int = 0,
        image_confidence: float | None = None,
    ) -> HarnessResult:
        requested_server_id, requested_tool_id = server_id, tool_id
        server_id, tool_id = self.resolve_tool(
            server_id=requested_server_id,
            tool_id=requested_tool_id,
        )
        qualified_id = f"{server_id}:{tool_id}"
        if qualified_id not in self._tools:
            raise MCPToolNotFound(f"unknown MCP tool: {qualified_id}")
        if qualified_id not in self.allowed_tools(agent_id):
            _LOGGER.warning(
                "mcp_call_denied agent=%s server=%s tool=%s",
                agent_id,
                server_id,
                tool_id,
            )
            raise MCPPermissionDenied(
                f"agent {agent_id!r} is not authorized for {qualified_id!r}"
            )
        tool = self._tools[qualified_id]
        try:
            self._validate_input(tool, payload)
            if tool_id == "record.write" and payload.get("source") == "photo":
                if image_confidence is None or not payload.get("observation_id"):
                    raise MCPInputValidationError("photo-derived records require observation_id and image_confidence")
        except MCPInputValidationError:
            mark_degraded("mcp_input_validation_error")
            raise
        context = self._harness.create_context(
            agent_id=agent_id,
            trace_id=trace_id,
            handoffs=handoffs,
            conflict_retries=conflict_retries,
            image_confidence=image_confidence,
            metadata={
                "mcp.server": server_id,
                "mcp.tool": tool_id,
                "mcp.requested_server": requested_server_id,
                "mcp.requested_tool": requested_tool_id,
            },
        )
        def checked_handler():
            output = handler()
            if tool.output_schema is not None:
                try:
                    if tool_id in OUTPUTS and tool.output_schema == OUTPUTS[tool_id]:
                        validate_output(tool_id, output)
                    else:
                        bounded_json(output, max_bytes=2 * 1024 * 1024)
                        validate(output, tool.output_schema, "output")
                except ContractError as exc:
                    raise MCPOutputValidationError(str(exc)) from None
            return output
        result = self._harness.run(context=context, payload=payload, handler=checked_handler)
        _LOGGER.info("mcp_call_completed tool=%s trace_id=%s task_id=%s status=%s",
                     qualified_id, result.trace_id, result.task_id, result.status)
        return result

    def _validate_permissions(self) -> None:
        unknown = sorted(
            tool_id
            for tool_ids in self._permissions.values()
            for tool_id in tool_ids
            if tool_id not in self._tools
        )
        if unknown:
            raise ValueError(
                "MCP permissions reference unknown canonical tools: "
                + ", ".join(unknown)
            )

    def _validate_legacy_aliases(self) -> None:
        unknown = sorted(
            f"{server_id}:{tool_id}"
            for server_id, tool_id in self._legacy_tool_aliases.values()
            if f"{server_id}:{tool_id}" not in self._tools
        )
        if unknown:
            raise ValueError(
                "MCP legacy aliases reference unknown canonical tools: "
                + ", ".join(unknown)
            )

    @staticmethod
    def _validate_input(tool: MCPToolSpec, payload: Mapping[str, Any]) -> None:
        try:
            bounded_json(payload)
            validate(payload, tool.input_schema, "input")
        except ContractError as exc:
            raise MCPInputValidationError(str(exc)) from None

DEFAULT_MCP_REGISTRY = MCPRegistry(
    servers=(
        MCPServerSpec(
            id="blink-member-profile",
            description="會員膚質、偏好與禁忌成分的唯讀切片",
            tools=(
                MCPToolSpec("profile.read", "讀取最小必要會員輪廓", INPUTS["profile.read"], output_schema=OUTPUTS["profile.read"]),
                MCPToolSpec("preference.read", "讀取偏好與禁忌成分", INPUTS["preference.read"], output_schema=OUTPUTS["preference.read"]),
            ),
            data_source="PostgreSQL user_profiles、user_preferences、quiz_attempts",
            owner="Member Profile",
        ),
        MCPServerSpec(
            id="blink-product-catalog",
            description="商品目錄與結構化商品屬性",
            tools=(
                MCPToolSpec("catalog.search", "依結構化需求搜尋商品", INPUTS["catalog.search"], output_schema=OUTPUTS["catalog.search"]),
            ),
            data_source="Neo4j product catalogue / reviewed product feed",
            owner="Product Catalogue",
        ),
        MCPServerSpec(
            id="blink-product-reviews",
            description="商品評論摘要；不提供會員個別評論資料",
            tools=(
                MCPToolSpec("review.read", "讀取商品評論摘要", INPUTS["review.read"], output_schema=OUTPUTS["review.read"]),
            ),
            data_source="Reviewed product-review feed",
            owner="Product Insights",
        ),
        MCPServerSpec(
            id="blink-knowledge-graph",
            description="GraphRAG 美妝知識與可追溯證據節點",
            tools=(
                MCPToolSpec(
                    "knowledge.search",
                    "查詢可追溯的知識節點",
                    INPUTS["knowledge.search"],
                    output_schema=OUTPUTS["knowledge.search"],
                ),
            ),
            data_source="Neo4j knowledge graph / GraphRAG",
            owner="Knowledge Engineering",
        ),
        MCPServerSpec(
            id="blink-ingredient-policy",
            description="成分衝突、法規旗標與風險證據規則",
            tools=(
                MCPToolSpec(
                    "risk.check",
                    "回傳成分衝突、法規旗標與證據節點",
                    INPUTS["risk.check"],
                    output_schema=OUTPUTS["risk.check"],
                ),
            ),
            data_source="Reviewed ingredient-policy and regulatory evidence",
            owner="Safety & Compliance",
        ),
        MCPServerSpec(
            id="blink-skin-history",
            description="已確認的個人膚況時序摘要",
            tools=(
                MCPToolSpec("context.read", "讀取一致版本的膚況摘要", INPUTS["context.read"], output_schema=OUTPUTS["context.read"]),
            ),
            data_source="PostgreSQL skin_records",
            owner="Skin Tracking",
        ),
        MCPServerSpec(
            id="blink-skin-observation",
            description="照片品質與非診斷膚況觀察",
            tools=(
                MCPToolSpec("photo.observe", "產生非診斷照片觀察", INPUTS["photo.observe"], output_schema=OUTPUTS["photo.observe"]),
            ),
            data_source="Image observation model",
            owner="Vision Safety",
        ),
        MCPServerSpec(
            id="blink-skin-records",
            description="已確認的膚況紀錄寫入；不得由觀察服務直接寫入",
            tools=(
                MCPToolSpec("record.write", "寫入已確認的膚況紀錄", INPUTS["record.write"], read_only=False, output_schema=OUTPUTS["record.write"]),
            ),
            data_source="PostgreSQL skin_records",
            owner="Skin Tracking",
        ),
    ),
    permissions={
        "root-orchestrator": {
            "blink-member-profile:profile.read",
            "blink-member-profile:preference.read",
            "blink-skin-history:context.read",
        },
        "product-recommendation": {
            "blink-member-profile:preference.read",
            "blink-product-catalog:catalog.search",
            "blink-product-reviews:review.read",
            "blink-ingredient-policy:risk.check",
            "blink-skin-history:context.read",
        },
        "knowledge-agent": {
            "blink-knowledge-graph:knowledge.search",
            "blink-ingredient-policy:risk.check",
        },
        "skin-observation": {
            "blink-skin-observation:photo.observe",
            "blink-skin-history:context.read",
        },
        "skin-tracking": {
            "blink-skin-history:context.read",
            "blink-skin-records:record.write",
        },
    },
    legacy_tool_aliases={
        ("blink-profile", "profile.read"): ("blink-member-profile", "profile.read"),
        ("blink-profile", "preference.read"): ("blink-member-profile", "preference.read"),
        ("blink-product", "catalog.search"): ("blink-product-catalog", "catalog.search"),
        ("blink-product", "review.read"): ("blink-product-reviews", "review.read"),
        ("blink-knowledge", "knowledge.search"): ("blink-knowledge-graph", "knowledge.search"),
        ("blink-knowledge", "risk.check"): ("blink-ingredient-policy", "risk.check"),
        ("blink-skin", "context.read"): ("blink-skin-history", "context.read"),
        ("blink-skin", "photo.observe"): ("blink-skin-observation", "photo.observe"),
        ("blink-skin", "record.write"): ("blink-skin-records", "record.write"),
    },
)
