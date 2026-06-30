import os
import datetime
from pymongo import MongoClient
from neo4j import GraphDatabase

# ==================== 雲端資料庫配置專區 ====================
# 來源端：MongoDB Atlas
MONGO_URI = "mongodb+srv://sophia20050202_db_user:191516@cluster0.csgpxpp.mongodb.net/?appName=Cluster0"
MONGO_DB_NAME = "cosmetic_rag"       # 👈 妳指定的資料庫名稱
MONGO_COLLECTION = "products"        # 👈 預設為產品集合，如果名稱不同請修改此處

# 目的端：Neo4j AuraDB
NEO4J_URI = "neo4j+s://d0b78ab0.databases.neo4j.io"
NEO4J_USER = "neo4j"
NEO4J_PASSWORD = "CaVJsgxF6c7nZRyodi8nQt5FRhnSbFy3c5uQcVFlwhA"
# ==========================================================

print("📡 正在建立雲端雙資料庫連線...")

# 1. 初始化資料庫連線
mongo_client = MongoClient(MONGO_URI)
db = mongo_client[MONGO_DB_NAME]
collection = db[MONGO_COLLECTION]

neo4j_driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))

# 2. 精準對齊的 Cypher 寫入指令
CYPHER_QUERY = """
MERGE (p:Product {sku: $sku})
SET p.name = $name,
    p.brand = $brand,
    p.category = $category,
    p.price = toFloat($price),
    p.ingredients_list = $ingredients_list,
    p.source = $source,
    p.source_type = $source_type,
    p.source_url = $source_url,
    p.priority = toInteger($priority),
    p.is_partner = toBoolean($is_partner),
    p._new = toInteger($_new),
    p.created_at = $created_at,
    p.updated_at = $updated_at
RETURN p.sku AS sku, p.name AS name
"""

def migrate_data():
    now_str = datetime.datetime.now(datetime.timezone.utc).isoformat()
    success_count = 0
    
    # 撈出 MongoDB 中未被排除的資料
    mongo_docs = collection.find({"exclude": {"$ne": True}})
    
    print("🚀 開始讀取 MongoDB Atlas 資料並轉移至 Neo4j AuraDB...")
    
    with neo4j_driver.session() as session:
        for doc in mongo_docs:
            # 轉換邏輯：打包 brief 與 膚質困擾進陣列
            brief_text = doc.get("brief", "").replace("●", "")
            concerns = doc.get("suits_skin_concerns", [])
            ingredients_list = [brief_text] + concerns if brief_text else concerns
            
            # 欄位映射結構（完全符合妳要求的 is_partner: FALSE, priority: 1）
            params = {
                "sku": str(doc.get("sku")),
                "name": doc.get("name"),
                "brand": doc.get("brand"),
                "category": doc.get("category"),
                "price": float(doc.get("price", 0)),
                "ingredients_list": ingredients_list,
                "source": doc.get("source", "cyberbiz_export"),
                "source_type": "migrated",
                "source_url": f"https://www.cyberbiz.com/products/{doc.get('cyberbiz_id', '')}" if doc.get("cyberbiz_id") else "",
                
                # 🎯 依照妳的要求強制修改並精準對齊的欄位
                "priority": 1,
                "is_partner": False,
                
                "_new": 0,
                "created_at": now_str,
                "updated_at": now_str
            }
            
            # 執行寫入雲端 Neo4j
            session.run(CYPHER_QUERY, params)
            success_count += 1
            print(f" 🟢 成功同步至雲端圖譜: [{params['sku']}] {params['name']}")
            
    print(f"\n 🎉 跨雲端遷移大成功！共計 {success_count} 筆商品順利匯入 Neo4j AuraDB。")

if __name__ == "__main__":
    try:
        migrate_data()
    except Exception as e:
        print(f"❌ 遷移失敗，原因: {e}")