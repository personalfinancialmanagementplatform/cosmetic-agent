from dotenv import load_dotenv

load_dotenv()
import os
import datetime
from pymongo import MongoClient
from neo4j import GraphDatabase

# 雙雲端資料庫連線設定
MONGO_URI = "REMOVED_EXPOSED_CREDENTIAL"
MONGO_DB_NAME = "cosmetic_rag"
MONGO_COLLECTION = "products"

NEO4J_URI = os.getenv("NEO4J_URI", "").strip()
NEO4J_USER = os.getenv("NEO4J_USER", "").strip()
NEO4J_PASSWORD = os.getenv("NEO4J_PASSWORD", "").strip()

print("📡 正在連線到 MongoDB Atlas 與 Neo4j AuraDB...")
mongo_client = MongoClient(MONGO_URI)
db = mongo_client[MONGO_DB_NAME]
collection = db[MONGO_COLLECTION]

neo4j_driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))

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
RETURN p.sku
"""

def force_migrate():
    now_str = datetime.datetime.now(datetime.timezone.utc).isoformat()
    
    # 🎯 關鍵修正：使用空字典 {}，強制撈出 MongoDB 裡面的「所有」305 筆資料
    all_docs = list(collection.find({}))
    print(f"📦 成功從 MongoDB 讀取到 {len(all_docs)} 筆原始資料！開始強行寫入 Neo4j...")
    
    success_count = 0
    with neo4j_driver.session() as session:
        for doc in all_docs:
            brief_text = doc.get("brief", "").replace("●", "") if doc.get("brief") else ""
            concerns = doc.get("suits_skin_concerns", []) if doc.get("suits_skin_concerns") else []
            ingredients_list = [brief_text] + concerns if brief_text else concerns
            
            # 強制校正所有需要的欄位
            params = {
                "sku": str(doc.get("sku")) if doc.get("sku") else f"UNKNOWN-{success_count}",
                "name": doc.get("name", "未命名商品"),
                "brand": doc.get("brand", "未知品牌"),
                "category": doc.get("category", "臉部保養"),
                "price": float(doc.get("price", 0)) if doc.get("price") else 0.0,
                "ingredients_list": ingredients_list,
                "source": doc.get("source", "cyberbiz_export"),
                "source_type": "migrated",
                "source_url": f"https://www.cyberbiz.com/products/{doc.get('cyberbiz_id', '')}" if doc.get("cyberbiz_id") else "",
                
                # 🎯 依照妳要求的最新正確設定
                "priority": 1,
                "is_partner": True,
                
                "_new": 0,
                "created_at": now_str,
                "updated_at": now_str
            }
            
            session.run(CYPHER_QUERY, params)
            success_count += 1
            if success_count % 50 == 0 or success_count == len(all_docs):
                print(f" ⏳ 已完成同步 {success_count} / {len(all_docs)} 筆商品...")
                
    print(f"\n🎉 強制覆蓋遷移完成！總共成功將 {success_count} 筆商品完全寫入 Neo4j AuraDB。")

if __name__ == "__main__":
    try:
        force_migrate()
    except Exception as e:
        print(f"❌ 執行失敗，原因: {e}")
