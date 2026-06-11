from collections import Counter
from datetime import datetime

from schemas.user_analysis import BehaviorSummary


def normalize_days(days, max_days=14):
    """
    將 decision days 正規化到 0~1
    """

    return min(days / max_days, 1.0)


def analyze_behavior(events: list):

    total_events = len(events)

    compare_count = 0

    discount_clicks = 0

    review_clicks = 0

    ingredient_clicks = 0

    brand_clicks = 0

    new_product_views = 0

    prices = []

    preferred_effects = []

    avoid_ingredients = []

    decision_days_list = []

    viewed_products = []

    purchase_events = []

    first_view_times = {}

    # =========================
    # Event Parsing
    # =========================

    for event in events:

        event_type = event.get("event_type")

        product_id = event.get("product_id")

        created_at = event.get("created_at")

        # -------------------------
        # Compare
        # -------------------------

        if event_type == "compare":
            compare_count += 1

        # -------------------------
        # Click behavior
        # -------------------------

        if event.get("clicked_discount"):
            discount_clicks += 1

        if event.get("clicked_review"):
            review_clicks += 1

        if event.get("clicked_ingredient"):
            ingredient_clicks += 1

        if event.get("clicked_brand"):
            brand_clicks += 1

        # -------------------------
        # New product exploration
        # -------------------------

        if event.get("is_new_product"):
            new_product_views += 1

        # -------------------------
        # Price
        # -------------------------

        if event.get("price") is not None:
            prices.append(event["price"])

        # -------------------------
        # Effects
        # -------------------------

        preferred_effects.extend(
            event.get("effects", [])
        )

        # -------------------------
        # Avoid ingredients
        # -------------------------

        avoid_ingredients.extend(
            event.get("avoid_ingredients", [])
        )

        # -------------------------
        # Product views
        # -------------------------

        if product_id:
            viewed_products.append(product_id)

        # -------------------------
        # First view tracking
        # -------------------------

        if (
            event_type == "view_product"
            and product_id
            and created_at
        ):

            if product_id not in first_view_times:
                first_view_times[product_id] = created_at

        # -------------------------
        # Purchase tracking
        # -------------------------

        if (
            event_type == "purchase"
            and product_id
            and created_at
        ):

            purchase_events.append(event)

        # quiz 
        if event["event_type"] == "quiz_completed":

            metadata = event.get("metadata", {})
        
            quiz_scores = metadata.get(
                "quiz_scores",
                {}
            )
        
            if quiz_scores.get(
                "review_dependent",
                0
            ) > 0:
        
                review_clicks += 1
        
            if quiz_scores.get(
                "ingredient_researcher",
                0
            ) > 0:
        
                ingredient_clicks += 1
        
            if quiz_scores.get(
                "price_sensitive",
                0
            ) > 0:
        
                discount_clicks += 1

    # =====================================
    # Avg decision days
    # =====================================

    for purchase in purchase_events:

        product_id = purchase["product_id"]

        purchase_time = purchase["created_at"]

        first_view_time = first_view_times.get(product_id)

        if first_view_time:

            diff_days = (
                purchase_time - first_view_time
            ).days

            decision_days_list.append(
                max(diff_days, 0)
            )

    avg_decision_days_raw = (
        sum(decision_days_list) / len(decision_days_list)
        if decision_days_list
        else 0
    )

    avg_decision_days = normalize_days(
        avg_decision_days_raw
    )

    # =====================================
    # Repeated product viewing
    # =====================================

    repeated_view_count = 0

    product_counter = Counter(viewed_products)

    for count in product_counter.values():

        if count >= 2:
            repeated_view_count += 1

    repeated_view_ratio = (
        repeated_view_count /
        max(len(product_counter), 1)
    )

    # =====================================
    # Preferred price range
    # =====================================

    preferred_price_range = {
        "min": min(prices) if prices else 0,

        "max": max(prices) if prices else 0,

        "avg": (
            sum(prices) / len(prices)
            if prices else 0
        )
    }

    # =====================================
    # Build Summary
    # =====================================

    summary = BehaviorSummary(

        compare_ratio=(
            compare_count /
            max(total_events, 1)
        ),

        avg_decision_days=avg_decision_days,

        purchase_count=len(purchase_events),
        
        repeated_view_ratio=repeated_view_ratio,

        discount_click_rate=(
            discount_clicks /
            max(total_events, 1)
        ),

        review_section_click_rate=(
            review_clicks /
            max(total_events, 1)
        ),

        ingredient_section_click_rate=(
            ingredient_clicks /
            max(total_events, 1)
        ),

        brand_click_rate=(
            brand_clicks /
            max(total_events, 1)
        ),

        new_product_view_rate=(
            new_product_views /
            max(total_events, 1)
        ),

        preferred_price_range=preferred_price_range,

        preferred_effects=list(
            set(preferred_effects)
        ),

        avoid_ingredients=list(
            set(avoid_ingredients)
        )
    )

    return summary