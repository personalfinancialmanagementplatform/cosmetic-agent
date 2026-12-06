"""Explicit, turn-bound reuse of validated safety consultation evidence.

Internal Python handoff only: never deserialize this receipt from a client.
No persistent, global, cross-member or cross-turn result cache is created.
"""
from copy import deepcopy
from dataclasses import dataclass
from typing import Any

from app.services.mcp_contracts import ContractError, validate_output
from app.services.tool_call_budget import current_tool_trace_id


@dataclass(frozen=True)
class CheckedProductSafety:
    user_id: str
    conversation_id: str
    trace_id: str
    _intent: dict[str, Any]
    _result: dict[str, Any]

    def result_for(self, intent, *, user_id, conversation_id):
        if (not current_tool_trace_id() or self.trace_id != current_tool_trace_id()
                or self.user_id != user_id or self.conversation_id != conversation_id
                or self._intent != intent.model_dump(mode="json")):
            return None
        # Callers receive a copy so product processing cannot alter the receipt.
        return deepcopy(self._result)


def capture_product_safety(result, intent, *, user_id, conversation_id):
    """Only successful structured evidence from this trusted Root call is reusable."""
    trace_id = current_tool_trace_id()
    if not trace_id or not user_id or not conversation_id:
        return None
    if not isinstance(result, dict) or result.get("status") not in {"success", "completed"}:
        return None
    try:
        validate_output("knowledge.safety", result)
    except ContractError:
        # A valid prose answer need not contain reusable structured evidence.
        # The existing product safety lookup remains responsible in this case.
        return None
    return CheckedProductSafety(user_id, conversation_id, trace_id,
                                deepcopy(intent.model_dump(mode="json")), deepcopy(result))
