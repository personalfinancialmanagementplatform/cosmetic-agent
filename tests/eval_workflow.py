import json

from agents.skin_tracking.llm_client import LLMClient
from tools.agent.tracking.skin_session_tool import SkinSessionTool


def run_workflow_eval():

    tool = SkinSessionTool(
        LLMClient(timeout=300)
    )

    with open(
        "tests/workflow_cases.json",
        "r",
        encoding="utf-8"
    ) as f:
        cases = json.load(f)

    passed = 0

    for case in cases:

        state = {
            "user_id": "workflow_test",
            "status": "collecting",
            "draft": {},
            "conversation": [],
            "should_write_log": False
        }

        for msg in case["input"]:

            result = tool.run(
                msg,
                state
            )

            state = (
                result["session_state"]
            )

        errors = []

        expected = case["expected"]

        if (
            state["status"]
            != expected["status"]
        ):
            errors.append(
                f"status={state['status']}"
            )

        if (
            state["should_write_log"]
            != expected["should_write_log"]
        ):
            errors.append(
                f"should_write_log={state['should_write_log']}"
            )

        if (
            state["draft"].get("event_type")
            != expected["event_type"]
        ):
            errors.append(
                f"event_type={state['draft'].get('event_type')}"
            )

        if not errors:
            passed += 1
        else:
            print("\nFAIL:", case["id"])
            print(errors)

    print("\n===================")
    print("WORKFLOW RESULT")
    print("===================")
    print(f"TOTAL: {len(cases)}")
    print(f"PASS: {passed}")
    print(f"FAIL: {len(cases)-passed}")
    print(
        f"ACCURACY: {passed/len(cases):.2%}"
    )