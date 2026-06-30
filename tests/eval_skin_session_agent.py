import json
from copy import deepcopy

from agents.skin_tracking.llm_client import LLMClient
from tools.agent.tracking.skin_session_tool import SkinSessionTool


def get_first_concern(draft):
    concerns = draft.get("concerns", [])
    return concerns[0] if concerns else {}


def check_expected(draft, expected):
    errors = []

    if "event_type" in expected:
        if draft.get("event_type") != expected["event_type"]:
            errors.append(f"event_type expected={expected['event_type']} actual={draft.get('event_type')}")

    if "products" in expected:
        actual_products = draft.get("products", [])
        expected_products = expected["products"]

        for ep in expected_products:
            name = ep.get("name")
            if name:
                matched = [p for p in actual_products if p.get("name") == name]
                if not matched:
                    errors.append(f"product missing: {name}")
                    continue
                ap = matched[0]
            else:
                ap = actual_products[0] if actual_products else {}

            for key, value in ep.items():
                if key == "name":
                    continue
                if ap.get(key) != value:
                    errors.append(f"product.{key} expected={value} actual={ap.get(key)}")

        if expected_products == [] and actual_products != []:
            errors.append(f"products expected=[] actual={actual_products}")

    if "concerns" in expected:
        actual_concerns = draft.get("concerns", [])
        expected_concerns = expected["concerns"]

        for idx, ec in enumerate(expected_concerns):
            if idx >= len(actual_concerns):
                errors.append(f"concern[{idx}] missing")
                continue

            ac = actual_concerns[idx]

            for key, value in ec.items():
                if key == "areas":
                    for area in value:
                        if area not in ac.get("areas", []):
                            errors.append(f"concern[{idx}].areas missing {area}, actual={ac.get('areas')}")
                elif key == "symptoms":
                    for symptom in value:
                        if symptom not in ac.get("symptoms", []):
                            errors.append(f"concern[{idx}].symptoms missing {symptom}, actual={ac.get('symptoms')}")
                else:
                    if ac.get(key) != value:
                        errors.append(f"concern[{idx}].{key} expected={value} actual={ac.get(key)}")

    return errors


def run_case(tool, case):
    state = {
        "user_id": "eval_user",
        "status": "collecting",
        "draft": {},
        "conversation": [],
        "should_write_log": False
    }

    result = None

    for message in case["input"]:
        result = tool.run(message, state)
        state = result["session_state"]

    draft = state.get("draft", {})
    errors = check_expected(draft, case["expected"])

    return {
        "id": case["id"],
        "type": case["type"],
        "passed": len(errors) == 0,
        "errors": errors,
        "draft": draft
    }


def main():
    llm = LLMClient(timeout=300)
    tool = SkinSessionTool(llm)

    with open("tests/skin_session_cases.json", "r", encoding="utf-8") as f:
        cases = json.load(f)

    results = []

    for case in cases:
        print(f"\n=== Running {case['id']} ===")
        result = run_case(tool, case)
        results.append(result)

        if result["passed"]:
            print("PASS")
        else:
            print("FAIL")
            for err in result["errors"]:
                print("-", err)

    total = len(results)
    passed = sum(1 for r in results if r["passed"])

    print("\n==============================")
    print(f"TOTAL: {total}")
    print(f"PASSED: {passed}")
    print(f"FAILED: {total - passed}")
    print(f"ACCURACY: {passed / total:.2%}")
    print("==============================")

    with open("tests/skin_session_eval_result.json", "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()