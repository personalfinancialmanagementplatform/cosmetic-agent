from database.cosmetic_db_router import db_router as db

from tools.user.recommendation_feedback_tool import (
    log_recommendation_feedback
)


def main():

    user_id = "test_user_001"

    db["recommendation_feedback"].delete_many(
        {"user_id": user_id}
    )

    db["user_behavior_events"].delete_many(
        {
            "user_id": user_id,
            "event_source": "recommendation_feedback"
        }
    )

    print("建立 recommendation feedback...")

    result = log_recommendation_feedback(
        user_id=user_id,
        feedback={
            "recommendation_id": "rec_001",
            "product_id": "product_001",
            "feedback_type": "purchase",
            "customer_type_snapshot": "function_oriented",
            "preference_tags_snapshot": [
                "price_sensitive",
                "ingredient_safety_focused"
            ],
            "ranking_weights_snapshot": {
                "safety_score": 0.1,
                "price_value_score": 0.4,
                "review_score": 0.3,
                "ingredient_match_score": 0.1,
                "brand_score": 0.1
            }
        }
    )

    print(result)

    print("檢查 recommendation_feedback:")
    print(
        db["recommendation_feedback"].find_one(
            {"user_id": user_id}
        )
    )

    print("檢查是否回流到 user_behavior_events:")
    print(
        db["user_behavior_events"].find_one(
            {
                "user_id": user_id,
                "event_source": "recommendation_feedback"
            }
        )
    )


if __name__ == "__main__":
    main()