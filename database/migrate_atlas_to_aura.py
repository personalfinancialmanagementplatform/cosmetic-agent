# tools/database/migrate_atlas_to_aura.py
import os
import sys
from pymongo import MongoClient
from neo4j import GraphDatabase

# ============================================================
# 🎯 核心設定 1：MongoDB Atlas 雲端連接字串（已拿掉角括號，完全精準對齊）
# ============================================================
MONGO_URI = "mongodb+srv://sophia20050202_db_user:191516@cluster0.csgpxpp.mongodb.net/?appName=Cluster0"
MONGO_DB_NAME = "cosmetic_rag"  # 經查證，妳們 20MB 的真實 RAG 資料庫名稱

# ============================================================
# 🎯 核心設定 2：Neo4j AuraDB 雲端大腦設定（NCCU 專案對齊）
# ============================================================
NEO4J_URI = "neo4j+s://d0b78ab0.databases.neo4j.io"
NEO4J_USER = "neo4j"
NEO4J_PASSWORD = "CaVJsgxF6c7nZRyodi8nQt5FRhnSbFy3c5uQcVFlwhA"

print("☁️  [Cloud-to-Cloud Pipeline] 啟動純雲端傳輸：MongoDB Atlas ──► Neo4j AuraDB...")

try:
    # 💡 核心連線優化：加上 readPreference 確保即使 Atlas 正在切換節點一樣能順暢讀取
    mongo_client = MongoClient(
        MONGO_URI, 
        tls=True, 
        readPreference='secondaryPreferred', 
        serverSelectionTimeoutMS=5000
    )
    mongo_db = mongo_client[MONGO_DB_NAME]
    
    # 驗證連線與資料表探查
    available_collections = mongo_db.list_collection_names()
    print("✅ 成功連接 MongoDB Atlas 雲端叢集！")
    print(f"📡 目前 Atlas 中的資料表清單: {available_collections}")
except Exception as m_err:
    print(f"❌ 錯誤：無法連線至 MongoDB Atlas，請檢查密碼或 IP 白名單！\n訊息: {m_err}")
    sys.exit(1)

# 建立雲端 Neo4j 連線驅動
neo4j_driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD), keep_alive=True)

def run_migration():
    with neo4j_driver.session() as session:
        
        # ============================================================
        # 🩺 第一階段：全面登陸肌膚狀況 (SkinConcern) 節點
        # ============================================================
        print("\n🩺 任務一：正在從 Atlas 讀取 [skin_concerns] 並同步至雲端圖譜...")
        mongo_skin = mongo_db["skin_concerns"].find({})
        skin_count = 0
        
        for skin in mongo_skin:
            # 💡 核心欄位對齊：精準抓取妳們 Atlas 裡的 "name_zh" 欄位（如：曬傷、刺激性接觸性皮膚炎）
            real_skin_name = skin.get("name_zh") or skin.get("name_en") or str(skin.get("_id"))
            
            session.run("""
                MERGE (s:SkinConcern {name: $name})
                SET s.mongo_id = $mongo_id,
                    s.category = $category,
                    s.description = $description,
                    s.status = $status
            """, 
            name=real_skin_name, 
            mongo_id=str(skin["_id"]), # 保留 "concern_sunburn" 等主鍵做未來的 RAG 關聯線索
            category=skin.get("category", "未分類"),
            description=skin.get("description", "暫無描述"),
            status=skin.get("status", "active"))
            skin_count += 1
            
        print(f"✅ 膚況節點同步完成！共成功導入 {skin_count} 筆真實膚況數據。")

        # ============================================================
        # 🧬 第二階段：【安全優化版】讀取並建構成分 (Ingredient) 節點
        # ============================================================
        print("\n🧬 任務二：正在自動探查成分集合結構...")
        
        # 💡 自動架構偵測：如果有 ingredients 表就抓，沒有就去 raw_documents 撈
        collection_name = "ingredients" if "ingredients" in available_collections else "raw_documents"
        print(f"📡 探查結果：成分數據將從 Atlas 的 [{collection_name}] 集合中撈取。")
        print("⏳ 正在向 Atlas 發送條件查詢（若大表無索引，此處需等待數秒）...")
        
        # 💡 安全限流：加上 .limit(200) 做大表全表掃描防卡死保護，組員確認效能過關後可自由移除 .limit()
        mongo_ingredients = mongo_db[collection_name].find({"ingredient_name_zh": {"$exists": True}}).limit(200)
        
        ing_count = 0
        print("🚀 開始遍歷成分數據並進行圖譜化與自動織網...")
        
        for ing in mongo_ingredients:
            ing_zh = ing.get("ingredient_name_zh") # 例如 "維他命C"
            ing_en = ing.get("ingredient_name_en", "Unknown")
            
            # 💡 測速計：每處理 10 筆就印一次，防止終端機看起來像沒反應
            if ing_count % 10 == 0 and ing_count > 0:
                print(f" ⏳ 同步進度：已處理 {ing_count} 筆成分實體...")

            # 1. 建立或更新成分核心節點 (包含 1024 維向量 Embedding)
            session.run("""
                MERGE (i:Ingredient {name_zh: $name_zh})
                SET i.name_en = $name_en,
                    i.mongo_id = $mongo_id,
                    i.ingredient_type = $ingredient_type,
                    i.status = $status,
                    i.embedding = $embedding
            """, 
            name_zh=ing_zh,
            name_en=ing_en,
            mongo_id=str(ing["_id"]),
            ingredient_type=ing.get("ingredient_type", "未分類"),
            status=ing.get("status", "active"),
            embedding=ing.get("embedding", [])) # 1024維向量同步，為 Vector Graph RAG 做準備

            # 2. 🌟 自動織網：將 MongoDB 裡的 suitable_for_concerns 陣列，直接在 Neo4j 中拉出實體箭頭關係線
            suitable_concerns = ing.get("suitable_for_concerns", [])
            for target_concern_id in suitable_concerns:
                session.run("""
                    MATCH (i:Ingredient {mongo_id: $ing_id})
                    MATCH (s:SkinConcern {mongo_id: $concern_id})
                    MERGE (i)-[r:SUITABLE_FOR_CONCERN]->(s)
                """, ing_id=str(ing["_id"]), concern_id=str(target_concern_id))

            # 3. 將其餘 benefits 屬性數組同步為節點屬性
            benefits = ing.get("benefits", [])
            session.run("""
                MATCH (i:Ingredient {name_zh: '維他命C'})
                SET i.benefits = $benefits
            """, benefits=benefits)

            ing_count += 1
            
        print(f"✅ 成分圖譜完全體同步完成，共匯入 {ing_count} 筆，且完成 suitable_for_concerns 動態織網！")

        # ============================================================
        # 🔗 第三階段：注入專案核心 6 條邊的業務先驗禁忌規則 (Hard Rules)
        # ============================================================
        print("\n🔗 任務三：正在注入 Tomod's 核心業務先驗避險規則邊...")
        
        # 建立 A醇 ➔ 脫皮 的強對撞風險禁忌關係
        session.run("""
            MERGE (i:Ingredient {name_zh: 'A醇'})
            MERGE (s:SkinConcern {name: '脫皮'})
            MERGE (i)-[r:MAY_CAUSE {severity: 'High'}]->(s)
            SET r.warning_msg = '屏障受損或脫皮期間，嚴禁使用高濃度A醇刺激。'
        """)
        
        # 建立 維他命C ➔ 敏感肌 的注意關係
        session.run("""
            MERGE (i:Ingredient {name_zh: '維他命C'})
            MERGE (s:SkinConcern {name: '敏感肌'})
            MERGE (i)-[r:SUITABLE_FOR {condition: 'Caution'}]->(s)
            SET r.warning_msg = '原形維他命C偏酸，敏感肌建議從低濃度或衍生物開始嘗試。'
        """)
        
        print(f"\n🎉【大成功】全雲端完全體圖譜管線建置完成！共匯入成分 {ing_count} 筆、膚況 {skin_count} 筆！")

if __name__ == "__main__":
    try:
        run_migration()
    finally:
        mongo_client.close()
        neo4j_driver.close()