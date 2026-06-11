from datetime import datetime, timezone
from schemas.tracking_schema import FaceMapRecordInput


CONDITION_COLOR_MAP = {
    "dryness": "blue",
    "tightness": "blue",
    "oiliness": "yellow",
    "sticky_feeling": "yellow",
    "redness_feeling": "red",
    "roughness": "gray",
    "stable": "green"
}


def face_map_record_tool(db, data: FaceMapRecordInput) -> dict:
    """
    紀錄使用者在臉部地圖上的主觀膚況感受。
    只做紀錄，不做診斷、不推薦商品。
    """

    now = datetime.now(timezone.utc)
    
    record = {
        "user_id": data.user_id,
        "tracking_session_id": data.tracking_session_id,
    
        "face_area": data.face_area,
        "condition": data.condition,
        "severity": data.severity,
    
        "note": data.note,
        "raw_user_input": data.raw_user_input,
    
        "linked_product_id": data.linked_product_id,
        "linked_product_name": data.linked_product_name,
    
        "source": data.source,
        "channel": data.channel,
        "environment": data.environment,
    
        "confidence": data.confidence,
        "need_clarification": data.need_clarification,
        "parser_version": data.parser_version,
    
        "tags": data.tags,
        "metadata": data.metadata,
    
        "color": CONDITION_COLOR_MAP.get(data.condition, "gray"),
    
        "created_at": now,
        "status": data.status,
    
        "compliance_note": data.compliance_note
    }
    result = db["skin_logs"].insert_one(record)

    return {
        "ok": True,
        "log_id": str(result.inserted_id),
        "message": "已完成今日保養地圖紀錄",
        "record_summary": {
            "face_area": data.face_area,
            "condition": data.condition,
            "severity": data.severity,
            "color": record["color"]
        }
    }