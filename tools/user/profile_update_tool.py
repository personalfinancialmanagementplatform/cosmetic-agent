from datetime import datetime

from database.cosmetic_db_router import db_router as db


def weighted_merge(old_value, new_value):

    """
    舊資料 70%
    新資料 30%
    """

    return (
        old_value * 0.7 +
        new_value * 0.3
    )


def merge_ranking_weights(
    old_weights,
    new_weights
):

    merged = {}

    all_keys = set(
        old_weights.keys()
    ) | set(
        new_weights.keys()
    )

    for key in all_keys:

        old_value = old_weights.get(
            key,
            0.0
        )

        new_value = new_weights.get(
            key,
            0.0
        )

        merged[key] = round(
            weighted_merge(
                old_value,
                new_value
            ),
            3
        )

    return merged


def merge_tags(
    old_tags,
    new_tags
):

    """
    合併 tags 並去重複
    """

    return list(
        set(old_tags + new_tags)
    )


def merge_presentation_strategy(
    old_strategy,
    new_strategy
):

    merged = {}

    # =====================================
    # recommendation_style
    # =====================================

    merged["recommendation_style"] = (
        new_strategy.get(
            "recommendation_style"
        )
        or
        old_strategy.get(
            "recommendation_style",
            "simple_direct_recommendation"
        )
    )

    # =====================================
    # copywriting_focus
    # =====================================

    old_copy = old_strategy.get(
        "copywriting_focus",
        []
    )

    new_copy = new_strategy.get(
        "copywriting_focus",
        []
    )

    merged["copywriting_focus"] = list(
        set(old_copy + new_copy)
    )

    # =====================================
    # ui_hints
    # =====================================

    old_ui = old_strategy.get(
        "ui_hints",
        []
    )

    new_ui = new_strategy.get(
        "ui_hints",
        []
    )

    merged["ui_hints"] = list(
        set(old_ui + new_ui)
    )

    return merged


def merge_preference_profile(
    old_profile,
    new_profile
):

    # =====================================
    # Tags
    # =====================================

    old_tags = old_profile.get(
        "preference_tags",
        []
    )

    new_tags = new_profile.get(
        "preference_tags",
        []
    )

    merged_tags = merge_tags(
        old_tags,
        new_tags
    )

    # =====================================
    # Ranking Weights
    # =====================================

    old_weights = old_profile.get(
        "ranking_weights",
        {}
    )

    new_weights = new_profile.get(
        "ranking_weights",
        {}
    )

    merged_weights = merge_ranking_weights(
        old_weights,
        new_weights
    )

    # =====================================
    # Presentation Strategy
    # =====================================

    old_strategy = old_profile.get(
        "presentation_strategy",
        {}
    )

    new_strategy = new_profile.get(
        "presentation_strategy",
        {}
    )

    merged_strategy = merge_presentation_strategy(
        old_strategy,
        new_strategy
    )

    return {

        "preference_tags": merged_tags,

        "ranking_weights": merged_weights,

        "presentation_strategy": merged_strategy
    }


def update_customer_type_profile(
    user_id,
    customer_profile
):

    db["customer_type_profiles"].update_one(
        {
            "user_id": user_id
        },
        {
            "$set": {

                "user_id": user_id,

                "primary_type": customer_profile.primary_type,

                "secondary_type": customer_profile.secondary_type,

                "scores": customer_profile.scores,

                "confidence": customer_profile.confidence,

                "updated_at": datetime.utcnow()
            }
        },
        upsert=True
    )


def update_preference_profile(
    user_id,
    merged_profile
):

    db["user_preference_profiles"].update_one(
        {
            "user_id": user_id
        },
        {
            "$set": {

                "user_id": user_id,

                "profile": merged_profile,

                "updated_at": datetime.utcnow()
            }
        },
        upsert=True
    )


def update_behavior_summary(
    user_id,
    behavior_summary
):

    db["behavior_summaries"].update_one(
        {
            "user_id": user_id
        },
        {
            "$set": {

                "user_id": user_id,

                "summary": behavior_summary.dict(),

                "updated_at": datetime.utcnow()
            }
        },
        upsert=True
    )


def update_user_profile(
    user_id,
    behavior_summary,
    customer_profile,
    preference_profile
):

    # =====================================
    # Get old preference profile
    # =====================================

    old_preference_doc = (
        db["user_preference_profiles"]
        .find_one({
            "user_id": user_id
        })
    )

    old_profile = {}

    if old_preference_doc:

        old_profile = old_preference_doc.get(
            "profile",
            {}
        )

    # =====================================
    # Merge old/new profile
    # =====================================

    if old_preference_doc:
        merged_profile = merge_preference_profile(
            old_profile,
            preference_profile
        )
    else:
        merged_profile = preference_profile

    # =====================================
    # Update behavior summary
    # =====================================

    update_behavior_summary(
        user_id,
        behavior_summary
    )

    # =====================================
    # Update customer type profile
    # =====================================

    update_customer_type_profile(
        user_id,
        customer_profile
    )

    # =====================================
    # Update preference profile
    # =====================================

    update_preference_profile(
        user_id,
        merged_profile
    )

    return {
        "ok": True,

        "updated_profile": merged_profile
    }