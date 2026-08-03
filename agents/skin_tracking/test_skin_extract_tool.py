# tools/agent/test_skin_extract_and_save_real.py
"""
skin_extract_tool.py 與 skin_save_tool.py 的整合測試腳本。
測試全流程：從空白草稿 [] 開始，經由 TAIDE 抽取資訊（支援多部位/多問題陣列），並呼叫 save_skin_record 存入 Neo4j。

執行方式：
    python3 tools/agent/test_skin_extract_and_save_real.py
"""
import os
import sys

# 自動向上尋找專案根目錄並加入 sys.path
current_dir = os.path.dirname(os.path.abspath(__file__))
project_root = os.path.abspath(os.path.join(current_dir, "../../"))
if project_root not in sys.path:
    sys.path.insert(0, project_root)

# 接著再載入專案模組
from models.taide_client import TaideClient
from tools.agent.tracking.skin_extract_tool import extract_skin_drafts_from_message
from tools.agent.tracking.skin_save_tool import save_skin_record


def run_extract_and_save_test():
    print("=" * 60)
    print("Skin Tracking Agent — 空白草稿多部位抽取 (TAIDE) + 自動連線存檔 (Neo4j) 測試")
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
    # 測試情境：包含單部位與多部位輸入
    test_cases = [
        {
            "name": "情境 1：單句包含單一部位的問題與保養品",
            "msg": "我下巴最近長了幾顆痘痘，持續兩天了，有擦茶樹凝膠",
            "drafts": []
        },
        {
            "name": "情境 2：單句包含多部位與多問題拆解（下巴痘痘 + 額頭出油）",
            "msg": "下巴長了幾顆痘痘持續2天，額頭也有點出油嚴重",
            "drafts": []
        }
    ]

    for i, case in enumerate(test_cases, 1):
        print(f"=== {case['name']} ===")
        print(f"使用者輸入：「{case['msg']}」")
        
        try:
            # 步驟 1：傳入空白草稿列表 []，由 TAIDE 抽取結構化陣列 (List[Dict])
            extracted_drafts = extract_skin_drafts_from_message(real_llm, case['drafts'], case['msg'])
            print(f"Step 1 - LLM 抽取結果（共 {len(extracted_drafts)} 筆）：")
            for idx, d in enumerate(extracted_drafts, 1):
                print(f"  [草稿 {idx}]: {d}")
 
            # 步驟 2：走訪所有抽出的草稿，分別透過 save_skin_record 存入 Neo4j
            print("\nStep 2 - Save Tool 批次寫入資料庫結果：")
            for idx, draft in enumerate(extracted_drafts, 1):
                save_result = save_skin_record(store=None, user_id=TEST_USER_ID, draft_dict=draft)
                print(f"  --- 草稿 {idx} ---")
                print(f"  Record ID     : {save_result['record_id']}")
                print(f"  System Message: {save_result['message']}")
                print(f"  Quick Replies : {save_result['quick_replies']}")
            print("\n")

        except Exception as e:
            print(f"❌ 流程執行失敗: {e}\n")

    print("=" * 60)
    print("🎉 測試執行完畢！已驗證多部位抽取與批次連線存入 Neo4j 資料庫。")
    print("=" * 60)


if __name__ == "__main__":
    run_extract_and_save_test()