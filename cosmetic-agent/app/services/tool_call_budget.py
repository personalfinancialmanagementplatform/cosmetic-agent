"""A shared, synchronous tool-call budget for one Root.process invocation.

Only explicitly managed domain calls consume slots. This is not a deadline,
SDK request counter, retry policy, or a replacement for tool authorization.
"""
from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from functools import wraps
from threading import Lock
import logging
from uuid import uuid4
from typing import Callable, TypeVar

from app.services.knowledge_errors import KnowledgeServiceUnavailable

T = TypeVar("T")
DEFAULT_MAX_CALLS = 4
LIMIT_NOTICE = "本輪已達工具呼叫上限，部分查詢或檢查尚未完成；請縮小需求後再試。"


FAILURE_NOTICE = "部分查詢或檢查未完成，請稍後再試。"
_LOGGER = logging.getLogger("blink.tools")


class ManagedToolError(RuntimeError):
    code = "managed_tool_failed"


class ToolCallLimitExceeded(ManagedToolError):
    code = "tool_call_limit_exceeded"


@dataclass
class ToolCallBudget:
    max_calls: int = DEFAULT_MAX_CALLS
    calls: int = 0
    blocked: bool = False
    trace_id: str = field(default_factory=lambda: str(uuid4()))
    failures: list[dict] = field(default_factory=list)
    _lock: Lock = field(default_factory=Lock, repr=False)

    def __post_init__(self):
        if type(self.max_calls) is not int or self.max_calls < 0:
            raise ValueError("max_calls must be a nonnegative integer")

    def reserve(self) -> None:
        # Child contexts copied to worker threads share this object and lock.
        with self._lock:
            if self.calls >= self.max_calls:
                self.blocked = True
                raise ToolCallLimitExceeded("turn tool-call limit exceeded")
            self.calls += 1


_active_budget: ContextVar[ToolCallBudget | None] = ContextVar(
    "blink_tool_call_budget", default=None
)


@contextmanager
def tool_call_turn(*, max_calls: int = DEFAULT_MAX_CALLS):
    """Nested agents reuse the outer budget; the next turn starts from zero."""
    current = _active_budget.get()
    if current is not None:
        yield current
        return
    budget = ToolCallBudget(max_calls=max_calls)
    token = _active_budget.set(budget)
    try:
        yield budget
    finally:
        _active_budget.reset(token)


def call_managed_tool(tool_name: str, handler: Callable[..., T], /, *args, **kwargs) -> T:
    """Reserve before executing, including failed attempts. No automatic retry.

    Standalone tools outside Root keep their existing behavior. A standalone
    caller that wants a limit must explicitly enter tool_call_turn().
    """
    budget = _active_budget.get()
    if budget is not None:
        budget.reserve()
    return handler(*args, **kwargs)


def record_tool_failure(error, *, operation="chat", task_id=None, code=None, retryable=True):
    """Attach safe identifiers; never log payloads or exception messages."""
    budget = _active_budget.get()
    previous = getattr(error, "_managed_failure", None) or getattr(getattr(error, "__cause__", None), "_managed_failure", None)
    if previous and (budget is None or previous["trace_id"] == budget.trace_id):
        return previous
    failure = {
        "trace_id": budget.trace_id if budget else str(uuid4()),
        "task_id": task_id or str(uuid4()),
        "error_code": code or (error.error_code if isinstance(error, KnowledgeServiceUnavailable) else
            error.code if isinstance(error, ManagedToolError) else "managed_tool_failed"),
        "retryable": retryable,
    }
    if budget:
        with budget._lock:
            budget.failures.append(failure)
    try:
        error._managed_failure = failure
    except (AttributeError, TypeError):
        pass
    _LOGGER.warning("Managed operation failed", extra={
        "event": "managed_tool_failed", "operation": operation,
        "error_type": type(error).__name__, **failure,
    })
    return failure


def finalize_tool_budget(result: dict) -> dict:
    budget = _active_budget.get()
    if budget is None:
        return result
    result = dict(result)
    result["trace_id"] = budget.trace_id
    if budget.blocked and not budget.failures:
        record_tool_failure(ToolCallLimitExceeded(), operation="turn")
    if not budget.failures:
        return result
    result.update(budget.failures[0], status="degraded")
    notice = LIMIT_NOTICE if budget.failures[0]["error_code"] == ToolCallLimitExceeded.code else FAILURE_NOTICE
    reply = str(result.get("reply") or "")
    if notice not in reply:
        result["reply"] = (reply + "\n\n" + notice).strip()
    return result


def failure_payload(result=None, *, error=None):
    """Public HTTP/SSE error with retained validated partial content."""
    public_fields = {
        "reply", "products", "cards", "quick_replies", "intent", "stage", "route",
        "sessionId", "conversationId", "conversation_limit", "replace_products",
        "trace_id", "task_id", "error_code", "retryable", "written", "record_id",
        "write_status", "action", "next_flow", "message",
    }
    result = {k: v for k, v in (result or {}).items() if k in public_fields}
    if error is not None:
        result.update(record_tool_failure(error))
        # KnowledgeServiceUnavailable owns a stable public code/message.
        if isinstance(error, KnowledgeServiceUnavailable):
            public = error.payload()
            result.update({k: public[k] for k in ('error_code', 'retryable', 'message') if k in public})
    result.setdefault("trace_id", str(uuid4()))
    result.setdefault("task_id", str(uuid4()))
    result.setdefault("error_code", "managed_tool_failed")
    result.setdefault("retryable", True)
    result["status"] = "degraded"
    result["message"] = result.get("reply") or result.get("message") or FAILURE_NOTICE
    return result


def with_tool_call_budget(function):
    """Boundary for synchronous Root.process; never reuse a previous turn."""
    @wraps(function)
    def wrapped(*args, **kwargs):
        with tool_call_turn():
            try:
                result = function(*args, **kwargs)
            except ManagedToolError as error:
                record_tool_failure(error, operation="turn")
                result = {"reply": "", "stage": "tool_failure"}
            except Exception as error:
                record_tool_failure(error, operation="turn")
                raise
            return finalize_tool_budget(result)
    return wrapped
