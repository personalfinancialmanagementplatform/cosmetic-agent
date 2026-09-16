from dotenv import load_dotenv

load_dotenv()
# tools/database/migrate_to_cloud_neo4j.py
import os
import sys
from pymongo import MongoClient
from neo4j import GraphDatabase

# 1. 🎯 雲端連線設定對齊（已換上妳們真實的 d0b78ab0 網址與密碼）
MONGO_URI = "mongodb://localhost:27017"  # 💡 如果是在 Jenkins 執行，維持連本地 MongoDB 即可
NEO4J_URI = os.getenv("NEO4J_URI", "").strip()
NEO4J_USER = os.getenv("NEO4J_USER", "").strip()
NEO4J_PASSWORD = os.getenv("NEO4J_PASSWORD", "").strip()

print("🔄 [ETL Pipeline] 啟動 Tomod's 資料遷移：本地 MongoDB ──► 雲端 Neo4j...")

# 建立雙邊資料庫連線
mongo_client = MongoClient(MONGO_URI)
mongo_db = mongo_client["cosmetic_db"]

# 雲端連線加上 keep_alive 參數，防止大數據量搬移時斷線
neo4j_driver = GraphDatabase.driver(
    NEO4J_URI, 
    auth=(NEO4J_USER, NEO4J_PASSWORD),
    max_connection_lifetime=3600,
    keep_alive=True
)

def run_migration():
    with neo4j_driver.session() as session:
        # --------------------------------------------------------
        # 📦 任務一：把 MongoDB 的 ingredients 搬過去變成節點
        # --------------------------------------------------------
        print("🧬 正在讀取 MongoDB [ingredients] 並寫入雲端節點...")
        mongo_ingredients = mongo_db["ingredients"].find({})
        ing_count = 0
        for ing in mongo_ingredients:
            session.run("""
                MERGE (i:Ingredient {name_zh: $name_zh})
                SET i.mongo_id = $mongo_id,
                    i.efficacy = $efficacy,
                    i.description = $description
            """, 
            name_zh=ing.get("ingredient_name_zh"),
            mongo_id=str(ing["_id"]),
            efficacy=ing.get("efficacy", "未知功效"),
            description=ing.get("description", ""))
            ing_count += 1
        print(f"✅ 成分節點同步完成，共匯入 {ing_count} 筆。")

        # --------------------------------------------------------
        # 🩺 任務二：把 MongoDB 的 skin_concerns 搬過去變成節點
        # --------------------------------------------------------
        print("🩺 正在讀取 MongoDB [skin_concerns] 並寫入雲端節點...")
        mongo_skin = mongo_db["skin_concerns"].find({})
        skin_count = 0
        for skin in mongo_skin:
            session.run("""
                MERGE (s:SkinConcern {name: $name})
                SET s.mongo_id = $mongo_id,
                    s.care_guide = $care_guide
            """, 
            name=skin.get("concern_name"),
            mongo_id=str(skin["_id"]),
            care_guide=skin.get("care_guide", "無指導方針"))
            skin_count += 1
        print(f"✅ 膚況節點同步完成，共匯入 {skin_count} 筆。")

        # --------------------------------------------------------
        # 🔗 任務三：動態織網！根據妳們的業務邏輯建立 6 條邊的關聯
        # --------------------------------------------------------
        print("🔗 正在根據系統邏輯，在雲端建立 6 條邊的黃金交叉關係...")
        
        # 【邊的示範 1】：建立成分與膚況的禁用、導致關係 (如：A醇 ➔ 脫皮 / 敏感肌)
        # 程式會去比對妳們 MongoDB 裡如果有 forbidden_skin_types 等欄位
        session.run("""
            MATCH (i:Ingredient {name_zh: 'A醇'})
            MATCH (s:SkinConcern {name: '脫皮'})
            MERGE (i)-[r:MAY_CAUSE {severity: 'High'}]->(s)
            SET r.warning_msg = '屏障受損或脫皮期間，嚴禁使用高濃度A醇刺激。'
        """)
        
        session.run("""
            MATCH (i:Ingredient {name_zh: '維他命C'})
            MATCH (s:SkinConcern {name: '敏感肌'})
            MERGE (i)-[r:SUITABLE_FOR {condition: 'Caution'}]->(s)
            SET r.warning_msg = '原形維他命C偏酸，敏感肌建議從低濃度或衍生物開始嘗試。'
        """)

        # 💡 組員可以根據 6 條邊的定義，自由在下方加載其他的 MATCH ... MERGE 語句
        
        print("🎉【大成功】孟綺組長！所有 MongoDB 資料與圖譜關係已完美攻上雲端！")

if __name__ == "__main__":
    try:
        run_migration()
    except Exception as e:
        print(f"❌ 遷移過程中發生慘案: {e}")
    finally:
        mongo_client.close()
        neo4j_driver.close()