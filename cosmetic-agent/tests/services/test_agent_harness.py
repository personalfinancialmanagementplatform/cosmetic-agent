import time

import pytest

from app.services.agent_harness import (
    AgentHarness,
    ExecutionBudgetExceeded,
    HarnessPolicy,
    ImageConfidenceTooLow,
    InvalidTaskPayload,
)


def test_harness_returns_traceable_result() -> None:
    harness = AgentHarness()
    context = harness.create_context(agent_id="knowledge-agent", trace_id="trace-1")
    result = harness.run(
        context=context,
        payload={"query": "玻尿酸"},
        handler=lambda: {"risk_level": "LOW", "evidence_node_ids": ["KG_1"]},
    )
    assert result.trace_id == "trace-1"
    assert result.status == "completed"
    assert result.output["evidence_node_ids"] == ["KG_1"]


def test_harness_rejects_budget_overrun_before_agent_call() -> None:
    harness = AgentHarness()
    with pytest.raises(ExecutionBudgetExceeded):
        harness.create_context(agent_id="root-orchestrator", handoffs=5)
    with pytest.raises(ExecutionBudgetExceeded):
        harness.create_context(agent_id="root-orchestrator", conflict_retries=3)


def test_harness_rejects_low_confidence_image() -> None:
    with pytest.raises(ImageConfidenceTooLow):
        AgentHarness().create_context(agent_id="skin-observation", image_confidence=0.74)


def test_harness_rejects_invalid_or_oversized_payload() -> None:
    harness = AgentHarness(HarnessPolicy(max_payload_bytes=20))
    context = harness.create_context(agent_id="knowledge-agent")
    with pytest.raises(InvalidTaskPayload):
        harness.run(context=context, payload={"bad": object()}, handler=lambda: None)
    with pytest.raises(InvalidTaskPayload):
        harness.run(context=context, payload={"text": "x" * 40}, handler=lambda: None)


def test_harness_checks_global_timeout() -> None:
    harness = AgentHarness(HarnessPolicy(timeout_seconds=0.001))
    context = harness.create_context(agent_id="knowledge-agent")
    time.sleep(0.005)
    with pytest.raises(ExecutionBudgetExceeded):
        harness.run(context=context, payload={"query": "A"}, handler=lambda: None)
