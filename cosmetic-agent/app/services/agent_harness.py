"""Request-scoped execution budgets for synchronous BLINK agent calls."""
from __future__ import annotations

import json
import logging
import math
import time
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from functools import wraps
from threading import RLock
from typing import Any, Callable, Mapping, TypeVar
from uuid import uuid4

T = TypeVar("T")
_ACTIVE_TURN: ContextVar[TurnBudget | None] = ContextVar("blink_harness_turn", default=None)


def trace_failure(error, *, context=None, operation="agent", trace_id=None):
    """Keep the original exception type; never log its message or payload."""
    turn = _ACTIVE_TURN.get()
    trace = getattr(error, "trace_id", None) or (turn.trace_id if turn else None) or trace_id or (context.trace_id if context else None) or str(uuid4())
    task = getattr(error, "task_id", None) or (context.task_id if context else None) or str(uuid4())
    if turn is not None:
        turn.last_failed_task_id = task
    for name, value in (("trace_id", trace), ("task_id", task)):
        try:
            setattr(error, name, value)
        except (AttributeError, TypeError):
            pass
    if not getattr(error, "_harness_logged", False):
        logging.getLogger("blink.harness").warning(
            "Managed operation failed", extra={"event": "harness_failure",
            "trace_id": trace, "task_id": task, "operation": operation,
            "error_type": type(error).__name__})
        try:
            error._harness_logged = True
        except (AttributeError, TypeError):
            pass
    return {"trace_id": trace, "task_id": task}


def traced_tool_call(function):
    @wraps(function)
    def wrapped(self, **kwargs):
        with self._harness.turn(trace_id=kwargs.get("trace_id")):
            try:
                return function(self, **kwargs)
            except Exception as error:
                mark_degraded(getattr(error, "code", "tool_failed"))
                trace_failure(error, operation="mcp.call")
                raise
    return wrapped


class HarnessRejected(RuntimeError):
    code = "harness_rejected"

    def __init__(self, message: str):
        super().__init__(message)
        turn = _ACTIVE_TURN.get()
        self.trace_id = turn.trace_id if turn else None


class ExecutionBudgetExceeded(HarnessRejected):
    code = "execution_budget_exceeded"


class ToolReportedFailure(RuntimeError):
    code = "tool_reported_failure"


class ImageConfidenceTooLow(HarnessRejected):
    code = "image_confidence_too_low"


class InvalidTaskPayload(HarnessRejected):
    code = "invalid_task_payload"


@dataclass(frozen=True)
class HarnessPolicy:
    max_handoffs: int = 4
    max_conflict_retries: int = 2
    timeout_seconds: float = 15.0
    image_confidence_threshold: float = 0.75
    max_payload_bytes: int = 64 * 1024

    def __post_init__(self):
        for name in ("max_handoffs", "max_conflict_retries", "max_payload_bytes"):
            value = getattr(self, name)
            if type(value) is not int or value < 0:
                raise ValueError(f"invalid {name}")
        if not _finite_number(self.timeout_seconds) or self.timeout_seconds <= 0:
            raise ValueError("invalid timeout_seconds")
        if not _finite_number(self.image_confidence_threshold) or not 0 <= self.image_confidence_threshold <= 1:
            raise ValueError("invalid image_confidence_threshold")


def _finite_number(value):
    try:
        return type(value) in (int, float) and math.isfinite(value)
    except OverflowError:
        return False


@dataclass
class TurnBudget:
    policy: HarnessPolicy
    trace_id: str
    started_at: float = field(default_factory=lambda: time.monotonic())
    calls: int = 0
    retries: int = 0
    failed_tools: set[str] = field(default_factory=set)
    errors: list[str] = field(default_factory=list)
    last_failed_task_id: str | None = None
    lock: Any = field(default_factory=RLock, repr=False)

    def remaining(self):
        return self.policy.timeout_seconds - (time.monotonic() - self.started_at)

    def note(self, code):
        with self.lock:
            if code not in self.errors:
                self.errors.append(code)

    def reserve(self, tool):
        with self.lock:
            if self.remaining() <= 0:
                self.note("execution_budget_exceeded")
                raise ExecutionBudgetExceeded("turn deadline exceeded")
            if self.calls >= self.policy.max_handoffs:
                self.note("execution_budget_exceeded")
                raise ExecutionBudgetExceeded("turn call limit exceeded")
            if tool in self.failed_tools:
                if self.retries >= self.policy.max_conflict_retries:
                    self.note("execution_budget_exceeded")
                    raise ExecutionBudgetExceeded("turn retry limit exceeded")
                self.retries += 1
            self.calls += 1


@dataclass(frozen=True)
class HarnessContext:
    task_id: str
    trace_id: str
    agent_id: str
    started_at: float
    handoffs: int = 0
    conflict_retries: int = 0
    image_confidence: float | None = None
    metadata: Mapping[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class HarnessResult:
    task_id: str
    trace_id: str
    status: str
    elapsed_ms: int
    output: Any
    error_code: str | None = None


def mark_degraded(code: str):
    turn = _ACTIVE_TURN.get()
    if turn:
        turn.note(code)


def current_turn_trace_id():
    turn = _ACTIVE_TURN.get()
    return turn.trace_id if turn else None


def optional_call_available(*, reserve_after: int = 0) -> bool:
    """Do not consume required tool slots for optional enrichment. Not a reservation.

    The registry still performs the authoritative check at invocation time.
    """
    turn = _ACTIVE_TURN.get()
    if turn is None:
        return True
    with turn.lock:
        return turn.remaining() > 0 and turn.calls + 1 + reserve_after <= turn.policy.max_handoffs


def bounded_timeout(default: float) -> float:
    """Clamp downstream IO timeouts; never start new IO after the deadline."""
    turn = _ACTIVE_TURN.get()
    if turn is None:
        return default
    remaining = turn.remaining()
    if remaining <= 0:
        turn.note("execution_budget_exceeded")
        raise ExecutionBudgetExceeded("turn deadline exceeded")
    return min(default, remaining)


def budgeted_client(client, default_timeout: float):
    """Preserve injected/legacy clients outside a Harness turn."""
    if _ACTIVE_TURN.get() is None:
        return client
    return client.with_options(timeout=bounded_timeout(default_timeout), max_retries=0)


def finalize_turn_result(result: dict) -> dict:
    turn = _ACTIVE_TURN.get()
    if turn is None:
        return result
    if turn.remaining() <= 0:
        turn.note("execution_budget_exceeded")
    result = dict(result)
    result["trace_id"] = turn.trace_id
    if turn.errors:
        if turn.last_failed_task_id:
            result["task_id"] = turn.last_failed_task_id
        result.update(status="degraded", error_code=turn.errors[0], retryable=True)
        notice = "部分查詢或風險檢查未完成，請稍後再試。"
        reply = str(result.get("reply") or "")
        if notice not in reply:
            result["reply"] = (reply + "\n\n" + notice).strip()
    return result


class AgentHarness:
    def __init__(self, policy: HarnessPolicy | None = None):
        self.policy = policy or HarnessPolicy()

    @contextmanager
    def turn(self, *, trace_id: str | None = None):
        existing = _ACTIVE_TURN.get()
        if existing is not None:
            yield existing
            return
        turn = TurnBudget(self.policy, trace_id or str(uuid4()))
        token = _ACTIVE_TURN.set(turn)
        try:
            yield turn
        except Exception as error:
            trace_failure(error, operation="turn")
            raise
        finally:
            _ACTIVE_TURN.reset(token)

    def create_context(self, *, agent_id: str, task_id: str | None = None,
                       trace_id: str | None = None, handoffs: int = 0,
                       conflict_retries: int = 0, image_confidence: float | None = None,
                       metadata: Mapping[str, str] | None = None):
        turn = _ACTIVE_TURN.get()
        context = HarnessContext(
            task_id=task_id or str(uuid4()),
            trace_id=turn.trace_id if turn else trace_id or str(uuid4()),
            agent_id=agent_id.strip() if isinstance(agent_id, str) else "",
            started_at=turn.started_at if turn else time.monotonic(),
            handoffs=handoffs, conflict_retries=conflict_retries,
            image_confidence=image_confidence, metadata=dict(metadata or {}))
        self._validate_context(context)
        return context

    def validate_payload(self, payload: Mapping[str, Any]):
        if not isinstance(payload, Mapping):
            raise InvalidTaskPayload("payload must be an object")
        try:
            encoded = json.dumps(payload, ensure_ascii=False, allow_nan=False,
                                 separators=(",", ":")).encode("utf-8")
        except (TypeError, ValueError, RecursionError) as exc:
            raise InvalidTaskPayload("payload must be JSON serializable") from exc
        if len(encoded) > self.policy.max_payload_bytes:
            raise InvalidTaskPayload("payload exceeds the configured byte limit")

    def run(self, *, context: HarnessContext, payload: Mapping[str, Any], handler: Callable[[], T]):
        try:
            return self._run(context=context, payload=payload, handler=handler)
        except Exception as error:
            trace_failure(error, context=context, operation="tool")
            raise

    def _run(self, *, context, payload, handler):
        self._validate_context(context)
        self.validate_payload(payload)
        with self.turn(trace_id=context.trace_id) as turn:
            # A context constructed earlier cannot acquire a fresh time budget.
            if time.monotonic() - context.started_at >= self.policy.timeout_seconds:
                turn.note("execution_budget_exceeded")
                error = ExecutionBudgetExceeded("task deadline exceeded")
                trace_failure(error, context=context, operation="tool")
                raise error
            tool = context.metadata.get("mcp.tool", context.agent_id)
            tool = context.metadata.get("mcp.server", "") + ":" + tool
            try:
                turn.reserve(tool)
            except Exception as error:
                trace_failure(error, context=context, operation="tool")
                raise
            try:
                output = handler()
            except Exception as exc:
                with turn.lock:
                    turn.failed_tools.add(tool)
                turn.note(getattr(exc, "code", "tool_failed"))
                trace_failure(exc, context=context, operation="tool")
                raise
            # A valid error envelope is still a failed tool invocation. Preserve
            # its partial output while sharing exception retry/trace accounting.
            reported_failure = isinstance(output, Mapping) and output.get("status") in ("error", "degraded")
            with turn.lock:
                if reported_failure:
                    turn.failed_tools.add(tool)
                else:
                    turn.failed_tools.discard(tool)
            error_code = None
            if reported_failure:
                error_code = ToolReportedFailure.code
                turn.note(error_code)
                trace_failure(ToolReportedFailure("tool reported failure"),
                              context=context, operation="tool")
            late = turn.remaining() <= 0
            if late:
                error_code = ExecutionBudgetExceeded.code
                turn.note(error_code)
                trace_failure(ExecutionBudgetExceeded("task deadline exceeded"),
                              context=context, operation="tool")
            # Synchronous work cannot safely be killed. Retain completed output,
            # mark it degraded, and refuse any subsequent calls in this turn.
            return HarnessResult(context.task_id, turn.trace_id,
                "degraded" if error_code else "completed",
                max(0, int((time.monotonic() - context.started_at) * 1000)), output,
                error_code)

    def _validate_context(self, context):
        if not context.agent_id:
            raise InvalidTaskPayload("agent_id is required")
        for name, limit in (("handoffs", self.policy.max_handoffs),
                            ("conflict_retries", self.policy.max_conflict_retries)):
            value = getattr(context, name)
            if type(value) is not int or value < 0:
                raise InvalidTaskPayload(f"{name} must be a non-negative integer")
            if value > limit:
                raise ExecutionBudgetExceeded(f"{name} limit exceeded")
        confidence = context.image_confidence
        if confidence is not None:
            if not _finite_number(confidence) or not 0 <= confidence <= 1:
                raise InvalidTaskPayload("image_confidence must be finite and between 0 and 1")
            if confidence < self.policy.image_confidence_threshold:
                raise ImageConfidenceTooLow("image confidence below threshold")


DEFAULT_HARNESS = AgentHarness()


def with_turn_budget(function):
    @wraps(function)
    def wrapped(*args, **kwargs):
        with DEFAULT_HARNESS.turn():
            try:
                result = function(*args, **kwargs)
            except Exception as exc:
                mark_degraded(getattr(exc, "code", "tool_failed"))
                ids = trace_failure(exc, operation="root_turn")
                result = {"reply": "", "stage": "degraded", "products": [], **ids}
            return finalize_turn_result(result)
    return wrapped
