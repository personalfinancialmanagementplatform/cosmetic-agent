"""Trusted in-process tool gateway; this is not an external MCP transport.

Agent identity is selected by server-owned adapters, never request JSON.
Uses the existing main turn budget so each operation is charged once.
"""
from __future__ import annotations

from uuid import uuid4
import logging
from app.services.mcp_contracts import INPUTS, ContractError, bounded_json, validate, validate_output
from app.services.tool_call_budget import (
    ManagedToolError, call_managed_tool, tool_call_turn, record_tool_failure,
)

_LOGGER = logging.getLogger("blink.tools")
PERMISSIONS = {
    "root-orchestrator": frozenset({"member.context", "member.preferences", "skin.history"}),
    "product-recommendation": frozenset({"product.search", "knowledge.safety"}),
    "knowledge-agent": frozenset({"knowledge.query"}),
    "skin-tracking": frozenset({"skin.record"}),
}


class MCPPermissionDenied(ManagedToolError):
    code = "mcp_permission_denied"


class MCPToolNotFound(ManagedToolError):
    code = "mcp_tool_not_found"


class MCPInputValidationError(ManagedToolError):
    code = "mcp_input_validation_error"


class MCPOutputValidationError(ManagedToolError):
    code = "mcp_output_validation_error"


class ToolReportedFailure(ManagedToolError):
    code = "tool_reported_failure"


def invoke_tool(tool_name, handler, /, *args, agent_id, payload, **kwargs):
    """Validate and authorize before invocation; preserve original return values."""
    task_id = str(uuid4())
    operation = tool_name if tool_name in INPUTS else "unknown_tool"
    started = False
    with tool_call_turn() as turn:
        try:
            if tool_name not in INPUTS:
                raise MCPToolNotFound("Tool is not registered")
            if tool_name not in PERMISSIONS.get(agent_id, frozenset()):
                raise MCPPermissionDenied("Tool is not allowed for this agent")
            try:
                bounded_json(payload)
                validate(payload, INPUTS[tool_name])
            except ContractError:
                raise MCPInputValidationError("Invalid tool input") from None

            def checked_handler():
                nonlocal started
                started = True
                output = handler(*args, **kwargs)
                try:
                    validate_output(tool_name, output)
                except ContractError:
                    # Do not forward an invalid output or repeat an already-run write.
                    raise MCPOutputValidationError("Invalid tool output") from None
                return output

            output = call_managed_tool(tool_name, checked_handler)
            failed = isinstance(output, dict) and output.get("status") in {"error", "degraded"}
            if failed:
                failure = record_tool_failure(
                    ToolReportedFailure(), operation=operation, task_id=task_id,
                    code="knowledge_generation_unavailable" if tool_name == "knowledge.query" else None,
                    retryable=tool_name != "skin.record",
                )
                output = {**output, **failure}
            _LOGGER.info("Managed operation completed", extra={
                "event": "managed_tool_completed", "operation": operation,
                "trace_id": turn.trace_id, "task_id": task_id,
                "status": "degraded" if failed else "completed",
            })
            return output
        except Exception as error:
            record_tool_failure(error, operation=operation, task_id=task_id,
                retryable=not (tool_name == "skin.record" and started))
            raise
