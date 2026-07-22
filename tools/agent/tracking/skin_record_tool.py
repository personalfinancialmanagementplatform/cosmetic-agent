"""
Skin Record Neo4j DB Tool
檔案路徑：tools/agent/tracking/skin_record_tool.py
"""

import os
from enum import Enum
from typing import Dict, List, Optional, Any
from pydantic import BaseModel, Field
from neo4j import GraphDatabase


class FaceZoneEnum(str, Enum):
    T_ZONE = "T_ZONE"           # T字部位：額頭、鼻樑、鼻翼、鼻頭
    LEFT_CHEEK = "LEFT_CHEEK"   # 左臉頰區：左眼周、左臉頰
    RIGHT_CHEEK = "RIGHT_CHEEK" # 右臉頰區：右眼周、右臉頰
    CHIN = "CHIN"               # 下巴嘴周區：嘴唇周圍、人中、下巴


class SeverityEnum(str, Enum):
    MILD = "輕微"
    MODERATE = "中度"
    SEVERE = "嚴重"


# 🚀 更新後的資料輸入結構
class SkinRecordCreateInput(BaseModel):
    user_id: str
    issue: str = Field(..., description="肌膚問題，例如：暗沉、乾燥、長痘痘、泛紅")
    zone: FaceZoneEnum = Field(..., description="發生位置")
    severity: SeverityEnum = Field(..., description="嚴重程度：輕微、中度、嚴重")
    severity_description: Optional[str] = Field(None, description="嚴重程度的詳細說明，例如：摸起來粗糙輕微脫皮")
    occurrence_time: str = Field(..., description="什麼時候發生，例如：今天早上、昨天晚上")
    duration: str = Field(..., description="發生多久/持續時間，例如：持續3天、約2小時")
    products_used: Optional[List[str]] = Field(default_factory=list, description="使用的保養品或藥膏")


class SkinRecordTool:
    def __init__(self):
        self.neo4j_uri = os.getenv("NEO4J_URI", "neo4j+s://d0b78ab0.databases.neo4j.io")
        self.neo4j_user = os.getenv("NEO4J_USER", "neo4j")
        self.neo4j_password = os.getenv("NEO4J_PASSWORD", "CaVJsgxF6c7nZRyodi8nQt5FRhnSbFy3c5uQcVFlwhA")
        
        self.driver = GraphDatabase.driver(
            self.neo4j_uri,
            auth=(self.neo4j_user, self.neo4j_password),
            keep_alive=True
        )

    def close(self):
        self.driver.close()

    def create_skin_record_node(self, record_input: SkinRecordCreateInput) -> str:
        """ [Tool] 將完整膚況紀錄寫入 Neo4j """
        cypher = """
        MERGE (u:User {user_id: $user_id})
        MERGE (i:Issue {name: $issue})
        MERGE (z:FaceZone {zone_id: $zone})
        CREATE (r:SkinRecord {
            record_id: randomUUID(),
            timestamp: datetime(),
            date: date(),
            severity: $severity,
            severity_description: $severity_description,
            occurrence_time: $occurrence_time,
            duration: $duration,
            products_used: $products_used,
            is_deleted: false
        })
        CREATE (u)-[:HAS_RECORD]->(r)
        CREATE (r)-[:LOCATED_AT]->(z)
        CREATE (r)-[:HAS_ISSUE]->(i)
        RETURN r.record_id AS record_id
        """
        with self.driver.session() as session:
            result = session.run(
                cypher,
                user_id=record_input.user_id,
                issue=record_input.issue,
                zone=record_input.zone.value if isinstance(record_input.zone, Enum) else record_input.zone,
                severity=record_input.severity.value if isinstance(record_input.severity, Enum) else record_input.severity,
                severity_description=record_input.severity_description or "無特殊說明",
                occurrence_time=record_input.occurrence_time,
                duration=record_input.duration,
                products_used=record_input.products_used or []
            )
            record = result.single()
            return record["record_id"] if record else ""

    def get_logged_days_count(self, user_id: str) -> int:
        cypher = """
        MATCH (u:User {user_id: $user_id})-[:HAS_RECORD]->(r:SkinRecord)
        WHERE r.is_deleted = false
        RETURN count(DISTINCT r.date) AS logged_days
        """
        with self.driver.session() as session:
            result = session.run(cypher, user_id=user_id)
            record = result.single()
            return record["logged_days"] if record else 0

    def query_4zone_aggregate_data(self, user_id: str) -> Dict[str, List[Dict[str, Any]]]:
        cypher = """
        MATCH (u:User {user_id: $user_id})-[:HAS_RECORD]->(r:SkinRecord)-[:LOCATED_AT]->(z:FaceZone),
              (r)-[:HAS_ISSUE]->(i:Issue)
        WHERE r.is_deleted = false
        RETURN z.zone_id AS zone,
               i.name AS issue,
               count(r) AS frequency,
               collect(r.severity) AS severities,
               collect(r.severity_description) AS descriptions
        """
        report_data = {"T_ZONE": [], "LEFT_CHEEK": [], "RIGHT_CHEEK": [], "CHIN": []}
        with self.driver.session() as session:
            result = session.run(cypher, user_id=user_id)
            for row in result:
                z_id = row["zone"]
                if z_id in report_data:
                    report_data[z_id].append({
                        "issue": row["issue"],
                        "frequency": row["frequency"],
                        "severities": row["severities"],
                        "descriptions": row["descriptions"]
                    })
        return report_data