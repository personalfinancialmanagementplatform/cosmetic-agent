# tools/database/migrate_atlas_to_aura.py
import os
import sys
from pymongo import MongoClient
from neo4j import GraphDatabase

# ============================================================
# 🎯 核心設定 1：MongoDB Atlas 雲端連接字串
# ============================================================
MONGO_URI = "mongodb+srv://sophia20050202_db_user:191516@cluster0.csgpxpp.mongodb.net/?appName=Cluster0"
MONGO_DB_NAME = "cosmetic_rag" 

# ============================================================
# 🎯 核心設定 2：Neo4j AuraDB 雲端大腦設定（NCCU 專案對齊）
# ============================================================
NEO4J_URI = "neo4j+s://d0b78ab0.databases.neo4j.io"
NEO4J_USER = "neo4j"
NEO4J_PASSWORD = "CaVJsgxF6c7nZRyodi8nQt5FRhnSbFy3c5uQcVFlwhA"

print("☁️  [Cloud-to-Cloud Pipeline] 啟動純雲端傳輸：MongoDB Atlas ──► Neo4j AuraDB...")

try:
    mongo_client = MongoClient(
        MONGO_URI, 
        tls=True, 
        readPreference='secondaryPreferred', 
        serverSelectionTimeoutMS=5000
    )
    mongo_db = mongo_client[MONGO_DB_NAME]
    
    available_collections = mongo_db.list_collection_names()
    print("✅ 成功連接 MongoDB Atlas 雲端叢集！")
    print(f"📡 目前 Atlas 中的資料表清單: {available_collections}")
except Exception as m_err:
    print(f"❌ 錯誤：無法連線至 MongoDB Atlas，請檢查密碼或 IP 白名單！\n訊息: {m_err}")
    sys.exit(1)

neo4j_driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD), keep_alive=True)

def run_migration():
    with neo4j_driver.session() as session:
        
        # ============================================================
        # 🩺 第一階段：全面登陸肌膚狀況 (SkinConcern) 節點（💥 欄位完全體升級）
        # ============================================================
        print("\n🩺 任務一：正在從 Atlas 讀取 [skin_concerns] 並同步至雲端圖譜...")
        mongo_skin = mongo_db["skin_concerns"].find({})
        skin_count = 0
        
        for skin in mongo_skin:
            real_skin_name = skin.get("name_zh") or skin.get("name_en") or str(skin.get("_id"))
            
            # 🌟 補齊：common_signs, last_verified_at, name_en, normalized_name, related_concern_ids, embedding
            session.run("""
                MERGE (s:SkinConcern {name: $name})
                SET s.mongo_id = $mongo_id,
                    s.category = $category,
                    s.description = $description,
                    s.status = $status,
                    s.name_en = $name_en,
                    s.normalized_name = $normalized_name,
                    s.last_verified_at = $last_verified_at,
                    s.common_signs = $common_signs,
                    s.related_concern_ids = $related_concern_ids,
                    s.embedding = $embedding
            """, 
            name=real_skin_name, 
            mongo_id=str(skin["_id"]),
            category=skin.get("category", "未分類"),
            description=skin.get("description", "暫無描述"),
            status=skin.get("status", "active"),
            name_en=skin.get("name_en", "Unknown"),
            normalized_name=skin.get("normalized_name", ""),
            last_verified_at=skin.get("last_verified_at", ""),
            common_signs=skin.get("common_signs", []),
            related_concern_ids=skin.get("related_concern_ids", []),
            embedding=skin.get("embedding", [])) # 載入膚況向量，供 Vector 圖譜檢索
            
            skin_count += 1
            
        print(f"✅ 膚況節點同步完成！共成功導入 {skin_count} 筆真實膚況數據（含核心向量與症狀欄位）。")

        # ============================================================
        # 🧬 第二階段：讀取並建構成分 (Ingredient) 節點（💥 已剔除不合法 # 註解）
        # ============================================================
        print("\n🧬 任務二：正在自動探查成分集合結構...")
        
        collection_name = "ingredients" if "ingredients" in available_collections else "raw_documents"
        print(f"📡 探查結果：成分數據將從 Atlas 的 [{collection_name}] 集合中撈取。")
        
        mongo_ingredients = mongo_db[collection_name].find({"ingredient_name_zh": {"$exists": True}})
        
        ing_count = 0
        print("🚀 開始遍歷成分數據並進行圖譜化與自動織網...")
        
        for ing in mongo_ingredients:
            ing_zh = ing.get("ingredient_name_zh")
            ing_en = ing.get("ingredient_name_en", "Unknown")
            
            if ing_count % 10 == 0 and ing_count > 0:
                print(f" ⏳ 同步進度：已處理 {ing_count} 筆成分實體...")

            # 🌟 核心修正：字串內部絕無任何 # 符號，徹底阻絕 CypherSyntaxError
            session.run("""
                MERGE (i:Ingredient {name_zh: $name_zh})
                SET i.name_en = $name_en,
                    i.mongo_id = $mongo_id,
                    i.ingredient_type = $ingredient_type,
                    i.status = $status,
                    i.embedding = $embedding,
                    i.benefits = $benefits,                 
                    i.avoid_for = $avoid_for,               
                    i.risks = $risks,                       
                    i.aliases = $aliases,                   
                    i.last_verified_at = $last_verified_at, 
                    i.suitable_for = $suitable_for,         
                    i.usage_notes = $usage_notes,           
                    i.contraindications = $contraindications, 
                    i.source_types = $source_types          
            """, 
            name_zh=ing_zh,
            name_en=ing_en,
            mongo_id=str(ing["_id"]),
            ingredient_type=ing.get("ingredient_type", "未分類"),
            status=ing.get("status", "active"),
            embedding=ing.get("embedding", []),
            benefits=ing.get("benefits", []),
            avoid_for=ing.get("avoid_for", []),
            risks=ing.get("risks", []),
            aliases=ing.get("aliases", []),
            last_verified_at=ing.get("last_verified_at", ""),
            suitable_for=ing.get("suitable_for", []),
            usage_notes=ing.get("usage_notes", []),
            contraindications=ing.get("contraindications", []),
            source_types=ing.get("source_types", []))

            # 2. 自動織網關係線
            suitable_concerns = ing.get("suitable_for_concerns", [])
            for target_concern_id in suitable_concerns:
                session.run("""
                    MATCH (i:Ingredient {mongo_id: $ing_id})
                    MATCH (s:SkinConcern {mongo_id: $concern_id})
                    MERGE (i)-[r:SUITABLE_FOR_CONCERN]->(s)
                """, ing_id=str(ing["_id"]), concern_id=str(target_concern_id))

            ing_count += 1
            
        print(f"\n🎉【大成功】全雲端無損圖譜管線建置完成！共匯入成分 {ing_count} 筆、膚況 {skin_count} 筆！")

if __name__ == "__main__":
    try:
        run_migration()
    finally:
        mongo_client.close()
        neo4j_driver.close()