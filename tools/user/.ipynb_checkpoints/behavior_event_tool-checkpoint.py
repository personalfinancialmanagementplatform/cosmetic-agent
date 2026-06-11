from datetime import datetime

from database.cosmetic_db_router import db_router as db


VALID_EVENT_TYPES = [
    "view_product",
    "compare",
    "purchase",
    "save_product",
    "quiz_completed",
    "recommendation_feedback"
]


def normalize_behavior_event(event):
    """
    統一 behavior event 格式。

    目的：
    1. 避免前端傳來的欄位不完整
    2. 確保 analyze_behavior() 可以穩定讀資料
    3. 讓 user_behavior_events collection 格式一致
    """

    event_type = event.get(
        "event_type",
        "view_product"
    )

    if event_type not in VALID_EVENT_TYPES:
        raise ValueError(
            f"不支援的 event_type: {event_type}"
        )

    normalized_event = {
        "event_type": event_type,

        "event_source": event.get(
            "event_source",
            "frontend"
        ),

        "product_id": event.get(
            "product_id"
        ),

        "product_name": event.get(
            "product_name"
        ),

        "brand": event.get(
            "brand"
        ),

        "price": event.get(
            "price"
        ),

        "effects": event.get(
            "effects",
            []
        ),

        "avoid_ingredients": event.get(
            "avoid_ingredients",
            []
        ),

        "clicked_discount": bool(
            event.get("clicked_discount", False)
        ),

        "clicked_review": bool(
            event.get("clicked_review", False)
        ),

        "clicked_ingredient": bool(
            event.get("clicked_ingredient", False)
        ),

        "clicked_brand": bool(
            event.get("clicked_brand", False)
        ),

        "is_new_product": bool(
            event.get("is_new_product", False)
        ),

        "recommendation_id": event.get(
            "recommendation_id"
        ),

        "metadata": event.get(
            "metadata",
            {}
        )
    }

    return normalized_event


def record_behavior_event(
    user_id,
    event
):

    normalized_event = normalize_behavior_event(
        event
    )

    normalized_event["user_id"] = user_id

    normalized_event["created_at"] = datetime.utcnow()

    result = db["user_behavior_events"].insert_one(
        normalized_event
    )

    return {
        "ok": True,
        "event_id": str(result.inserted_id),
        "event_type": normalized_event["event_type"]
    }