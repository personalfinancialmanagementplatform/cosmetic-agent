"""
Skin Save Tool
檔案路徑：tools/agent/tracking/skin_save_tool.py
職責：將確認無誤的膚況草稿寫入 Neo4j 資料庫，並檢查連續紀錄天數與報表資格
"""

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
    store 必須由 application/service 層注入，避免 tool 偷建連線或使用 fallback 密碼。
    """
    if store is None:
        raise ValueError("SkinRecordStore is required")

    d = RecordDraft(**draft_dict)

    onset = d.onset_date
    if onset is None and d.duration_days is not None:
        onset = Date.today() - timedelta(days=d.duration_days)

    record_id = store.create(user_id, {
        "date": Date.today(),
        "issue": _to_str(d.issue),
        "severity": d.severity,
        "zone": _to_str(d.zone),
        "onset_date": onset,
        "duration_days": d.duration_days,
        "products": d.products or [],
        "note": d.note or "",
        "record_status": d.record_status.value,
        "stability_source": d.stability_source.value if d.stability_source else None,
    })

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
