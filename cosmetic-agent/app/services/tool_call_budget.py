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
from typing import Callable, TypeVar

T = TypeVar("T")
DEFAULT_MAX_CALLS = 4
LIMIT_NOTICE = "本輪已達工具呼叫上限，部分查詢或檢查尚未完成；請縮小需求後再試。"


class ToolCallLimitExceeded(RuntimeError):
    code = "tool_call_limit_exceeded"


@dataclass
class ToolCallBudget:
    max_calls: int = DEFAULT_MAX_CALLS
    calls: int = 0
    blocked: bool = False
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


def finalize_tool_budget(result: dict) -> dict:
    budget = _active_budget.get()
    if budget is None or not budget.blocked:
        return result
    result = dict(result)
    result.update(status="degraded", error_code=ToolCallLimitExceeded.code, retryable=True)
    reply = str(result.get("reply") or "")
    if LIMIT_NOTICE not in reply:
        result["reply"] = (reply + "\n\n" + LIMIT_NOTICE).strip()
    return result


def with_tool_call_budget(function):
    """Boundary for synchronous Root.process; never reuse a previous turn."""
    @wraps(function)
    def wrapped(*args, **kwargs):
        with tool_call_turn():
            try:
                result = function(*args, **kwargs)
            except ToolCallLimitExceeded:
                result = {"reply": LIMIT_NOTICE, "stage": "tool_call_limit"}
            return finalize_tool_budget(result)
    return wrapped
