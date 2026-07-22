import json

from agents.skin_tracking.llm_client import LLMClient
from tools.agent.tracking.skin_session_tool import SkinSessionTool


TEST_CASES = {
    "1": {
        "name": "膚況紀錄 skin_log",
        "messages": [
            "我今天下巴長痘痘而且有點紅",
            "3分",
            "兩天了",
            "/confirm"
        ]
    },
    "2": {
        "name": "產品使用 product_usage",
        "messages": [
            "我今天開始用A醇精華",
            "/confirm"
        ]
    },
    "3": {
        "name": "產品使用後反應 product_reaction",
        "messages": [
            "我擦了A醇後開始脫皮",
            "2分",
            "今天才開始",
            "/confirm"
        ]
    },
    "4": {
        "name": "產品心得 product_review",
        "messages": [
            "這罐保濕霜有點黏",
            "/confirm"
        ]
    },
    "5": {
        "name": "拒絕修改 /reject",
        "messages": [
            "左臉頰有點泛紅",
            "4分",
            "一週了",
            "/reject",
            "不是4分，是3分"
        ]
    }
}


def print_result(result):
    session_state = result["session_state"]

    print("\n==============================")
    print("Agent:", result["reply"])
    print("Status:", session_state.get("status"))
    print("Confidence:", session_state.get("confidence_score"))
    print("Ready:", session_state.get("ready_to_confirm"))
    print("Should Write:", session_state.get("should_write_log"))

    print("\n----- Draft -----")
    print(json.dumps(
        session_state.get("draft", {}),
        ensure_ascii=False,
        indent=2
    ))

    print("\n----- Raw LLM Result -----")
    print(json.dumps(
        result.get("raw_llm_result", {}),
        ensure_ascii=False,
        indent=2
    ))
    print("==============================\n")


def run_messages(tool, session_state, messages):
    for user_message in messages:
        print("User:", user_message)

        result = tool.run(user_message, session_state)
        session_state = result["session_state"]

        print_result(result)

    return session_state


def main():
    llm = LLMClient(timeout=300)
    tool = SkinSessionTool(llm)

    session_state = {
        "user_id": "test_user_001",
        "status": "collecting",
        "draft": {},
        "conversation": [],
        "should_write_log": False
    }

    print("Skin Session Test 開始")
    print("輸入 exit 結束")
    print("輸入 reset 重置 session")
    print("輸入 case 查看測試情境")
    print("輸入 case 1 / case 2 / case 3 / case 4 / case 5 自動跑情境\n")

    while True:
        user_message = input("User: ").strip()

        if user_message.lower() in ["exit", "quit"]:
            break

        if user_message.lower() == "reset":
            session_state = {
                "user_id": "test_user_001",
                "status": "collecting",
                "draft": {},
                "conversation": [],
                "should_write_log": False
            }
            print("Session 已重置\n")
            continue

        if user_message.lower() == "case":
            print("\n可用測試情境：")
            for key, case in TEST_CASES.items():
                print(f"{key}. {case['name']}")
            print()
            continue

        if user_message.lower().startswith("case "):
            case_id = user_message.split(" ", 1)[1].strip()

            if case_id not in TEST_CASES:
                print("找不到這個 case，請輸入 case 查看可用情境。\n")
                continue

            session_state = {
                "user_id": "test_user_001",
                "status": "collecting",
                "draft": {},
                "conversation": [],
                "should_write_log": False
            }

            case = TEST_CASES[case_id]
            print(f"\n開始執行：{case['name']}\n")

            session_state = run_messages(
                tool,
                session_state,
                case["messages"]
            )
            continue

        result = tool.run(user_message, session_state)
        session_state = result["session_state"]

        print_result(result)


if __name__ == "__main__":
    main()