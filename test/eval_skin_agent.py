import json

from agents.skin_tracking.llm_client import LLMClient
from tools.agent.tracking.skin_session_tool import SkinSessionTool


def main():
    llm = LLMClient(timeout=300)
    tool = SkinSessionTool(llm)

    with open("tests/skin_session_cases.json", "r", encoding="utf8") as f:
        cases = json.load(f)

    total = 0
    correct = 0
    results = []

    for case in cases:
        state = {
            "user_id": "eval_user",
            "status": "collecting",
            "draft": {},
            "conversation": [],
            "should_write_log": False
        }

        result = None

        for user_message in case["input"]:
            result = tool.run(user_message, state)
            state = result["session_state"]

        draft = state["draft"]
        expected = case["expected"]

        case_errors = []

        expected_event_type = expected.get("event_type")
        actual_event_type = draft.get("event_type")

        if expected_event_type is not None:
            total += 1
            if actual_event_type == expected_event_type:
                correct += 1
            else:
                case_errors.append(
                    f"event_type expected={expected_event_type} actual={actual_event_type}"
                )

        results.append({
            "id": case["id"],
            "passed": len(case_errors) == 0,
            "errors": case_errors,
            "draft": draft,
            "raw_llm_result": result.get("raw_llm_result") if result else None
        })

        print("\n===", case["id"], "===")
        if case_errors:
            print("FAIL")
            for e in case_errors:
                print("-", e)
        else:
            print("PASS")

    print("\n==============================")
    print("EVENT_TYPE TOTAL:", total)
    print("EVENT_TYPE CORRECT:", correct)
    print("EVENT_TYPE ACCURACY:", f"{correct / total:.2%}" if total else "N/A")
    print("==============================")

    with open("tests/skin_session_eval_result.json", "w", encoding="utf8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()