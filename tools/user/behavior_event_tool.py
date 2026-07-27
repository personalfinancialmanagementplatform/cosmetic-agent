from datetime import datetime, timezone
from uuid import uuid4

from database.cosmetic_db_router import db_router as db


# =========================================================
# Supported Values
# =========================================================

VALID_EVENT_TYPES = [
    # 使用者提出商品需求
    "product_search_requested",
    "preference_expressed",
    "price_constraint_expressed",
    "effect_preference_expressed",
    "brand_preference_expressed",
    "brand_avoidance_expressed",
    "ingredient_avoidance_expressed",
    "skin_concern_expressed",

    # 使用者詢問商品資訊
    "product_information_requested",
    "ingredient_question_asked",
    "safety_question_asked",
    "review_question_asked",
    "price_question_asked",
    "brand_question_asked",
    "effect_question_asked",

    # 商品選擇與決策行為
    "product_comparison_requested",
    "alternative_requested",
    "recommendation_refined",
    "product_revisited",

    # 推薦回饋
    "recommendation_shown",
    "recommendation_accepted",
    "recommendation_rejected",
    "recommendation_feedback",

    # 導購與自行回報
    "outbound_product_clicked",
    "self_reported_purchase",

    # 冷啟動問卷
    "quiz_completed"
]


VALID_EVENT_SOURCES = [
    "conversation",
    "ui",
    "quiz",
    "feedback",
    "agent_trace",
    "partner_platform"
]


VALID_SIGNAL_TYPES = [
    "explicit",
    "inferred",
    "system"
]


VALID_CONTEXT_SCOPES = [
    "session",
    "long_term",
    "unknown"
]


VALID_TARGET_PERSONS = [
    "self",
    "other",
    "unknown"
]


VALID_FEEDBACK_TYPES = [
    "like",
    "dislike",
    "accept",
    "reject",
    "ignore",
    "refine",
    "request_alternative",
    "compare",
    "review_interest",
    "ingredient_interest",
    "price_interest",
    "brand_interest",
    "effect_interest",
    "safety_interest",
    "outbound_click",
    "self_reported_purchase"
]


VALID_FEEDBACK_REASONS = [
    "too_expensive",
    "ingredient_concern",
    "effect_not_matched",
    "brand_not_preferred",
    "review_not_convincing",
    "safety_concern",
    "product_unavailable",
    "wants_alternative",
    "not_interested",
    "already_used",
    "other"
]


# =========================================================
# Normalization Helpers
# =========================================================

def normalize_list(value):
    """
    將單一值或多個值整理成不重複的 list。
    """

    if value is None:
        return []

    if not isinstance(value, (list, tuple, set)):
        value = [value]

    result = []

    for item in value:

        if isinstance(item, str):
            item = item.strip()

        if item in ("", None):
            continue

        if item not in result:
            result.append(item)

    return result


def normalize_number(value):
    """
    將價格欄位轉成非負 float。
    無法轉換時回傳 None。
    """

    if value in (None, ""):
        return None

    try:
        number = float(value)
    except (TypeError, ValueError):
        return None

    if number < 0:
        return None

    return number


def normalize_confidence(value):
    """
    將 confidence 限制在 0～1。
    """

    try:
        confidence = float(value)
    except (TypeError, ValueError):
        confidence = 1.0

    return round(
        max(0.0, min(confidence, 1.0)),
        3
    )


def normalize_datetime(value):
    """
    將 datetime 或 ISO 字串轉成帶 timezone 的 datetime。
    """

    if isinstance(value, datetime):

        if value.tzinfo is None:
            return value.replace(
                tzinfo=timezone.utc
            )

        return value

    if isinstance(value, str):

        try:
            parsed = datetime.fromisoformat(
                value.replace(
                    "Z",
                    "+00:00"
                )
            )

            if parsed.tzinfo is None:
                parsed = parsed.replace(
                    tzinfo=timezone.utc
                )

            return parsed

        except ValueError:
            pass

    return datetime.now(
        timezone.utc
    )


def normalize_optional_text(value):
    """
    整理選填文字欄位。
    """

    if value is None:
        return None

    text = str(value).strip()

    return text if text else None


# =========================================================
# Behavior Event Normalization
# =========================================================

def normalize_behavior_event(event):
    """
    將 Root Agent、Quiz、Feedback 或 UI 傳入的資料，
    統一轉成 User Behavior Event。
    """

    if not isinstance(event, dict):
        raise ValueError(
            "behavior event 必須是 dict"
        )

    event_type = event.get(
        "event_type"
    )

    if event_type not in VALID_EVENT_TYPES:
        raise ValueError(
            f"不支援的 event_type：{event_type}"
        )

    event_source = event.get(
        "event_source",
        "conversation"
    )

    if event_source not in VALID_EVENT_SOURCES:
        raise ValueError(
            f"不支援的 event_source：{event_source}"
        )

    signal_type = event.get(
        "signal_type",
        "explicit"
    )

    if signal_type not in VALID_SIGNAL_TYPES:
        raise ValueError(
            f"不支援的 signal_type：{signal_type}"
        )

    context_scope = event.get(
        "context_scope",
        "unknown"
    )

    if context_scope not in VALID_CONTEXT_SCOPES:
        raise ValueError(
            f"不支援的 context_scope：{context_scope}"
        )

    target_person = event.get(
        "target_person",
        "unknown"
    )

    if target_person not in VALID_TARGET_PERSONS:
        raise ValueError(
            f"不支援的 target_person：{target_person}"
        )

    feedback_type = event.get(
        "feedback_type"
    )

    if (
        feedback_type is not None
        and feedback_type not in VALID_FEEDBACK_TYPES
    ):
        raise ValueError(
            f"不支援的 feedback_type：{feedback_type}"
        )

    feedback_reason = event.get(
        "feedback_reason"
    )

    if (
        feedback_reason is not None
        and feedback_reason not in VALID_FEEDBACK_REASONS
    ):
        raise ValueError(
            f"不支援的 feedback_reason：{feedback_reason}"
        )

    # 同時支援 product_id 與 product_ids
    product_ids = normalize_list(
        event.get("product_ids")
    )

    product_id = event.get(
        "product_id"
    )

    if product_id and product_id not in product_ids:
        product_ids.append(product_id)

    # 同時支援 brand 與 preferred_brands
    preferred_brands = normalize_list(
        event.get("preferred_brands")
    )

    avoided_brands = normalize_list(
        event.get("avoided_brands")
    )

    brand = normalize_optional_text(
        event.get("brand")
    )

    if (
        event_type == "brand_preference_expressed"
        and brand
        and brand not in preferred_brands
    ):
        preferred_brands.append(brand)

    if (
        event_type == "brand_avoidance_expressed"
        and brand
        and brand not in avoided_brands
    ):
        avoided_brands.append(brand)

    # 同時支援 effects 與 preferred_effects
    preferred_effects = normalize_list(
        event.get(
            "preferred_effects",
            event.get("effects")
        )
    )

    metadata = event.get(
        "metadata",
        {}
    )

    if not isinstance(metadata, dict):
        metadata = {}

    return {
        "event_id": (
            event.get("event_id")
            or str(uuid4())
        ),

        "event_type": event_type,
        "event_source": event_source,
        "signal_type": signal_type,

        "confidence": normalize_confidence(
            event.get("confidence", 1.0)
        ),

        "session_id": normalize_optional_text(
            event.get("session_id")
        ),

        "message_id": normalize_optional_text(
            event.get("message_id")
        ),

        "intent": normalize_optional_text(
            event.get("intent")
        ),

        "agent_name": normalize_optional_text(
            event.get("agent_name")
        ),

        "context_scope": context_scope,
        "target_person": target_person,

        "product_ids": product_ids,

        "product_names": normalize_list(
            event.get("product_names")
        ),

        "category": normalize_optional_text(
            event.get("category")
        ),

        "preferred_effects": preferred_effects,

        "skin_concerns": normalize_list(
            event.get("skin_concerns")
        ),

        "avoid_ingredients": normalize_list(
            event.get("avoid_ingredients")
        ),

        "preferred_ingredients": normalize_list(
            event.get("preferred_ingredients")
        ),

        "preferred_brands": preferred_brands,
        "avoided_brands": avoided_brands,

        "price": normalize_number(
            event.get("price")
        ),

        "price_min": normalize_number(
            event.get("price_min")
        ),

        "price_max": normalize_number(
            event.get("price_max")
        ),

        "recommendation_id": normalize_optional_text(
            event.get("recommendation_id")
        ),

        "feedback_type": feedback_type,
        "feedback_reason": feedback_reason,

        "outbound_url": normalize_optional_text(
            event.get("outbound_url")
        ),

        "source_text": normalize_optional_text(
            event.get("source_text")
        ),

        "metadata": metadata,

        "occurred_at": normalize_datetime(
            event.get("occurred_at")
        )
    }


# =========================================================
# Save Behavior Event
# =========================================================

def record_behavior_event(
    user_id,
    event
):
    """
    將標準化後的使用者行為事件寫入 MongoDB。
    """

    if not user_id:
        raise ValueError(
            "user_id 不可為空"
        )

    normalized_event = normalize_behavior_event(
        event
    )

    normalized_event["user_id"] = str(
        user_id
    )

    normalized_event["created_at"] = (
        datetime.now(timezone.utc)
    )

    result = db[
        "user_behavior_events"
    ].insert_one(
        normalized_event
    )

    return {
        "ok": True,
        "event_id": normalized_event["event_id"],
        "mongo_id": str(result.inserted_id),
        "event_type": normalized_event["event_type"]
    }