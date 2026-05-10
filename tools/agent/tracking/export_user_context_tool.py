from collections import Counter
from datetime import datetime, timedelta, timezone
from schemas.tracking_schema import ExportUserContextInput


def export_user_context_tool(db, data: ExportUserContextInput) -> dict:
    """
    將 Skin Tracking Agent 管理的資料整理成 Product Analysis Agent 可讀的 user context。
    這是 A2A 的核心輸出。
    """

    since = datetime.now(timezone.utc) - timedelta(days=data.period_days)

    logs = list(db["skin_logs"].find({
        "user_id": data.user_id,
        "created_at": {"$gte": since},
        "status": "active"
    }))

    condition_counter = Counter([log["condition"] for log in logs])
    area_counter = Counter([log["face_area"] for log in logs])

    skin_records_summary = {
        "period_days": data.period_days,
        "frequent_conditions": [
            item[0] for item in condition_counter.most_common(3)
        ],
        "frequent_areas": [
            item[0] for item in area_counter.most_common(3)
        ],
        "record_count": len(logs)
    }

    product_sessions = list(db["product_usage_sessions"].find({
        "user_id": data.user_id,
        "status": "active"
    }))

    product_usage_summary = []

    for session in product_sessions:
        product_id = session.get("product_id")

        product_logs = [
            log for log in logs
            if log.get("linked_product_id") == product_id
        ]

        start_date = session.get("start_date")

        if start_date:
            if start_date.tzinfo is None:
                start_date = start_date.replace(tzinfo=timezone.utc)
        
            usage_days = (datetime.now(timezone.utc) - start_date).days
        else:
            usage_days = None

        product_usage_summary.append({
            "product_id": product_id,
            "usage_days": usage_days,
            "reported_feelings": list({
                log["condition"] for log in product_logs
            }),
            "record_count": len(product_logs)
        })

    customer_profile = db["customer_profiles"].find_one(
        {"user_id": data.user_id}
    ) or {}

    user_preferences = db["user_preferences"].find_one(
        {"user_id": data.user_id}
    ) or {}

    purchase_history = list(
        db["orders"]
        .find(
            {"user_id": data.user_id},
            {
                "_id": 0,
                "order_id": 1,
                "product_ids": 1,
                "created_at": 1,
                "total_amount": 1
            }
        )
        .sort("created_at", -1)
        .limit(5)
    )

    context = {
        "user_id": data.user_id,
        "purpose": data.purpose,
        "skin_records_summary": skin_records_summary,
        "product_usage_summary": product_usage_summary,
        "customer_type": customer_profile.get("customer_type"),
        "customer_type_confidence": customer_profile.get("customer_type_confidence"),
        "preference_tags": user_preferences.get("preference_tags", []),
        "ranking_hints": user_preferences.get("ranking_hints", {}),
        "purchase_history": purchase_history,
        "compliance_note": (
            "All skin records are user-reported subjective feelings, "
            "not medical diagnosis or skin type classification."
        ),
        "created_at": datetime.now(timezone.utc)
    }

    db["user_context_snapshots"].insert_one(context)

    context["_id"] = None

    return {
        "ok": True,
        "user_context": context
    }