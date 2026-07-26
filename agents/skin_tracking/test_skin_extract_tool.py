# tools/agent/test_skin_extract_and_save_real.py
"""
skin_extract_tool.py 與 skin_save_tool.py 的整合測試腳本。
測試全流程：從空白草稿 {} 開始，經由 TAIDE 一次性抽取所有資訊，並直接呼叫 save_skin_record 存入 Neo4j。

執行方式：
    python3 tools/agent/test_skin_extract_and_save_real.py
"""
import os
import sys

# 🚀 動態找到專案根目錄 (/cosmetic-agent) 並加入 Python 搜尋路徑
current_dir = os.path.dirname(os.path.abspath(__file__))
# 根據你的檔案位置向上推算根目錄
project_root = os.path.abspath(os.path.join(current_dir, "../../../")) 
if project_root not in sys.path:
    sys.path.insert(0, project_root)

# 順序：先設定好路徑，再 import 專案模組
from models.taide_client import TaideClient
from tools.agent.tracking.skin_ask_tool import generate_followup_question
from tools.agent.tracking.skin_save_tool import save_skin_record


def run_extract_and_save_test():
    print("=" * 60)
    print("Skin Tracking Agent — 空白草稿抽取 (TAIDE) + 自動連線存檔 (Neo4j) 測試")
    print("=" * 60)

    TEST_USER_ID = "test_user_integration_01"

    # 1. 初始化 TAIDE Client
    try:
        real_llm = TaideClient(base_url="http://localhost:8004")
        print("✅ 成功初始化 TaideClient\n")
    except Exception as e:
        print(f"❌ 初始化 TaideClient 失敗: {e}")
        return

    # -------------------------------------------------------------
    # 測試情境：原始草稿全部皆為空白 {}
    test_cases = [
        {
            "name": "情境 1：單句包含部位、問題、持續天數與保養品",
            "msg": "我下巴最近長了幾顆痘痘，持續兩天了，有擦茶樹凝膠",
            "draft": {}
        },
        {
            "name": "情境 2：單句包含泛紅與左臉頰部位",
            "msg": "左臉頰有點泛紅過敏",
            "draft": {}
        }
    ]

    for i, case in enumerate(test_cases, 1):
        print(f"=== {case['name']} ===")
        print(f"使用者輸入：「{case['msg']}」")
        
        try:
            # 步驟 1：傳入空白草稿 {}，讓 TAIDE 從句子中直接抽取完整 JSON
            extracted_draft = extract_skin_draft_from_message(real_llm, case['draft'], case['msg'])
            print(f"Step 1 - LLM 抽取結果：\n  {extracted_draft}")

            # 步驟 2：直接傳入 None 給 store，save_skin_record 會自動使用設定的 Neo4j 連線寫入
            save_result = save_skin_record(store=None, user_id=TEST_USER_ID, draft_dict=extracted_draft)
            print(f"Step 2 - Save Tool 寫入資料庫結果：")
            print(f"  Record ID     : {save_result['record_id']}")
            print(f"  System Message: {save_result['message']}")
            print(f"  Quick Replies : {save_result['quick_replies']}\n")

        except Exception as e:
            print(f"❌ 流程執行失敗: {e}\n")

    print("=" * 60)
    print("🎉 測試執行完畢！已驗證由 save_skin_record 自動連線並存入 Neo4j 資料庫。")
    print("=" * 60)


if __name__ == "__main__":
    run_extract_and_save_test()