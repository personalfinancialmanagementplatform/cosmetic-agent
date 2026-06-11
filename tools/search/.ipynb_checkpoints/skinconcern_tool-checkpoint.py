import requests
import json
import os
import sys
# 💡 確保引用路徑
base_path = os.path.abspath(os.path.join(os.path.dirname(__file__), '../../'))
if base_path not in sys.path:
    sys.path.insert(0, base_path)

from database.db_connect import db_instance

class SkinConcernTool:
    def __init__(self):
        # 定位至 skin_concerns 集合
        db = db_instance.client['cosmetic_rag']
        self.col = db['skin_concerns']
        self.embedding_api_url = "http://localhost:8000/v1/embeddings"
        print(f"📡 [DEBUG] 肌膚狀況檢索器已就緒 (資料筆數: {self.col.count_documents({})})")

    def _get_embedding(self, text):
        """呼叫 TAIDE 12B 將症狀描述向量化"""
        payload = {"model": "taide-12b", "input": text}
        try:
            response = requests.post(self.embedding_api_url, json=payload, timeout=20)
            if response.status_code == 200:
                return response.json()["data"][0]["embedding"]
            return None
        except Exception as e:
            print(f"❌ 向量轉換失敗: {e}")
            return None

    def search_concern(self, user_query):
        """
        核心：用向量搜尋比對肌膚問題 (例如：用戶說「我臉很乾很癢還有紅疹」)
        """
        query_vector = self._get_embedding(user_query)
        if not query_vector:
            return None

        # 這裡的 index 名稱必須與 MongoDB Atlas 上建立的一致
        pipeline = [
            {
                "$vectorSearch": {
                    "index": "vector_index", 
                    "path": "embedding",
                    "queryVector": query_vector,
                    "numCandidates": 10,
                    "limit": 1
                }
            }
        ]
        
        results = list(self.col.aggregate(pipeline))
        
        if not results:
            print(f"🔍 [DEBUG] 找不到匹配的肌膚狀況")
            return None

        doc = results[0]
        # 清理不必要的欄位，方便丟給 Answer Generator
        if "_id" in doc: del doc["_id"]
        if "embedding" in doc: del doc["embedding"]
        
        print(f"✅ [DEBUG] 匹配到狀況：{doc.get('name_zh')}")
        return doc

# 實例化供 Agent 呼叫
skin_tool = SkinConcernTool()