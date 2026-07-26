from datetime import datetime, timezone

from database.cosmetic_db_router import db_router as db


OLD_PROFILE_WEIGHT = 0.7
NEW_PROFILE_WEIGHT = 0.3


RANKING_WEIGHT_KEYS = [
    "safety_score",
    "price_value_score",
    "review_score",
    "ingredient_match_score",
    "brand_score"
]


DEFAULT_RANKING_WEIGHTS = {
    "safety_score": 0.30,
    "price_value_score": 0.20,
    "review_score": 0.15,
    "ingredient_match_score": 0.25,
    "brand_score": 0.10
}


def model_to_dict(value):
    """
    將 Pydantic Model 或 dict 轉成 dict。
    """

    if isinstance(value, dict):
        return value.copy()

    if hasattr(value, "model_dump"):
        return value.model_dump()

    if hasattr(value, "dict"):
        return value.dict()

    raise ValueError(
        "輸入必須是 dict 或 Pydantic Model"
    )


def normalize_list(
    value,
    max_items=None
):
    """
    將輸入整理成不重複的 list。
    """

    if value is None:
        return []

    if not isinstance(
        value,
        (list, tuple, set)
    ):
        value = [value]

    result = []

    for item in value:

        if isinstance(item, str):
            item = item.strip()

        if (
            item not in ("", None)
            and item not in result
        ):
            result.append(item)

        if (
            max_items is not None
            and len(result) >= max_items
        ):
            break

    return result


def merge_lists(
    old_values,
    new_values,
    max_items
):
    """
    新資料優先，並保留舊資料中未重複的內容。
    """

    return normalize_list(
        normalize_list(new_values)
        + normalize_list(old_values),
        max_items=max_items
    )


def normalize_ranking_weights(
    weights
):
    """
    確保五個排序權重存在，
    且加總為 1.0。
    """

    if not isinstance(weights, dict):
        return DEFAULT_RANKING_WEIGHTS.copy()

    normalized = {}

    for key in RANKING_WEIGHT_KEYS:

        try:
            value = float(
                weights.get(key, 0)
            )

        except (TypeError, ValueError):
            value = 0.0

        normalized[key] = max(
            value,
            0.0
        )

    total = sum(
        normalized.values()
    )

    if total <= 0:
        return DEFAULT_RANKING_WEIGHTS.copy()

    normalized = {
        key: round(
            value / total,
            4
        )
        for key, value
        in normalized.items()
    }

    difference = round(
        1.0 - sum(normalized.values()),
        4
    )

    largest_key = max(
        normalized,
        key=normalized.get
    )

    normalized[largest_key] = round(
        normalized[largest_key]
        + difference,
        4
    )

    return normalized


def merge_ranking_weights(
    old_weights,
    new_weights
):
    """
    以舊資料 70%、新資料 30%
    合併商品排序權重。
    """

    old_weights = normalize_ranking_weights(
        old_weights
    )

    new_weights = normalize_ranking_weights(
        new_weights
    )

    merged = {}

    for key in RANKING_WEIGHT_KEYS:

        merged[key] = (
            old_weights[key]
            * OLD_PROFILE_WEIGHT
            +
            new_weights[key]
            * NEW_PROFILE_WEIGHT
        )

    return normalize_ranking_weights(
        merged
    )


def normalize_preference_profile(
    profile
):
    """
    將 PreferenceProfile 整理成標準格式。
    """

    profile = model_to_dict(
        profile
    )

    strategy = profile.get(
        "presentation_strategy",
        {}
    )

    if not isinstance(strategy, dict):
        strategy = {}

    try:
        confidence = float(
            profile.get(
                "profile_confidence",
                0
            )
        )

    except (TypeError, ValueError):
        confidence = 0.0

    return {
        "preference_tags": normalize_list(
            profile.get(
                "preference_tags"
            ),
            max_items=8
        ),

        "ranking_weights": (
            normalize_ranking_weights(
                profile.get(
                    "ranking_weights"
                )
            )
        ),

        "presentation_strategy": {
            "recommendation_style": (
                strategy.get(
                    "recommendation_style",
                    "simple_direct_recommendation"
                )
            ),

            "copywriting_focus": normalize_list(
                strategy.get(
                    "copywriting_focus"
                ),
                max_items=8
            ),

            "ui_hints": normalize_list(
                strategy.get(
                    "ui_hints"
                ),
                max_items=8
            )
        },

        "profile_confidence": round(
            max(
                0.0,
                min(confidence, 1.0)
            ),
            3
        ),

        "supporting_signals": normalize_list(
            profile.get(
                "supporting_signals"
            ),
            max_items=10
        )
    }


def merge_preference_profiles(
    old_profile,
    new_profile
):
    """
    合併舊偏好與本次分析結果。
    """

    old_profile = normalize_preference_profile(
        old_profile
    )

    new_profile = normalize_preference_profile(
        new_profile
    )

    old_confidence = old_profile[
        "profile_confidence"
    ]

    new_confidence = new_profile[
        "profile_confidence"
    ]

    merged_confidence = (
        old_confidence
        * OLD_PROFILE_WEIGHT
        +
        new_confidence
        * NEW_PROFILE_WEIGHT
    )

    old_strategy = old_profile[
        "presentation_strategy"
    ]

    new_strategy = new_profile[
        "presentation_strategy"
    ]

    return {
        "preference_tags": merge_lists(
            old_profile[
                "preference_tags"
            ],
            new_profile[
                "preference_tags"
            ],
            max_items=8
        ),

        "ranking_weights": (
            merge_ranking_weights(
                old_profile[
                    "ranking_weights"
                ],
                new_profile[
                    "ranking_weights"
                ]
            )
        ),

        "presentation_strategy": {
            # 本次分析結果優先
            "recommendation_style": (
                new_strategy.get(
                    "recommendation_style"
                )
                or old_strategy.get(
                    "recommendation_style"
                )
                or "simple_direct_recommendation"
            ),

            "copywriting_focus": merge_lists(
                old_strategy.get(
                    "copywriting_focus"
                ),
                new_strategy.get(
                    "copywriting_focus"
                ),
                max_items=8
            ),

            "ui_hints": merge_lists(
                old_strategy.get(
                    "ui_hints"
                ),
                new_strategy.get(
                    "ui_hints"
                ),
                max_items=8
            )
        },

        "profile_confidence": round(
            max(
                0.0,
                min(
                    merged_confidence,
                    1.0
                )
            ),
            3
        ),

        "supporting_signals": merge_lists(
            old_profile[
                "supporting_signals"
            ],
            new_profile[
                "supporting_signals"
            ],
            max_items=10
        )
    }


def update_behavior_summary(
    user_id,
    behavior_summary
):
    """
    更新目前的 Behavior Summary。
    """

    summary = model_to_dict(
        behavior_summary
    )

    now = datetime.now(
        timezone.utc
    )

    result = db[
        "behavior_summaries"
    ].update_one(
        {
            "user_id": user_id
        },
        {
            "$set": {
                "user_id": user_id,
                "summary": summary,
                "updated_at": now
            },

            "$setOnInsert": {
                "created_at": now
            }
        },
        upsert=True
    )

    return {
        "matched_count": (
            result.matched_count
        ),
        "modified_count": (
            result.modified_count
        ),
        "upserted_id": (
            str(result.upserted_id)
            if result.upserted_id
            else None
        )
    }


def update_customer_type_profile(
    user_id,
    customer_profile
):
    """
    更新目前的 Customer Type Profile。
    """

    profile = model_to_dict(
        customer_profile
    )

    now = datetime.now(
        timezone.utc
    )

    result = db[
        "customer_type_profiles"
    ].update_one(
        {
            "user_id": user_id
        },
        {
            "$set": {
                "user_id": user_id,

                "primary_type": profile.get(
                    "primary_type"
                ),

                "secondary_type": profile.get(
                    "secondary_type"
                ),

                "scores": profile.get(
                    "scores",
                    {}
                ),

                "confidence": profile.get(
                    "confidence",
                    0
                ),

                "evidence_count": profile.get(
                    "evidence_count",
                    0
                ),

                "supporting_signals": normalize_list(
                    profile.get(
                        "supporting_signals"
                    ),
                    max_items=10
                ),

                "updated_at": now
            },

            "$setOnInsert": {
                "created_at": now
            }
        },
        upsert=True
    )

    return {
        "matched_count": (
            result.matched_count
        ),
        "modified_count": (
            result.modified_count
        ),
        "upserted_id": (
            str(result.upserted_id)
            if result.upserted_id
            else None
        )
    }


def update_preference_profile(
    user_id,
    preference_profile
):
    """
    更新使用者的長期 Preference Profile。

    第一次建立時：
    profile_version 會由 MongoDB 自動建立為 1。

    後續每次更新：
    profile_version 再加 1。
    """

    now = datetime.now(
        timezone.utc
    )

    result = db[
        "user_preference_profiles"
    ].update_one(
        {
            "user_id": user_id
        },
        {
            "$set": {
                "user_id": user_id,
                "profile": preference_profile,
                "updated_at": now
            },

            "$setOnInsert": {
                "created_at": now
            },

            "$inc": {
                "profile_version": 1
            }
        },
        upsert=True
    )

    return {
        "matched_count": (
            result.matched_count
        ),
        "modified_count": (
            result.modified_count
        ),
        "upserted_id": (
            str(result.upserted_id)
            if result.upserted_id
            else None
        )
    }


def update_user_profile(
    user_id,
    behavior_summary,
    customer_profile,
    preference_profile
):
    """
    儲存 User Analysis Agent 的完整分析結果。

    Behavior Summary：
    由目前事件重新統計，因此直接更新。

    Customer Type Profile：
    由最新 Behavior Summary 重新計算，因此直接更新。

    Preference Profile：
    屬於長期偏好，因此與舊資料合併。
    """

    if not user_id:
        raise ValueError(
            "user_id 不可為空"
        )

    if behavior_summary is None:
        raise ValueError(
            "behavior_summary 不可為 None"
        )

    if customer_profile is None:
        raise ValueError(
            "customer_profile 不可為 None"
        )

    if preference_profile is None:
        raise ValueError(
            "preference_profile 不可為 None"
        )

    new_profile = normalize_preference_profile(
        preference_profile
    )

    old_document = db[
        "user_preference_profiles"
    ].find_one(
        {
            "user_id": user_id
        }
    )

    if (
        old_document
        and old_document.get("profile")
    ):

        final_profile = (
            merge_preference_profiles(
                old_document["profile"],
                new_profile
            )
        )

    else:

        final_profile = new_profile

    behavior_update_result = (
        update_behavior_summary(
            user_id,
            behavior_summary
        )
    )

    customer_update_result = (
        update_customer_type_profile(
            user_id,
            customer_profile
        )
    )

    preference_update_result = (
        update_preference_profile(
            user_id,
            final_profile
        )
    )

    return {
        "ok": True,
        "user_id": user_id,

        "updated_profile": (
            final_profile
        ),

        "database_results": {
            "behavior_summary": (
                behavior_update_result
            ),

            "customer_type_profile": (
                customer_update_result
            ),

            "preference_profile": (
                preference_update_result
            )
        }
    }