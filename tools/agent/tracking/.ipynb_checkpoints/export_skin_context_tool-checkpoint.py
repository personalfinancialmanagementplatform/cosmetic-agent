from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone

from schemas.tracking_schema import ExportSkinContextInput


def normalize_datetime(dt):
    if dt and dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def calculate_condition_trends(logs, period_days):
    """
    正式版趨勢分析：
    將期間切成前半段與後半段，比較 condition 出現比例變化。
    """

    if not logs:
        return []

    now = datetime.now(timezone.utc)
    since = now - timedelta(days=period_days)
    midpoint = since + timedelta(days=period_days / 2)

    early_counter = Counter()
    recent_counter = Counter()

    early_total = 0
    recent_total = 0

    for log in logs:
        created_at = normalize_datetime(log.get("created_at"))

        if not created_at:
            continue

        condition = log.get("condition")

        if created_at < midpoint:
            early_counter[condition] += 1
            early_total += 1
        else:
            recent_counter[condition] += 1
            recent_total += 1

    all_conditions = set(early_counter.keys()) | set(recent_counter.keys())
    trends = []

    for condition in all_conditions:
        early_rate = early_counter[condition] / early_total if early_total else 0
        recent_rate = recent_counter[condition] / recent_total if recent_total else 0
        delta = round(recent_rate - early_rate, 2)

        if delta >= 0.25:
            trend = "increasing"
        elif delta <= -0.25:
            trend = "decreasing"
        elif recent_rate >= 0.5:
            trend = "frequently_reported"
        else:
            trend = "stable"

        trends.append({
            "condition": condition,
            "early_rate": round(early_rate, 2),
            "recent_rate": round(recent_rate, 2),
            "delta": delta,
            "trend": trend
        })

    return sorted(
        trends,
        key=lambda item: abs(item["delta"]),
        reverse=True
    )


def calculate_area_condition_matrix(logs):
    """
    建立 face_area × condition 的矩陣。
    用來知道哪個臉部區域最常出現哪種主觀感受。
    """

    matrix = defaultdict(Counter)

    for log in logs:
        area = log.get("face_area")
        condition = log.get("condition")

        if area and condition:
            matrix[area][condition] += 1

    return {
        area: dict(counter)
        for area, counter in matrix.items()
    }


def calculate_product_usage_summary(logs, product_sessions, now):
    product_usage_summary = []

    for session in product_sessions:
        product_id = session.get("product_id")

        product_logs = [
            log for log in logs
            if log.get("linked_product_id") == product_id
        ]

        start_date = normalize_datetime(session.get("start_date"))

        usage_days = (now - start_date).days if start_date else None

        condition_counter = Counter([
            log.get("condition")
            for log in product_logs
            if log.get("condition")
        ])

        product_usage_summary.append({
            "tracking_session_id": session.get("tracking_session_id"),
            "product_id": product_id,
            "product_name": session.get("product_name"),
            "usage_days": usage_days,
            "reported_feelings": [
                item[0]
                for item in condition_counter.most_common()
            ],
            "condition_counts": dict(condition_counter),
            "record_count": len(product_logs),
            "status": session.get("status")
        })

    return product_usage_summary


def build_product_related_patterns(product_usage_summary):
    """
    只整理產品使用期間的紀錄 pattern。
    不推論過敏原，不判斷產品是否造成某狀況。
    """

    patterns = []

    for item in product_usage_summary:
        condition_counts = item.get("condition_counts", {})
        record_count = max(item.get("record_count", 0), 1)

        for condition, count in condition_counts.items():
            ratio = count / record_count

            if ratio >= 0.5 and item.get("record_count", 0) >= 2:
                patterns.append({
                    "product_id": item.get("product_id"),
                    "product_name": item.get("product_name"),
                    "condition": condition,
                    "pattern": "frequently_reported_during_usage",
                    "ratio": round(ratio, 2),
                    "record_count": item.get("record_count", 0)
                })

    return patterns


def export_skin_context_tool(db, data: ExportSkinContextInput) -> dict:
    """
    匯出 Skin Tracking Agent 的長期膚況 context。

    本 tool 只輸出膚況追蹤資料：
    - skin logs summary
    - face area trends
    - product usage related records
    - user skin profile

    不輸出：
    - customer_type
    - preference_tags
    - ranking_hints
    - purchase_history
    """

    now = datetime.now(timezone.utc)
    since = now - timedelta(days=data.period_days)

    logs = list(
        db["skin_logs"].find({
            "user_id": data.user_id,
            "created_at": {"$gte": since},
            "status": "active"
        })
    )

    condition_counter = Counter([
        log.get("condition")
        for log in logs
        if log.get("condition")
    ])

    area_counter = Counter([
        log.get("face_area")
        for log in logs
        if log.get("face_area")
    ])

    total_logs = max(len(logs), 1)

    current_skin_signals = {
        condition: round(count / total_logs, 2)
        for condition, count in condition_counter.items()
    }

    recent_trends = calculate_condition_trends(
        logs=logs,
        period_days=data.period_days
    )

    area_condition_matrix = calculate_area_condition_matrix(logs)

    skin_records_summary = {
        "period_days": data.period_days,
        "record_count": len(logs),
        "frequent_conditions": [
            item[0]
            for item in condition_counter.most_common(5)
        ],
        "frequent_areas": [
            item[0]
            for item in area_counter.most_common(5)
        ],
        "condition_counts": dict(condition_counter),
        "area_counts": dict(area_counter)
    }

    product_sessions = list(
        db["product_usage_sessions"].find({
            "user_id": data.user_id,
            "status": "active"
        })
    )

    product_usage_summary = calculate_product_usage_summary(
        logs=logs,
        product_sessions=product_sessions,
        now=now
    )

    product_related_patterns = build_product_related_patterns(
        product_usage_summary
    )

    user_skin_profile = {
        "user_id": data.user_id,
        "period_days": data.period_days,
        "current_skin_signals": current_skin_signals,
        "frequent_areas": [
            item[0]
            for item in area_counter.most_common(5)
        ],
        "area_condition_matrix": area_condition_matrix,
        "recent_trends": recent_trends,
        "product_related_patterns": product_related_patterns,
        "updated_at": now,
        "compliance_note": (
            "This profile summarizes user-reported subjective skin records. "
            "It does not diagnose skin conditions or infer medical causes."
        )
    }

    db["user_skin_profiles"].update_one(
        {"user_id": data.user_id},
        {"$set": user_skin_profile},
        upsert=True
    )

    context = {
        "user_id": data.user_id,
        "purpose": data.purpose,
        "skin_records_summary": skin_records_summary,
        "user_skin_profile": user_skin_profile,
        "product_usage_summary": product_usage_summary,
        "compliance_note": (
            "All skin records are user-reported subjective feelings, "
            "not medical diagnosis or skin type classification."
        ),
        "created_at": now
    }

    db["skin_context_snapshots"].insert_one(context)

    context["_id"] = None

    return {
        "ok": True,
        "skin_context": context
    }