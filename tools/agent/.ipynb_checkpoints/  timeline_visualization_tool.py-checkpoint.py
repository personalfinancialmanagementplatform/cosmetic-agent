from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from schemas.tracking_schema import TimelineInput


CONDITION_COLOR_MAP = {
    "dryness": "blue",
    "tightness": "blue",
    "oiliness": "yellow",
    "sticky_feeling": "yellow",
    "redness_feeling": "red",
    "roughness": "gray",
    "stable": "green"
}


AREA_ZH = {
    "forehead": "額頭",
    "nose": "鼻子",
    "left_cheek": "左臉頰",
    "right_cheek": "右臉頰",
    "chin": "下巴",
    "eye_area": "眼周",
    "mouth_area": "嘴周"
}


CONDITION_ZH = {
    "dryness": "偏乾",
    "oiliness": "出油",
    "tightness": "緊繃感",
    "redness_feeling": "泛紅感",
    "roughness": "粗糙感",
    "stable": "穩定",
    "sticky_feeling": "黏膩感"
}


def timeline_visualization_tool(db, data: TimelineInput) -> dict:
    """
    將使用者近期紀錄整理成前端可視覺化的保養地圖與 timeline。
    只做統計與呈現，不做醫療判斷。
    """

    since = datetime.now(timezone.utc) - timedelta(days=data.period_days)

    logs = list(
        db["skin_logs"]
        .find({
            "user_id": data.user_id,
            "created_at": {"$gte": since},
            "status": "active"
        })
        .sort("created_at", 1)
    )

    area_conditions = defaultdict(list)
    timeline_map = defaultdict(list)

    for log in logs:
        area = log["face_area"]
        condition = log["condition"]

        area_conditions[area].append(condition)

        date_key = log["created_at"].date().isoformat()
        timeline_map[date_key].append({
            "face_area": area,
            "condition": condition,
            "severity": log.get("severity"),
            "color": CONDITION_COLOR_MAP.get(condition, "gray")
        })

    face_map = {}

    for area, conditions in area_conditions.items():
        dominant_condition = Counter(conditions).most_common(1)[0][0]

        face_map[area] = {
            "area_label": AREA_ZH.get(area, area),
            "dominant_condition": dominant_condition,
            "condition_label": CONDITION_ZH.get(dominant_condition, dominant_condition),
            "color": CONDITION_COLOR_MAP.get(dominant_condition, "gray"),
            "count": len(conditions)
        }

    timeline = [
        {
            "date": date,
            "records": records
        }
        for date, records in timeline_map.items()
    ]

    safe_summary = build_safe_summary(face_map, data.period_days)

    return {
        "ok": True,
        "period_days": data.period_days,
        "face_map": face_map,
        "timeline": timeline,
        "safe_summary": safe_summary
    }


def build_safe_summary(face_map: dict, period_days: int) -> str:
    if not face_map:
        return f"近 {period_days} 天尚未有足夠紀錄，可以先從今天的保養地圖開始。"

    top_area, info = max(
        face_map.items(),
        key=lambda item: item[1]["count"]
    )

    return (
        f"近 {period_days} 天中，"
        f"{info['area_label']}的{info['condition_label']}被紀錄較多次。"
    )