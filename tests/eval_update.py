import json

from agents.skin_tracking.llm_client import LLMClient
from tools.agent.tracking.skin_session_tool import SkinSessionTool

from eval_skin_session_agent import check_expected


def run_update_eval():

    tool = SkinSessionTool(
        LLMClient(timeout=300)
    )

    with open(
        "tests/update_cases.json",
        "r",
        encoding="utf-8"
    ) as f:
        cases = json.load(f)

    passed = 0

    for case in cases:

        state = {
            "user_id": "update_test",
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

        draft = state["draft"]

        errors = check_expected(
            draft,
            case["expected"]
        )

        if not errors:
            passed += 1
        else:
            print("\nFAIL:", case["id"])
            print(errors)

    print("\n===================")
    print("UPDATE RESULT")
    print("===================")
    print(f"TOTAL: {len(cases)}")
    print(f"PASS: {passed}")
    print(f"FAIL: {len(cases)-passed}")
    print(
        f"ACCURACY: {passed/len(cases):.2%}"
    )