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


def _testing_unlock_all() -> bool:
    return os.getenv("BLINK_TESTING_UNLOCK_ALL", "").strip().lower() in {
        "1",
        "true",
        "yes",
        "on",
    }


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

    testing_unlock_all = _testing_unlock_all()
    minimum_days = 1 if testing_unlock_all else MIN_REPORT_DAYS
    elig = store.check_eligibility(user_id, Date.today(), min_days=minimum_days)

    if testing_unlock_all:
        extra_msg = "想看整理後的變化，可以前往膚況分析報告。"
        quick_replies = [{"label": "前往膚況分析報告", "value": "open_skin_report"}]
    elif elig["eligible"]:
        extra_msg = "你已經連續記滿 5 天，現在可以到膚況分析報告看看這段時間的變化囉！"
        quick_replies = [{"label": "查看膚況分析報告", "value": "open_skin_report"}]
    else:
        extra_msg = f"這是連續第 {elig['consecutive_days']} 天；累積滿 {MIN_REPORT_DAYS} 天後，我就能幫你整理膚況變化。"
        quick_replies = []

    return {
        "record_id": record_id,
        "message": f"好，今天的膚況我幫你收好了 ♡ {extra_msg}",
        "quick_replies": quick_replies,
        "eligibility": elig,
    }
