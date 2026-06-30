import json

from agents.skin_tracking.llm_client import LLMClient
from tools.agent.tracking.skin_session_tool import SkinSessionTool

from eval_skin_session_agent import check_expected


def run_extract_eval():

    tool = SkinSessionTool(
        LLMClient(timeout=300)
    )

    with open(
        "extract_cases2.json",
        "r",
        encoding="utf-8"
    ) as f:
        cases = json.load(f)

    passed = 0

    for case in cases:

        print(f"\n=== Running {case['id']} ===")

        state = {
            "user_id": "extract_test",
            "status": "collecting",
            "draft": {},
            "conversation": [],
            "should_write_log": False
        }

        result = tool.run(
            case["input"][0],
            state
        )

        draft = result["session_state"]["draft"]

        errors = check_expected(
            draft,
            case["expected"]
        )

        if not errors:
            passed += 1
            print("PASS")
        else:
            print("FAIL")
            for err in errors:
                print("-", err)

    print("\n===================")
    print("EXTRACT RESULT")
    print("===================")
    print(f"TOTAL: {len(cases)}")
    print(f"PASS: {passed}")
    print(f"FAIL: {len(cases)-passed}")
    print(f"ACCURACY: {passed/len(cases):.2%}")


if __name__ == "__main__":
    run_extract_eval()