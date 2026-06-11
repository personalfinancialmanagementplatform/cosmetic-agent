from datetime import datetime, timezone
from schemas.tracking_schema import PreferenceProfilingInput


CUSTOMER_TYPE_TO_TAGS = {
    "hesitant_decision_maker": [
        "needs_comparison",
        "trust_reviews",
        "low_risk_choice"
    ],
    "brand_oriented": [
        "brand_story_sensitive",
        "popular_brand_preferred"
    ],
    "ingredient_researcher": [
        "ingredient_detail_needed",
        "knowledge_source_needed"
    ],
    "price_sensitive": [
        "discount_sensitive",
        "cp_value_focused"
    ],
    "review_dependent": [
        "review_count_sensitive",
        "social_proof_needed"
    ],
    "impulsive_buyer": [
        "limited_time_sensitive",
        "simple_cta_preferred"
    ],
    "practical_efficiency": [
        "short_recommendation_preferred",
        "routine_solution_focused"
    ],
    "new_product_explorer": [
        "new_arrival_sensitive",
        "trend_sensitive"
    ],
    "packaging_oriented": [
        "visual_design_sensitive",
        "giftable_preferred"
    ]
}


def preference_profiling_tool(db, data: PreferenceProfilingInput) -> dict:
    """
    將 customer type 與互動訊號轉成 Product Analysis Agent 可使用的 preference tags。
    這些 tags 用來調整推薦排序與文案，不直接判斷商品適配。
    """

    tags = set(CUSTOMER_TYPE_TO_TAGS.get(data.customer_type, []))
    signals = data.interaction_signals

    preferred_texture = signals.get("preferred_texture", [])

    if "lightweight" in preferred_texture:
        tags.add("lightweight_texture")

    if "non_sticky" in preferred_texture:
        tags.add("non_sticky_texture")

    price_range = signals.get("price_range")

    if price_range:
        low, high = price_range

        if high <= 500:
            tags.add("budget_friendly")
        elif high <= 1000:
            tags.add("mid_price_range")
        else:
            tags.add("premium_price_range")

    avoid_keywords = signals.get("avoid_keywords", [])

    if "fragrance" in avoid_keywords:
        tags.add("avoid_fragrance")

    favorite_categories = signals.get("favorite_categories", [])

    for category in favorite_categories:
        tags.add(f"favorite_category_{category}")

    ranking_hints = build_ranking_hints(tags)

    result = {
        "ok": True,
        "preference_tags": sorted(tags),
        "ranking_hints": ranking_hints
    }

    db["user_preferences"].update_one(
        {"user_id": data.user_id},
        {
            "$set": {
                "user_id": data.user_id,
                "customer_type": data.customer_type,
                "preference_tags": result["preference_tags"],
                "ranking_hints": ranking_hints,
                "interaction_signals": signals,
                "updated_at": datetime.now(timezone.utc)
            }
        },
        upsert=True
    )

    return result


def build_ranking_hints(tags: set[str]) -> dict:
    return {
        "boost_review_count": bool(
            {"trust_reviews", "review_count_sensitive"} & tags
        ),
        "boost_discount": bool(
            {"discount_sensitive", "cp_value_focused"} & tags
        ),
        "boost_brand_story": bool(
            {"brand_story_sensitive"} & tags
        ),
        "boost_ingredient_explanation": bool(
            {"ingredient_detail_needed", "knowledge_source_needed"} & tags
        ),
        "need_comparison_table": bool(
            {"needs_comparison"} & tags
        ),
        "prefer_short_copy": bool(
            {"short_recommendation_preferred"} & tags
        ),
        "boost_new_arrivals": bool(
            {"new_arrival_sensitive", "trend_sensitive"} & tags
        ),
        "boost_visual_packaging": bool(
            {"visual_design_sensitive", "giftable_preferred"} & tags
        )
    }s