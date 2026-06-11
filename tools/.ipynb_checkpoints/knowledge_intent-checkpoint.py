import requests
import json
from database.db_connect import db_instance

class IntentParser:
    def __init__(self):
        self.route_map = {
            "ingredient_query": "ingredients",
            "risk_check": "risk_rules",
            "skin_analysis": "skin_concerns"
        }
        self.api_url = "http://localhost:8000/v1/chat/completions"

    def get_collections_by_query(self, user_query):
        """
        🔥 改良版：支援回傳多個 Collection
        """
        # 1. 叫 TAIDE 回傳標籤清單 (例如: "risk_check, skin_analysis")
        intents = self._llm_classify_multi_intent(user_query)
        
        collections = []
        for intent in intents:
            col_name = self.route_map.get(intent)
            if col_name:
                collections.append(db_instance.get_collection(col_name))
        
        # 如果完全沒對上，預設給成分表
        if not collections:
            collections.append(db_instance.get_collection("ingredients"))
            
        return collections

    def _llm_classify_multi_intent(self, query):
        system_prompt = """妳是一位化妝品顧問。請分析用戶問題，並從以下標籤中選出「所有相關」的類別：
        - ingredient_query: 詢問成分定義、功效。
        - risk_check: 詢問禁忌、副作用、成分搭配。
        - skin_analysis: 描述皮膚症狀（如：紅腫、脫皮）。
        
        請直接以逗號分隔回傳標籤，例如：'risk_check, skin_analysis'。不要解釋。"""

        payload = {
            "model": "taide-12b",
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": f"問題：'{query}'"}
            ],
            "temperature": 0.1,
            "max_tokens": 40
        }

        try:
            response = requests.post(self.api_url, json=payload, timeout=10)
            result = response.json()["choices"][0]["message"]["content"].strip().lower()
            
            # 💡 關鍵：用逗號拆分字串並過濾出有效的標籤
            detected_intents = [label for label in self.route_map.keys() if label in result]
            print(f"🎯 TAIDE 識別多重意圖：{detected_intents}")
            return detected_intents
        except Exception as e:
            print(f"❌ 呼叫 TAIDE 失敗: {e}")
            return ["ingredient_query"]
intent_parser = IntentParser() 