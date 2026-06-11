import requests
from database.db_connect import db_instance

class IngredientLookupTool:
    def __init__(self):
        self.api_url = "http://localhost:8000/v1/chat/completions"
        # 強制指定正確的資料庫
        db = db_instance.client['cosmetic_rag']
        self.col = db['ingredients']
        print(f"📡 [DEBUG] 資料庫連線成功，目前存有 {self.col.count_documents({})} 筆成分資料。")

    def lookup_and_explain(self, user_query, ingredient_name):
        clean_name = ingredient_name.strip()
        
        # 搜尋中英文名稱
        query_filter = {
            "$or": [
                {"ingredient_name_zh": {"$regex": clean_name, "$options": "i"}},
                {"ingredient_name_en": {"$regex": clean_name, "$options": "i"}}
            ]
        }
        
        doc = self.col.find_one(query_filter)
        if not doc:
            return f"抱歉，資料庫中目前沒有「{clean_name}」的相關記載。"

        # 移除 MongoDB 內部 ID 避免干擾模型
        if "_id" in doc: del doc["_id"]
        
        system_prompt = "妳是一位專業的化妝品配方師。請根據資料內容，針對使用者的問題給出精確、專業的回答，可以用列點方式，讓使用者清楚明瞭知道。"
        context_input = f"【參考資料】：{doc}\n【使用者問題】：{user_query}"

        payload = {
            "model": "taide-12b",
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": context_input}
            ],
            "temperature": 0.2
        }

        try:
            print(f"⏳ [DEBUG] TAIDE 正在深思熟慮中（預計耗時較長）...")
            # 💡 將 timeout 拉長至 60 秒
            response = requests.post(self.api_url, json=payload, timeout=60)
            return response.json()["choices"][0]["message"]["content"].strip()
        except requests.exceptions.Timeout:
            return "❌ 錯誤：模型回應時間超過 60 秒，請確認伺服器運算資源是否足夠。"
        except Exception as e:
            return f"❌ 系統錯誤：{e}"

ingredient_tool = IngredientLookupTool()
