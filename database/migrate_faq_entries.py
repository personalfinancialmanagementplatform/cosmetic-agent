from dotenv import load_dotenv

load_dotenv()
import os
# tools/database/migrate_faq_entries.py
import sys
from pymongo import MongoClient
from neo4j import GraphDatabase

MONGO_URI = "REMOVED_EXPOSED_CREDENTIAL"
MONGO_DB_NAME = "cosmetic_rag" 

NEO4J_URI = os.getenv("NEO4J_URI", "").strip()
NEO4J_USER = os.getenv("NEO4J_USER", "").strip()
NEO4J_PASSWORD = os.getenv("NEO4J_PASSWORD", "").strip()

print("📡 [FAQ-Entries Pipeline] 啟動問答知識庫搬移管線...")

try:
    mongo_client = MongoClient(MONGO_URI, tls=True, serverSelectionTimeoutMS=5000)
    mongo_db = mongo_client[MONGO_DB_NAME]
    print("✅ 成功連線 MongoDB Atlas！")
except Exception as m_err:
    print(f"❌ MongoDB 連線失敗: {m_err}")
    sys.exit(1)

neo4j_driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD), keep_alive=True)

def migrate_faq_entries():
    with neo4j_driver.session() as session:
        print("\n🔮 正在讀取 [faq_entries] 並將問答建立為獨立節點...")
        
        mongo_faqs = mongo_db["faq_entries"].find({})
        faq_count = 0
        link_count = 0
        
        for faq in mongo_faqs:
            faq_id = str(faq["_id"])
            
            ingredient_ids = faq.get("related_ingredient_ids", [])
            concern_ids = faq.get("related_skin_concern_ids", [])
            
            # 自動拆解並轉換 MongoDB 的 $date 物件型態
            created_at_val = ""
            updated_at_val = ""
            if isinstance(faq.get("created_at"), dict) and "$date" in faq["created_at"]:
                created_at_val = faq["created_at"]["$date"]
            if isinstance(faq.get("updated_at"), dict) and "$date" in faq["updated_at"]:
                updated_at_val = faq["updated_at"]["$date"]
            
            # 1. 建立 FAQEntry 獨立節點（排排站點名指定欄位，風格與先前搬家完全對齊）
            session.run("""
                MERGE (f:FAQEntry {mongo_id: $mongo_id})
                SET f.question = $question,
                    f.answer = $answer,
                    f.faq_type = $faq_type,
                    f.status = $status,
                    f.created_at = $created_at,
                    f.updated_at = $updated_at
            """, 
            mongo_id=faq_id,
            question=faq.get("question", ""),
            answer=faq.get("answer", ""),
            faq_type=faq.get("faq_type", ""),
            status=faq.get("status", "active"),
            created_at=created_at_val,
            updated_at=updated_at_val)
            
            faq_count += 1
            
            # 2. 建立關聯線：(FAQEntry) ──► (Ingredient)
            for ing_id in ingredient_ids:
                session.run("""
                    MATCH (f:FAQEntry {mongo_id: $faq_id})
                    MATCH (i:Ingredient {mongo_id: $ing_id})
                    MERGE (f)-[:FAQ_ABOUT_INGREDIENT]->(i)
                """, faq_id=faq_id, ing_id=str(ing_id))
                link_count += 1
                
            # 3. 建立關聯線：(FAQEntry) ──► (SkinConcern)
            for concern_id in concern_ids:
                session.run("""
                    MATCH (f:FAQEntry {mongo_id: $faq_id})
                    MATCH (s:SkinConcern {mongo_id: $concern_id})
                    MERGE (f)-[:FAQ_ABOUT_CONCERN]->(s)
                """, faq_id=faq_id, concern_id=str(concern_id))
                link_count += 1
                
        print(f"\n🎉【大成功】問答知識庫資料 100% 精準對齊導入！")
        print(f"🚀 共建立 {faq_count} 顆 FAQEntry 問答球，並織出 {link_count} 條關聯線！")

if __name__ == "__main__":
    try:
        migrate_faq_entries()
    finally:
        mongo_client.close()
        neo4j_driver.close()