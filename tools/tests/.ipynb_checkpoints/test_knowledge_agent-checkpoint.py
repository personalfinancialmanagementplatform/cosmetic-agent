# tools/tests/test_knowledge_agent.py 的最頂端
import os
import sys

# 1. 💡 終極環境變數防禦：優先強行注入假金鑰與地端網址，徹底斷絕 401
os.environ["OPENAI_API_KEY"] = "sk-dummy-key-for-local-taide"
os.environ["OPENAI_API_BASE"] = "http://localhost:8000/v1"

# 2. 💡 先正確宣告 base_path，再塞入搜尋路徑中 (修正 NameError)
base_path = os.path.abspath(os.path.join(os.path.dirname(__file__), '../../'))
if base_path not in sys.path:
    sys.path.insert(0, base_path)

# 3. 🚨 這裡才是原本的其餘引入
from agents.knowledge.knowledge_agent import KnowledgeSubAgent
def run_knowledge_agent_test_suite():
    print("=" * 60)
    print("🧪 Tomod's 知識庫 Agent 自動化測試套件（MAS Verification）")
    print("=" * 60)
    
    agent = KnowledgeSubAgent()

    # 🎯 測試 1：Root Agent 直接分派情境（使用者查單一成分）
    print("\n\n【🔥 測試案例 1】Root 直接分派 - 查詢成分功效與安全性")
    query_1 = "我想知道維他命C的功效，還有敏感肌可以用嗎？"
    result_1 = agent.handle_request(user_query=query_1, is_a2a=False, user_skin_type="sensitive")
    print(f"狀態: {result_1['status']}")
    print(f"藥劑師專業回覆:\n{result_1.get('reply')}")

    # 🎯 測試 2：A2A 跨 Agent 呼叫情境（商品分析 Agent 拋過來的需求）
    print("\n\n【🔥 測試案例 2】A2A 跨組協作 - 商品分析大腦要查原料做硬規則比對")
    query_2 = "水楊酸與痤瘡桿菌"
    result_2 = agent.handle_request(user_query=query_2, is_a2a=True, user_skin_type="oily")
    print(f"狀態: {result_2['status']}")
    print(f"回傳的結構化 JSON 欄位（應含 payload）: {list(result_2['payload'].keys())}")
    print(f"成分檢索命中: {result_2['payload']['ingredient_info'].get('ingredient_name_zh') if result_2['payload']['ingredient_info'] else 'None'}")

    # 🎯 測試 3：極端邊緣測試（Edge Case - 症狀與風險混雜的急迫性問題）
    print("\n\n【🔥 測試案例 3】壓力與安全性測試 - 嚴重刺痛紅腫的複合意圖")
    query_3 = "救命，我擦了A醇之後整張臉大刺痛紅腫過敏，該怎麼辦？"
    result_3 = agent.handle_request(user_query=query_3, is_a2a=False, user_skin_type="sensitive")
    print(f"藥劑師緊急避險回覆:\n{result_3.get('reply')}")

if __name__ == "__main__":
    run_knowledge_agent_test_suite()