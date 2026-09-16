from dotenv import load_dotenv

load_dotenv()
import os
# tools/database/migrate_risk_rules_v2.py
import json
import sys
from pymongo import MongoClient
from neo4j import GraphDatabase

# ============================================================
# 🎯 核心設定 1：MongoDB Atlas 雲端連接字串
# ============================================================
MONGO_URI = "REMOVED_EXPOSED_CREDENTIAL"
MONGO_DB_NAME = "cosmetic_rag" 

# ============================================================
# 🎯 核心設定 2：Neo4j AuraDB 雲端大腦設定
# ============================================================
NEO4J_URI = os.getenv("NEO4J_URI", "").strip()
NEO4J_USER = os.getenv("NEO4J_USER", "").strip()
NEO4J_PASSWORD = os.getenv("NEO4J_PASSWORD", "").strip()

print("📡 [Risk-Rules Pipeline] 啟動風險規則節點化管線（精準對齊固定欄位版）...")

try:
    mongo_client = MongoClient(MONGO_URI, tls=True, serverSelectionTimeoutMS=5000)
    mongo_db = mongo_client[MONGO_DB_NAME]
    print("✅ 成功連線 MongoDB Atlas！")
except Exception as m_err:
    print(f"❌ MongoDB 連線失敗: {m_err}")
    sys.exit(1)

neo4j_driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD), keep_alive=True)

def migrate_risk_rules_as_nodes():
    with neo4j_driver.session() as session:
        print("\n🔮 正在讀取 [risk_rules] 並將規則建立為獨立節點...")
        
        mongo_rules = mongo_db["risk_rules"].find({})
        rule_count = 0
        link_count = 0
        
        for rule in mongo_rules:
            rule_id = str(rule["_id"])
            
            # 抽取出關聯名單（用於拉線，不作為節點屬性）
            ing_ids = rule.get("ingredient_ids", [])
            warn_concerns = rule.get("warns_skin_concerns", [])
            
            # 💡 將內嵌物件陣列序列化為 JSON 字串，防禦 Neo4j 的型態限制
            conditions_json = json.dumps(rule.get("conditions", []), ensure_ascii=False)
            
            # 1. 建立 RiskRule 獨立球球
            session.run("""
                MERGE (r:RiskRule {mongo_id: $mongo_id})
                SET r.rule_category = $rule_category,
                    r.conditions = $conditions,
                    r.risk_level = $risk_level,
                    r.risk_label = $risk_label,
                    r.description = $description,
                    r.recommendation = $recommendation,
                    r.risk_outcomes = $risk_outcomes,
                    r.priority = $priority,
                    r.status = $status
            """, 
            mongo_id=rule_id,
            rule_category=rule.get("rule_category", ""),
            conditions=conditions_json,
            risk_level=rule.get("risk_level", ""),
            risk_label=rule.get("risk_label", ""),
            description=rule.get("description", ""),
            recommendation=rule.get("recommendation", ""),
            risk_outcomes=rule.get("risk_outcomes", []),
            priority=rule.get("priority", 0),
            status=rule.get("status", "active"))
            
            rule_count += 1
            
            # 2. 建立左線：(Ingredient) ──► (RiskRule)
            for ing_id in ing_ids:
                session.run("""
                    MATCH (i:Ingredient {mongo_id: $ing_id})
                    MATCH (r:RiskRule {mongo_id: $rule_id})
                    MERGE (i)-[:APPLIES_TO_RULE]->(r)
                """, ing_id=str(ing_id), rule_id=rule_id)
                link_count += 1
                
            # 3. 建立右線：(RiskRule) ──► (SkinConcern) (💥 已修正：徹底移除贅字與非法註解)
            for concern_id in warn_concerns:
                session.run("""
                    MATCH (r:RiskRule {mongo_id: $rule_id})
                    MATCH (s:SkinConcern {mongo_id: $concern_id})
                    MERGE (r)-[:WARNS_CONCERN]->(s)
                """, rule_id=rule_id, concern_id=str(concern_id))
                link_count += 1
                
        print(f"\n🎉【大成功】風險規則資料依據固定格式 100% 精準對齊導入！")
        print(f"🚀 共建立 {rule_count} 顆獨立風險規則球，並織出 {link_count} 條關聯線！")

if __name__ == "__main__":
    try:
        migrate_risk_rules_as_nodes()
    finally:
        mongo_client.close()
        neo4j_driver.close()