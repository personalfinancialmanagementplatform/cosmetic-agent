"""Deterministic execution guardrails for BLINK agents.

The harness owns budgets and machine-enforced gates.  It intentionally does
not ask a language model whether a call is safe.
"""

from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Mapping, TypeVar
from uuid import uuid4


T = TypeVar("T")


class HarnessRejected(RuntimeError):
    """Base class for deterministic harness rejections."""

    code = "harness_rejected"


class ExecutionBudgetExceeded(HarnessRejected):
    code = "execution_budget_exceeded"


class ImageConfidenceTooLow(HarnessRejected):
    code = "image_confidence_too_low"


class InvalidTaskPayload(HarnessRejected):
    code = "invalid_task_payload"


@dataclass(frozen=True)
class HarnessPolicy:
    max_handoffs: int = 4
    max_conflict_retries: int = 2
    image_confidence_threshold: float = 0.75
    max_payload_bytes: int = 64 * 1024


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


class AgentHarness:
    """Validate task contracts and apply execution budgets around an agent."""

    def __init__(self, policy: HarnessPolicy | None = None) -> None:
        self.policy = policy or HarnessPolicy()

    def create_context(
        self,
        *,
        agent_id: str,
        task_id: str | None = None,
        trace_id: str | None = None,
        handoffs: int = 0,
        conflict_retries: int = 0,
        image_confidence: float | None = None,
        metadata: Mapping[str, str] | None = None,
    ) -> HarnessContext:
        context = HarnessContext(
            task_id=task_id or str(uuid4()),
            trace_id=trace_id or str(uuid4()),
            agent_id=agent_id.strip(),
            started_at=time.monotonic(),
            handoffs=handoffs,
            conflict_retries=conflict_retries,
            image_confidence=image_confidence,
            metadata=dict(metadata or {}),
        )
        self._validate_context(context)
        return context

    def validate_payload(self, payload: Mapping[str, Any]) -> None:
        try:
            encoded = json.dumps(
                payload,
                ensure_ascii=False,
                allow_nan=False,
                separators=(",", ":"),
            ).encode("utf-8")
        except (TypeError, ValueError) as exc:
            raise InvalidTaskPayload("payload must be JSON serializable") from exc
        if len(encoded) > self.policy.max_payload_bytes:
            raise InvalidTaskPayload("payload exceeds the configured byte limit")

    def run(
        self,
        *,
        context: HarnessContext,
        payload: Mapping[str, Any],
        handler: Callable[[], T],
    ) -> HarnessResult:
        self._validate_context(context)
        self.validate_payload(payload)
        output = handler()
        return HarnessResult(
            task_id=context.task_id,
            trace_id=context.trace_id,
            status="completed",
            elapsed_ms=max(0, int((time.monotonic() - context.started_at) * 1000)),
            output=output,
        )

    def _validate_context(self, context: HarnessContext) -> None:
        if not context.agent_id:
            raise InvalidTaskPayload("agent_id is required")
        if context.handoffs > self.policy.max_handoffs:
            raise ExecutionBudgetExceeded("sub-agent handoff limit exceeded")
        if context.conflict_retries > self.policy.max_conflict_retries:
            raise ExecutionBudgetExceeded("ingredient conflict retry limit exceeded")
        confidence = context.image_confidence
        if confidence is not None and confidence < self.policy.image_confidence_threshold:
            raise ImageConfidenceTooLow(
                "image confidence is below the observation-only threshold"
            )


DEFAULT_HARNESS = AgentHarness()


class HandoffBudget:
    """Per-recommendation counters shared by selection and knowledge handoffs."""

    def __init__(self, harness: AgentHarness = DEFAULT_HARNESS) -> None:
        self.harness = harness
        self.trace_id = str(uuid4())
        self.handoffs = 0
        self.conflict_retries = 0

    def handoff(self, agent_id: str, *, retry: bool = False) -> None:
        handoffs = self.handoffs + 1
        retries = self.conflict_retries + int(retry)
        self.harness.create_context(
            agent_id=agent_id, trace_id=self.trace_id,
            handoffs=handoffs, conflict_retries=retries,
        )
        self.handoffs, self.conflict_retries = handoffs, retries
        logging.getLogger("blink.harness").info(
            "agent_handoff trace=%s agent=%s handoffs=%d conflict_retries=%d",
            self.trace_id, agent_id, handoffs, retries,
        )
