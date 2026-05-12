import sys
import os
import graphrag  # 💡 這樣妳的程式才能使用 GraphRAG 的功能
from FlagEmbedding import BGEM3FlagModel
from FlagEmbedding import BGEM3FlagModel  # 💡 引入 BGE-M3 模型
from database.db_connect import db_instance

# 確保路徑正確
base_path = os.path.abspath(os.path.join(os.path.dirname(__file__), '../../'))
if base_path not in sys.path:
    sys.path.insert(0, base_path)

class IngredientLookupTool:
    def __init__(self):
        # 1. 指定資料庫與集合
        db = db_instance.client['cosmetic_rag']
        self.col = db['ingredients']
        
        # 2. 載入 BGE-M3 模型 (仿照商品描述生成的配置)
        print("🚀 [DEBUG] 正在載入 BGE-M3 模型...")
        self.model = BGEM3FlagModel('BAAI/bge-m3', use_fp16=True)
        
        print(f"📡 [DEBUG] 向量檢索器已就緒 (資料筆數: {self.col.count_documents({})})")

    def _get_embedding(self, text):
        """使用 BGE-M3 生成本地向量"""
        try:
            # BGE-M3 回傳包含 dense_vecs, lexical_weights 等，我們取 dense_vecs
            embedding = self.model.encode(
                [text], 
                batch_size=1, 
                max_length=8192 # BGE-M3 支援超長文本
            )['dense_vecs'][0]
            
            return embedding.tolist()
        except Exception as e:
            print(f"❌ BGE-M3 向量轉換失敗: {e}")
            return None

    def vector_search_ingredient(self, user_query):
        """
        核心功能：用 BGE-M3 向量對比方式找出最相關的成分資料
        """
        # 這裡的 user_query 也可以進行資訊融合 (如果有特定上下文的話)
        query_vector = self._get_embedding(user_query)
        if not query_vector:
            return None

        # MongoDB Atlas Vector Search 語法
        # 注意：妳在 MongoDB 上的索引 (index) 必須是對應 BGE-M3 產出的維度 (1024)
        pipeline = [
            {
                "$vectorSearch": {
                    "index": "ingredient_vector_index",   # 💡 請確保此索引對應 1024 維度
                    "path": "embedding",       # 存放 BGE-M3 向量的欄位名
                    "queryVector": query_vector,
                    "numCandidates": 20,       # 增加候選數量以提升精準度
                    "limit": 1                 # 只取最相關的一筆
                }
            }
        ]
        
        results = list(self.col.aggregate(pipeline))
        
        if not results:
            print(f"🔍 [DEBUG] 向量比對找不到匹配項")
            return None

        doc = results[0]
        # 移除不必要的欄位
        if "_id" in doc: del doc["_id"]
        if "embedding" in doc: del doc["embedding"]
        
        print(f"✅ [DEBUG] 匹配成功：找到「{doc.get('ingredient_name_zh')}」")
        return doc

# 實例化
ingredient_tool = IngredientLookupTool()

# --- 測試區塊 ---
if __name__ == "__main__":
    test_query = "對付粉刺很有效的酸"
    data = ingredient_tool.vector_search_ingredient(test_query)
    
    if data:
        print("\n=== 檢索到的完整成分資訊 ===")
        # 💡 這樣可以印出所有欄位（功效、禁忌、建議等）
        for key, value in data.items():
            print(f"【{key}】: {value}")