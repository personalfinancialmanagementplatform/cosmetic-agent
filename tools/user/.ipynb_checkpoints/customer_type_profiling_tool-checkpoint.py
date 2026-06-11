from schemas.user_analysis import CustomerTypeProfile


def clamp_score(score):

    """
    確保所有分數都在 0~1
    """

    return round(
        max(0.0, min(score, 1.0)),
        3
    )


def calculate_confidence(
    sorted_scores,
    total_behavior_signals
):

    """
    confidence 不代表「分數高低」

    而代表：
    1. 行為資料是否足夠
    2. 第一名與第二名差距是否明顯
    """

    primary_score = sorted_scores[0][1]

    secondary_score = sorted_scores[1][1]

    # -------------------------
    # Top gap
    # -------------------------

    gap = primary_score - secondary_score

    # gap 越大 confidence 越高
    gap_score = min(gap * 2, 1.0)

    # -------------------------
    # Event richness
    # -------------------------

    richness_score = min(
        total_behavior_signals / 10,
        1.0
    )

    confidence = (
        gap_score * 0.6 +
        richness_score * 0.4
    )

    return round(confidence, 3)


def calculate_customer_scores(summary):

    scores = {}

    # =====================================
    # Hesitant Decision Maker
    # =====================================

    hesitant_score = (

        summary.compare_ratio * 0.35 +

        summary.avg_decision_days * 0.30 +

        summary.repeated_view_ratio * 0.20 +

        summary.review_section_click_rate * 0.15
    )

    scores["hesitant_decision_maker"] = (
        clamp_score(hesitant_score)
    )

    # =====================================
    # Ingredient Researcher
    # =====================================

    ingredient_score = (

        summary.ingredient_section_click_rate * 0.75 +

        len(summary.avoid_ingredients) * 0.05
    )

    scores["ingredient_researcher"] = (
        clamp_score(ingredient_score)
    )

    # =====================================
    # Price Sensitive
    # =====================================

    price_sensitive_score = (

        summary.discount_click_rate * 0.8 +

        0.2
    )

    scores["price_sensitive"] = (
        clamp_score(price_sensitive_score)
    )

    # =====================================
    # Review Dependent
    # =====================================

    review_score = (

        summary.review_section_click_rate * 0.85 +

        summary.compare_ratio * 0.15
    )

    scores["review_dependent"] = (
        clamp_score(review_score)
    )

    # =====================================
    # Brand Oriented
    # =====================================

    brand_score = (

        summary.brand_click_rate * 0.8 +

        (1 - summary.new_product_view_rate) * 0.2
    )

    scores["brand_oriented"] = (
        clamp_score(brand_score)
    )

    # =====================================
    # Explorer
    # =====================================

    explorer_score = (

        summary.new_product_view_rate * 0.7 +

        (1 - summary.brand_click_rate) * 0.3
    )

    scores["explorer"] = (
        clamp_score(explorer_score)
    )

    # =====================================
    # Function Oriented
    # =====================================

    function_score = (

        min(
            len(summary.preferred_effects),
            2
        ) * 0.08 +
    
        summary.ingredient_section_click_rate * 0.5 +
    
        (1 - summary.brand_click_rate) * 0.2
    )

    scores["function_oriented"] = (
        clamp_score(function_score)
    )
    
    # =====================================
    # Impulse Buyer
    # =====================================

    if summary.purchase_count == 0:

        impulse_score = 0.0

    else:

        impulse_score = (
    
            (1 - summary.avg_decision_days) * 0.6 +
    
            (1 - summary.compare_ratio) * 0.25 +
    
            (1 - summary.repeated_view_ratio) * 0.15
        )

    scores["impulse_buyer"] = (
        clamp_score(impulse_score)
    )

    return scores

def profile_customer_type(summary):

    scores = calculate_customer_scores(summary)

    # =====================================
    # Sort Scores
    # =====================================

    sorted_scores = sorted(
        scores.items(),
        key=lambda x: x[1],
        reverse=True
    )

    primary = sorted_scores[0]

    secondary = sorted_scores[1]

    # =====================================
    # Behavior richness
    # =====================================

    total_behavior_signals = (

        summary.compare_ratio +

        summary.discount_click_rate +

        summary.review_section_click_rate +

        summary.ingredient_section_click_rate +

        summary.brand_click_rate +

        summary.new_product_view_rate +

        summary.repeated_view_ratio
    )

    confidence = calculate_confidence(
        sorted_scores,
        total_behavior_signals
    )

    return CustomerTypeProfile(

        primary_type=primary[0],

        secondary_type=secondary[0],

        scores=scores,

        confidence=confidence
    )