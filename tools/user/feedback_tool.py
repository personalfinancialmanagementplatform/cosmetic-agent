from datetime import datetime, timezone

from database.cosmetic_db_router import db_router as db

from tools.user.behavior_event_tool import (
    normalize_behavior_event
)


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


FEEDBACK_EVENT_MAPPING = {
    "like": {
        "event_type": "recommendation_feedback",
        "feedback_type": "like"
    },

    "dislike": {
        "event_type": "recommendation_feedback",
        "feedback_type": "dislike"
    },

    "accept": {
        "event_type": "recommendation_accepted",
        "feedback_type": "accept"
    },

    "reject": {
        "event_type": "recommendation_rejected",
        "feedback_type": "reject"
    },

    "ignore": {
        "event_type": "recommendation_feedback",
        "feedback_type": None
    },

    "refine": {
        "event_type": "recommendation_refined",
        "feedback_type": "refine"
    },

    "request_alternative": {
        "event_type": "alternative_requested",
        "feedback_type": None
    },

    "compare": {
        "event_type": "product_comparison_requested",
        "feedback_type": None
    },

    "review_interest": {
        "event_type": "review_question_asked",
        "feedback_type": None
    },

    "ingredient_interest": {
        "event_type": "ingredient_question_asked",
        "feedback_type": None
    },

    "price_interest": {
        "event_type": "price_question_asked",
        "feedback_type": None
    },

    "brand_interest": {
        "event_type": "brand_question_asked",
        "feedback_type": None
    },

    "effect_interest": {
        "event_type": "effect_question_asked",
        "feedback_type": None
    },

    "safety_interest": {
        "event_type": "safety_question_asked",
        "feedback_type": None
    },

    "outbound_click": {
        "event_type": "outbound_product_clicked",
        "feedback_type": None
    },

    "self_reported_purchase": {
        "event_type": "self_reported_purchase",
        "feedback_type": None
    }
}


PRODUCT_REQUIRED_FEEDBACK_TYPES = {
    "compare",
    "review_interest",
    "ingredient_interest",
    "price_interest",
    "brand_interest",
    "effect_interest",
    "safety_interest",
    "outbound_click",
    "self_reported_purchase"
}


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

        if item not in ("", None) and item not in result:
            result.append(item)

    return result


def get_product_ids(feedback):
    """
    同時支援 product_id 與 product_ids。
    """

    product_ids = normalize_list(
        feedback.get("product_ids")
    )

    product_id = feedback.get(
        "product_id"
    )

    if product_id and product_id not in product_ids:
        product_ids.append(product_id)

    return product_ids


def validate_feedback(feedback):
    """
    驗證推薦回饋必要欄位。
    """

    if not isinstance(feedback, dict):
        raise ValueError(
            "feedback 必須是 dict"
        )

    feedback_type = feedback.get(
        "feedback_type"
    )

    if feedback_type not in VALID_FEEDBACK_TYPES:
        raise ValueError(
            f"不支援的 feedback_type：{feedback_type}"
        )

    feedback_reason = feedback.get(
        "feedback_reason"
    )

    if (
        feedback_reason is not None
        and feedback_reason not in VALID_FEEDBACK_REASONS
    ):
        raise ValueError(
            f"不支援的 feedback_reason：{feedback_reason}"
        )

    if not feedback.get("recommendation_id"):
        raise ValueError(
            "feedback 缺少 recommendation_id"
        )

    product_ids = get_product_ids(
        feedback
    )

    if (
        feedback_type in PRODUCT_REQUIRED_FEEDBACK_TYPES
        and not product_ids
    ):
        raise ValueError(
            f"{feedback_type} 需要至少一個 product_id"
        )

    if (
        feedback_type == "outbound_click"
        and not feedback.get("outbound_url")
    ):
        raise ValueError(
            "outbound_click 需要 outbound_url"
        )


def build_behavior_event_from_feedback(
    user_id,
    feedback
):
    """
    將推薦回饋轉成 User Behavior Event。
    """

    validate_feedback(
        feedback
    )

    feedback_type = feedback[
        "feedback_type"
    ]

    mapping = FEEDBACK_EVENT_MAPPING[
        feedback_type
    ]

    metadata = feedback.get(
        "metadata",
        {}
    )

    if not isinstance(metadata, dict):
        metadata = {}

    metadata = {
        **metadata,
        "original_feedback_type": feedback_type
    }

    event = {
        "event_type": mapping["event_type"],
        "event_source": "feedback",
        "signal_type": "explicit",
        "confidence": feedback.get(
            "confidence",
            1.0
        ),

        "session_id": feedback.get(
            "session_id"
        ),

        "message_id": feedback.get(
            "message_id"
        ),

        "agent_name": feedback.get(
            "agent_name",
            "recommendation_agent"
        ),

        "intent": "recommendation_feedback",

        "context_scope": feedback.get(
            "context_scope",
            "session"
        ),

        "target_person": feedback.get(
            "target_person",
            "self"
        ),

        "product_ids": get_product_ids(
            feedback
        ),

        "product_names": normalize_list(
            feedback.get("product_names")
        ),

        "category": feedback.get(
            "category"
        ),

        "preferred_effects": normalize_list(
            feedback.get("preferred_effects")
        ),

        "skin_concerns": normalize_list(
            feedback.get("skin_concerns")
        ),

        "avoid_ingredients": normalize_list(
            feedback.get("avoid_ingredients")
        ),

        "preferred_ingredients": normalize_list(
            feedback.get("preferred_ingredients")
        ),

        "preferred_brands": normalize_list(
            feedback.get("preferred_brands")
        ),

        "avoided_brands": normalize_list(
            feedback.get("avoided_brands")
        ),

        "price": feedback.get("price"),
        "price_min": feedback.get("price_min"),
        "price_max": feedback.get("price_max"),

        "recommendation_id": feedback.get(
            "recommendation_id"
        ),

        "feedback_type": mapping[
            "feedback_type"
        ],

        "feedback_reason": feedback.get(
            "feedback_reason"
        ),

        "outbound_url": feedback.get(
            "outbound_url"
        ),

        "source_text": feedback.get(
            "feedback_text",
            feedback.get("source_text")
        ),

        "metadata": metadata,

        "occurred_at": feedback.get(
            "occurred_at"
        )
    }

    normalized_event = normalize_behavior_event(
        event
    )

    normalized_event["user_id"] = user_id
    normalized_event["created_at"] = (
        datetime.now(timezone.utc)
    )

    return normalized_event


def build_feedback_document(
    user_id,
    feedback
):
    """
    建立 recommendation_feedback 文件。
    """

    now = datetime.now(
        timezone.utc
    )

    return {
        "user_id": user_id,

        "recommendation_id": feedback.get(
            "recommendation_id"
        ),

        "product_ids": get_product_ids(
            feedback
        ),

        "feedback_type": feedback.get(
            "feedback_type"
        ),

        "feedback_reason": feedback.get(
            "feedback_reason"
        ),

        "feedback_text": feedback.get(
            "feedback_text",
            feedback.get("source_text")
        ),

        "session_id": feedback.get(
            "session_id"
        ),

        "message_id": feedback.get(
            "message_id"
        ),

        "outbound_url": feedback.get(
            "outbound_url"
        ),

        "metadata": (
            feedback.get("metadata")
            if isinstance(
                feedback.get("metadata"),
                dict
            )
            else {}
        ),

        "occurred_at": feedback.get(
            "occurred_at",
            now
        ),

        "created_at": now
    }


def log_recommendation_feedback(
    user_id,
    feedback
):
    """
    儲存推薦回饋，並建立相對應的行為事件。

    寫入：
    - recommendation_feedback
    - user_behavior_events
    """

    if not user_id:
        raise ValueError(
            "user_id 不可為空"
        )

    validate_feedback(
        feedback
    )

    feedback_document = build_feedback_document(
        user_id,
        feedback
    )

    behavior_event = build_behavior_event_from_feedback(
        user_id,
        feedback
    )

    feedback_result = db[
        "recommendation_feedback"
    ].insert_one(
        feedback_document
    )

    event_result = db[
        "user_behavior_events"
    ].insert_one(
        behavior_event
    )

    return {
        "ok": True,
        "feedback_id": str(
            feedback_result.inserted_id
        ),
        "event_id": behavior_event[
            "event_id"
        ],
        "event_mongo_id": str(
            event_result.inserted_id
        ),
        "event_type": behavior_event[
            "event_type"
        ]
    }