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

from app.services.agent_harness import AgentHarness, DEFAULT_HARNESS, HarnessResult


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


@dataclass(frozen=True)
class MCPToolSpec:
    id: str
    description: str
    input_schema: Mapping[str, Any]
    read_only: bool = True


@dataclass(frozen=True)
class MCPServerSpec:
    id: str
    description: str
    tools: tuple[MCPToolSpec, ...]


class MCPRegistry:
    def __init__(
        self,
        *,
        servers: Iterable[MCPServerSpec],
        permissions: Mapping[str, Iterable[str]],
        harness: AgentHarness = DEFAULT_HARNESS,
    ) -> None:
        self._servers = {server.id: server for server in servers}
        self._tools = {
            f"{server.id}:{tool.id}": tool
            for server in self._servers.values()
            for tool in server.tools
        }
        self._permissions = {
            agent_id: frozenset(tool_ids)
            for agent_id, tool_ids in permissions.items()
        }
        self._harness = harness

    def server_catalog(self) -> tuple[MCPServerSpec, ...]:
        return tuple(self._servers.values())

    def allowed_tools(self, agent_id: str) -> frozenset[str]:
        return self._permissions.get(agent_id, frozenset())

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
        self._validate_input(self._tools[qualified_id], payload)
        context = self._harness.create_context(
            agent_id=agent_id,
            trace_id=trace_id,
            handoffs=handoffs,
            conflict_retries=conflict_retries,
            image_confidence=image_confidence,
            metadata={"mcp.server": server_id, "mcp.tool": tool_id},
        )
        return self._harness.run(context=context, payload=payload, handler=handler)

    @staticmethod
    def _validate_input(tool: MCPToolSpec, payload: Mapping[str, Any]) -> None:
        schema = tool.input_schema
        for required_name in schema.get("required", ()):
            if required_name not in payload:
                raise MCPInputValidationError(
                    f"missing required input for {tool.id}: {required_name}"
                )
        properties = schema.get("properties", {})
        for name, value in payload.items():
            rule = properties.get(name)
            if not isinstance(rule, Mapping):
                continue
            if rule.get("type") == "string" and not isinstance(value, str):
                raise MCPInputValidationError(f"{name} must be a string")
            if (
                isinstance(value, str)
                and int(rule.get("minLength", 0)) > len(value)
            ):
                raise MCPInputValidationError(f"{name} is shorter than minLength")


_STRING = {"type": "string", "minLength": 1}

DEFAULT_MCP_REGISTRY = MCPRegistry(
    servers=(
        MCPServerSpec(
            id="blink-profile",
            description="會員膚質、偏好與禁忌成分的唯讀切片",
            tools=(
                MCPToolSpec("profile.read", "讀取最小必要會員輪廓", {"type": "object"}),
                MCPToolSpec("preference.read", "讀取偏好與禁忌成分", {"type": "object"}),
            ),
        ),
        MCPServerSpec(
            id="blink-product",
            description="商品目錄與評論資料",
            tools=(
                MCPToolSpec("catalog.search", "依結構化需求搜尋商品", {"type": "object"}),
                MCPToolSpec("review.read", "讀取商品評論摘要", {"type": "object"}),
            ),
        ),
        MCPServerSpec(
            id="blink-knowledge",
            description="GraphRAG、美妝知識與成分風險規則",
            tools=(
                MCPToolSpec(
                    "knowledge.search",
                    "查詢可追溯的知識節點",
                    {"type": "object", "properties": {"query": _STRING}, "required": ["query"]},
                ),
                MCPToolSpec(
                    "risk.check",
                    "回傳成分衝突、法規旗標與證據節點",
                    {"type": "object", "properties": {"query": _STRING}, "required": ["query"]},
                ),
            ),
        ),
        MCPServerSpec(
            id="blink-skin",
            description="膚況觀察、照片品質與時序紀錄",
            tools=(
                MCPToolSpec("context.read", "讀取一致版本的膚況摘要", {"type": "object"}),
                MCPToolSpec("photo.observe", "產生非診斷照片觀察", {"type": "object"}),
                MCPToolSpec("record.write", "寫入已確認的膚況紀錄", {"type": "object"}, read_only=False),
            ),
        ),
    ),
    permissions={
        "root-orchestrator": {
            "blink-profile:profile.read",
            "blink-profile:preference.read",
            "blink-product:catalog.search",
            "blink-product:review.read",
            "blink-knowledge:knowledge.search",
            "blink-knowledge:risk.check",
            "blink-skin:context.read",
            "blink-skin:photo.observe",
        },
        "product-recommendation": {
            "blink-profile:preference.read",
            "blink-product:catalog.search",
            "blink-product:review.read",
            "blink-knowledge:risk.check",
            "blink-skin:context.read",
        },
        "knowledge-agent": {
            "blink-knowledge:knowledge.search",
            "blink-knowledge:risk.check",
        },
        "skin-observation": {
            "blink-skin:photo.observe",
            "blink-skin:context.read",
        },
        "skin-tracking": {
            "blink-skin:context.read",
            "blink-skin:record.write",
        },
    },
)
