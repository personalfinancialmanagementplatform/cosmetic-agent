"""A shared, synchronous tool-call budget for one Root.process invocation.

Only explicitly managed domain calls consume slots. This is not a deadline,
SDK request counter or a replacement for tool authorization. Failed tools may
be retried at most twice per turn when TOOL_CALL_LIMITS_ENABLED=1.
Limits are disabled by default; counters, permissions and error tracing remain.
"""
from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from functools import wraps
from threading import Lock
import logging
import os
from uuid import uuid4
from typing import Callable, Mapping, TypeVar

from app.services.knowledge_errors import KnowledgeServiceUnavailable

T = TypeVar("T")
DEFAULT_MAX_CALLS = 4
DEFAULT_MAX_RETRIES = 2
LIMIT_NOTICE = "本輪已達工具呼叫上限，部分查詢或檢查尚未完成；請縮小需求後再試。"


FAILURE_NOTICE = "部分查詢或檢查未完成，請稍後再試。"
_LOGGER = logging.getLogger("blink.tools")


class ManagedToolError(RuntimeError):
    code = "managed_tool_failed"


class ToolCallLimitExceeded(ManagedToolError):
    code = "tool_call_limit_exceeded"


class ToolRetryLimitExceeded(ManagedToolError):
    code = "tool_retry_limit_exceeded"


@dataclass
class ToolCallBudget:
    enforce_limits: bool = field(kw_only=True, default_factory=lambda: os.getenv("TOOL_CALL_LIMITS_ENABLED", "0").strip().lower() in {"1", "true", "yes", "on"})
    max_calls: int = DEFAULT_MAX_CALLS
    max_retries: int = DEFAULT_MAX_RETRIES
    retries: int = 0
    failed_tools: set[str] = field(default_factory=set)
    blocked_code: str | None = None
    calls: int = 0
    blocked: bool = False
    trace_id: str = field(default_factory=lambda: str(uuid4()))
    failures: list[dict] = field(default_factory=list)
    _lock: Lock = field(default_factory=Lock, repr=False)

    def __post_init__(self):
        for name in ("max_calls", "max_retries"):
            value = getattr(self, name)
            if type(value) is not int or value < 0:
                raise ValueError(f"{name} must be a nonnegative integer")

    def reserve(self, tool_name: str) -> None:
        # Child contexts copied to worker threads share this object and lock.
        with self._lock:
            if self.enforce_limits and self.calls >= self.max_calls:
                self.blocked = True
                self.blocked_code = ToolCallLimitExceeded.code
                raise ToolCallLimitExceeded("turn tool-call limit exceeded")
            if tool_name in self.failed_tools:
                if self.enforce_limits and self.retries >= self.max_retries:
                    self.blocked = True
                    self.blocked_code = ToolRetryLimitExceeded.code
                    raise ToolRetryLimitExceeded("turn tool retry limit exceeded")
                self.retries += 1
            self.calls += 1

    def finish(self, tool_name: str, *, failed: bool) -> None:
        with self._lock:
            if failed:
                self.failed_tools.add(tool_name)
            else:
                self.failed_tools.discard(tool_name)


_active_budget: ContextVar[ToolCallBudget | None] = ContextVar(
    "blink_tool_call_budget", default=None
)


def current_tool_trace_id() -> str | None:
    budget = _active_budget.get()
    return budget.trace_id if budget is not None else None


@contextmanager
def tool_call_turn(*, max_calls: int = DEFAULT_MAX_CALLS, max_retries: int = DEFAULT_MAX_RETRIES):
    """Nested agents reuse the outer budget; the next turn starts from zero."""
    current = _active_budget.get()
    if current is not None:
        yield current
        return
    budget = ToolCallBudget(max_calls=max_calls, max_retries=max_retries)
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
    if budget is None:
        return handler(*args, **kwargs)
    budget.reserve(tool_name)
    try:
        output = handler(*args, **kwargs)
    except Exception:
        budget.finish(tool_name, failed=True)
        raise
    budget.finish(tool_name, failed=isinstance(output, Mapping)
                  and output.get("status") in {"error", "degraded"})
    return output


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
        error = (ToolRetryLimitExceeded() if budget.blocked_code == ToolRetryLimitExceeded.code
                 else ToolCallLimitExceeded())
        record_tool_failure(error, operation="turn")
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
