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
        """
        🔥 進階版：讓 LLM 根據風險與語義邏輯動態判斷檢索順序
        """
        system_prompt = """妳是一位化妝品專業顧問，負責調度後端資料庫檢索順序。
        請根據用戶問題，從以下三個類別中決定「執行順序」，並以逗號分隔回傳標籤。
        
        【標籤定義與對應資料結構】：
        1. skin_analysis: 用戶描述了具體症狀(如:紅腫、異位性皮膚炎)。
        2. risk_check: 用戶詢問安全性、副作用或禁忌、不同種成分是否可以一起用。
        3. ingredient_query: 用戶詢問成分、功效。

        【排序邏輯建議】：
        - 安全第一：若問題包含「受傷、痛、過敏、能不能用」等急迫字眼，risk_check 必須排在第一位。
        - 診斷優先：若問題重點在於「我現在皮膚怎麼了」，則 skin_analysis 排在第一位。
        - 知識最後：若僅是單純查詢成分，則 ingredient_query 排在前面。
        
        請直接回傳標籤順序，例如：'risk_check, skin_analysis, ingredient_query'。
        禁止解釋，禁止回傳標籤以外的文字。"""

        payload = {
            "model": "taide-12b",
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": f"問題：'{query}'"}
            ],
            "temperature": 0, # 設定為 0 確保排序邏輯穩定
            "max_tokens": 50
        }

        try:
            response = requests.post(self.api_url, json=payload, timeout=10)
            # 取得 LLM 判斷的順序字串
            raw_result = response.json()["choices"][0]["message"]["content"].strip().lower()
            
            # 💡 根據 LLM 回傳的字串順序提取標籤
            detected_intents = []
            labels = ["skin_analysis", "risk_check", "ingredient_query"]
            
            # 按照 LLM 給出的順序，依序檢查標籤是否存在
            import re
            parts = re.split(r'[,\s]+', raw_result)
            for part in parts:
                for label in labels:
                    if label in part and label not in detected_intents:
                        detected_intents.append(label)
            
            print(f"🎯 TAIDE 決定的執行順序：{detected_intents}")
            return detected_intents
            
        except Exception as e:
            print(f"❌ 意圖識別失敗: {e}")
            return ["skin_analysis", "risk_check", "ingredient_query"] # 預設安全順序
    
intent_parser = IntentParser() 