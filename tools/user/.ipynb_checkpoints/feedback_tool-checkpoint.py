from datetime import datetime

from database.cosmetic_db_router import db_router as db


VALID_FEEDBACK_TYPES = [

    "click",

    "save",

    "purchase",

    "ignore",

    "dislike",

    "compare_click",

    "review_click",

    "ingredient_click",

    "discount_click"
]


def build_behavior_event_from_feedback(
    user_id,
    feedback
):

    """
    recommendation feedback
    → behavior event

    讓 feedback 可以回流到：
    Behavior Analysis Tool
    """

    feedback_type = feedback.get(
        "feedback_type"
    )

    event = {

        "user_id": user_id,

        "event_source": "recommendation_feedback",

        "event_type": "recommendation_feedback",

        "product_id": feedback.get(
            "product_id"
        ),

        "recommendation_id": feedback.get(
            "recommendation_id"
        ),

        "created_at": datetime.utcnow(),

        # default flags
        "clicked_review": False,
        "clicked_discount": False,
        "clicked_ingredient": False,
        "clicked_brand": False
    }

    # =====================================
    # Convert feedback to behavior signals
    # =====================================

    if feedback_type == "compare_click":

        event["event_type"] = "compare"

    if feedback_type == "review_click":

        event["clicked_review"] = True

    if feedback_type == "ingredient_click":

        event["clicked_ingredient"] = True

    if feedback_type == "discount_click":

        event["clicked_discount"] = True

    if feedback_type == "purchase":

        event["event_type"] = "purchase"

    if feedback_type == "save":

        event["event_type"] = "save_product"

    return event


def validate_feedback(feedback):

    """
    確保 feedback 格式正確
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
            f"不支援的 feedback_type: {feedback_type}"
        )

    return True


def log_recommendation_feedback(
    user_id,
    feedback
):

    # =====================================
    # Validate
    # =====================================

    validate_feedback(feedback)

    # =====================================
    # Build feedback doc
    # =====================================

    feedback_doc = {

        "user_id": user_id,

        "recommendation_id": feedback.get(
            "recommendation_id"
        ),

        "product_id": feedback.get(
            "product_id"
        ),

        "feedback_type": feedback.get(
            "feedback_type"
        ),

        "customer_type_snapshot": feedback.get(
            "customer_type_snapshot"
        ),

        "preference_tags_snapshot": feedback.get(
            "preference_tags_snapshot",
            []
        ),

        "ranking_weights_snapshot": feedback.get(
            "ranking_weights_snapshot",
            {}
        ),

        "created_at": datetime.utcnow()
    }

    # =====================================
    # Save recommendation feedback
    # =====================================

    result = db[
        "recommendation_feedback"
    ].insert_one(
        feedback_doc
    )

    # =====================================
    # Convert feedback → behavior event
    # =====================================

    behavior_event = (
        build_behavior_event_from_feedback(
            user_id,
            feedback
        )
    )

    db[
        "user_behavior_events"
    ].insert_one(
        behavior_event
    )

    return {

        "ok": True,

        "feedback_id": str(
            result.inserted_id
        ),

        "behavior_event_created": True
    }