# tools/database/migrate_regulations_v2.py
import os
import sys
from pymongo import MongoClient
from neo4j import GraphDatabase

# 💡 強制採用 UTF-8 編碼，徹底封殺 Jenkins 噴 ASCII Codec Error 的翻車危機
sys.stdout.reconfigure(encoding='utf-8')

MONGO_URI = "mongodb+srv://sophia20050202_db_user:191516@cluster0.csgpxpp.mongodb.net/?appName=Cluster0"
MONGO_DB_NAME = "cosmetic_rag" 

NEO4J_URI = "neo4j+s://d0b78ab0.databases.neo4j.io"
NEO4J_USER = "neo4j"
NEO4J_PASSWORD = "CaVJsgxF6c7nZRyodi8nQt5FRhnSbFy3c5uQcVFlwhA"

print("📡 [Regulations & Category Auto-Pipeline] 啟動自動化法規與品類建圖管線...")

try:
    mongo_client = MongoClient(MONGO_URI, tls=True, serverSelectionTimeoutMS=5000)
    mongo_db = mongo_client[MONGO_DB_NAME]
    print("✅ 成功連線 MongoDB Atlas！")
except Exception as m_err:
    print(f"❌ MongoDB 連線失敗: {m_err}")
    sys.exit(1)

neo4j_driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD), keep_alive=True)

def migrate_regulations_and_categories():
    with neo4j_driver.session() as session:
        print("\n🔮 正在讀取 MongoDB regulations，動態建立法規與品類拓撲...")
        
        # 撈取 MongoDB 中的法規資料
        mongo_regs = mongo_db["regulations"].find({})
        reg_count = 0
        cat_count = 0
        link_count = 0
        
        # 用來記錄哪些品類被建立過，方便在最後的日誌印出統計
        created_categories = set()
        
        for reg in mongo_regs:
            reg_id = str(reg["_id"])
            article_name = reg.get("article", "未命名條款")
            text_content = reg.get("text", "")
            
            # 💡 核心優化：直接沿用 MongoDB 裡現成的向量，不浪費 CPU 算力重新下載 BGE-M3 計算
            existing_vector = reg.get("embedding", None)
            
            # 獲取該法規管轄的品類名單 (如: ["面膜", "精華液", "乳液"...])
            categories = reg.get("regulates_categories", [])
            
            print(f" ⏳ 正在處理法規節點：【{article_name}】")
            
            # 1. MERGE 建立 Regulation 節點（保證 100% 欄位通通點名不漏掉）
            session.run("""
                MERGE (r:Regulation {mongo_id: $mongo_id})
                SET r.article = $article,
                    r.law_name = $law_name,
                    r.law_type = $law_type,
                    r.text = $text,
                    r.type = $type,
                    r.regulates_product_count = $product_count,
                    r.embedding = $embedding
            """,
            mongo_id=reg_id,
            article=article_name,
            law_name=reg.get("law_name", ""),
            law_type=reg.get("law_type", ""),
            text=text_content,
            type=reg.get("type", ""),
            product_count=reg.get("regulates_product_count", 0),
            embedding=existing_vector) # 💥 原汁原味的現成向量注入
            
            reg_count += 1
            
            # 2. 自動化織布機：遍歷品類清單，如果品類球不存在就 MERGE 生出來，並拉上關係線
            for cat_name in categories:
                if not cat_name:
                    continue
                
                # MERGE (c:Category {name: $cat_name})：
                # 如果 Neo4j 地圖裡還沒有「面膜」或「精華液」這顆品類球，就自動幫妳生出一顆！
                # 有的話就重複借用，絕對不會重複建立。
                session.run("""
                    MATCH (r:Regulation {mongo_id: $reg_id})
                    MERGE (c:Category {name: $cat_name})
                    MERGE (r)-[:REGULATES_CATEGORY]->(c)
                """, reg_id=reg_id, cat_name=cat_name)
                
                link_count += 1
                if cat_name not in created_categories:
                    created_categories.add(cat_name)
                    cat_count += 1
                
        print(f"\n🎉【基礎法規防護網大成功】")
        print(f"🚀 總共成功建立了 {reg_count} 顆 Regulation 法規安全球！")
        print(f"📦 順便動態生成了 {cat_count} 顆 Category 產品品類球（包含：{', '.join(created_categories)}）！")
        print(f"🔗 並且在兩者之間精準織出了 {link_count} 條 [:REGULATES_CATEGORY] 管轄線！")

if __name__ == "__main__":
    try:
        migrate_regulations_and_categories()
    finally:
        mongo_client.close()
        neo4j_driver.close()