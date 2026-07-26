# tools/agent/test_skin_ask_tool_real.py
"""
skin_ask_tool.py 的 TAIDE 連線測試腳本
執行方式：
    python3 tools/agent/test_skin_ask_tool_real.py
"""
import os
import sys

current_dir = os.path.dirname(os.path.abspath(__file__))
project_root = os.path.abspath(os.path.join(current_dir, "../../../"))
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from models.taide_client import TaideClient
from tools.agent.tracking.skin_ask_tool import generate_followup_question


def run_test():
    print("=" * 60)
    print("Skin Ask Tool (TAIDE LLM 動態追問) 測試")
    print("=" * 60)

    try:
        llm = TaideClient(base_url="http://localhost:8004")
        print("✅ 成功初始化 TaideClient\n")
    except Exception as e:
        print(f"❌ 初始化失敗: {e}")
        return

    test_cases = [
        {
            "name": "情境 1：過度模糊，完全沒說部位與問題",
            "msg": "這幾天感覺皮膚有點不太舒服",
            "draft": {}
        },
        {
            "name": "情境 2：講了長痘痘，但沒講部位",
            "msg": "最近直一直長痘痘",
            "draft": {"issue": "acne"}
        },
        {
            "name": "情境 3：講了下巴長痘痘，但沒說時間/天數",
            "msg": "下巴長了幾顆痘痘",
            "draft": {"issue": "acne", "zone": "chin"}
        }
    ]

    for case in test_cases:
        print(f"=== {case['name']} ===")
        print(f"使用者輸入：「{case['msg']}」")
        result = generate_followup_question(llm, case['draft'], case['msg'])
        print(f"TAIDE 判斷是否需追問 : {result['needs_ask']}")
        print(f"TAIDE 生成的問句    : {result['question']}")
        print(f"TAIDE 生成的選項卡片 : {result['quick_replies']}\n")

    print("=" * 60)
    print("🎉 TAIDE 動態追問測試完成！")
    print("=" * 60)


if __name__ == "__main__":
    run_test()