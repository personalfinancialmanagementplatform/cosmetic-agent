from agents.skin_tracking.llm_client import LLMClient
from tools.agent.tracking.skin_session_tool import SkinSessionTool
import json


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

    print("Skin Session Test 開始，輸入 exit 結束\n")

    while True:
        user_message = input("User: ")

        if user_message.lower() in ["exit", "quit"]:
            break

        result = tool.run(user_message, session_state)

        session_state = result["session_state"]

        print("\n==============================")
        print("Agent:", result["reply"])
        print("Status:", session_state.get("status"))
        print("Confidence:", session_state.get("confidence_score"))
        print("Ready:", session_state.get("ready_to_confirm"))
        print("Should Write:", session_state.get("should_write_log"))

        print("\n----- Draft -----")
        print(
            json.dumps(
                session_state.get("draft", {}),
                ensure_ascii=False,
                indent=2
            )
        )

        print("\n----- Raw LLM Result -----")
        print(
            json.dumps(
                result.get("raw_llm_result", {}),
                ensure_ascii=False,
                indent=2
            )
        )

        print("==============================\n")


if __name__ == "__main__":
    main()