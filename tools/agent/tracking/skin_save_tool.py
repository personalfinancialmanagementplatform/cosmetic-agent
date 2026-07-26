"""
Skin Save Tool
檔案路徑：tools/agent/tracking/skin_save_tool.py
職責：將確認無誤的膚況草稿寫入 Neo4j 資料庫，並檢查連續紀錄天數與報表資格
"""

import os
from datetime import date as Date, timedelta
from typing import Dict, Any, Optional

from schemas.tracking_schema import RecordDraft
from tools.agent.tracking.skin_record_tool import SkinRecordStore

MIN_REPORT_DAYS = 5


def _to_str(val: Any) -> str:
    """安全的轉型函式：若為 Enum 則取 .value，若為字串則直接回傳，Null 則回傳 'other'"""
    if val is None:
        return "other"
    return val.value if hasattr(val, "value") else str(val)


def save_skin_record(
    store: Optional[SkinRecordStore], 
    user_id: str, 
    draft_dict: Dict[str, Any]
) -> Dict[str, Any]:
    """
    [Tool] 將膚況草稿轉換為標準結構並存入 Neo4j，同時計算連勝天數與解鎖狀態
    若傳入的 store 為 None，會自動根據環境變數建立連線。
    """
    close_store_after = False
    if store is None:
        uri = os.getenv("NEO4J_URI", "neo4j+s://d0b78ab0.databases.neo4j.io")
        user = os.getenv("NEO4J_USER", "neo4j")
        password = os.getenv("NEO4J_PASSWORD", "CaVJsgxF6c7nZRyodi8nQt5FRhnSbFy3c5uQcVFlwhA")
        
        store = SkinRecordStore(uri=uri, user=user, password=password)
        close_store_after = True

    try:
        d = RecordDraft(**draft_dict)

        # 推算開始發病日期 (onset_date)
        onset = d.onset_date
        if onset is None and d.duration_days is not None:
            onset = Date.today() - timedelta(days=d.duration_days)

        # 1. 安全提取問題與部位值，避免 AttributeError
        issue_val = _to_str(d.issue)
        zone_val = _to_str(d.zone)

        # 2. 寫入 Neo4j 資料庫
        record_id = store.create(user_id, {
            "date": Date.today(),
            "issue": issue_val,
            "severity": getattr(d, "severity", None),  # 若已刪除 severity 欄位會安全回傳 None
            "zone": zone_val,
            "onset_date": onset,
            "duration_days": d.duration_days,
            "products": d.products or [],
            "note": d.note or "",
        })

        # 3. 檢查連續紀錄天數與報表資格
        elig = store.check_eligibility(user_id, Date.today(), min_days=MIN_REPORT_DAYS)

        if elig["eligible"]:
            extra_msg = "已經連續滿 5 天，可以看膚況分析表囉！"
            quick_replies = [{"label": "📋 看膚況分析表", "value": "我要看膚況分析表"}]
        else:
            extra_msg = f"目前連續記錄 {elig['consecutive_days']} 天，滿 {MIN_REPORT_DAYS} 天就能開膚況分析表！"
            quick_replies = []

        return {
            "record_id": record_id,
            "message": f"記錄好了！{extra_msg}",
            "quick_replies": quick_replies,
            "eligibility": elig,
        }
    finally:
        if close_store_after and store:
            store.close()