from database.cosmetic_db_router import db_router as db

from tools.user.behavior_event_tool import record_behavior_event
from tools.user.behavior_analysis_tool import analyze_behavior
from tools.user.customer_type_profiling_tool import profile_customer_type
from tools.user.preference_profiling_tool import generate_preference_profile
from tools.user.profile_update_tool import update_user_profile
from tools.user.quiz_analysis_tool import record_quiz_result


def seed_behavior_events(user_id):

    test_events = [
        {
            "event_type": "view_product",
            "product_id": "product_001",
            "product_name": "保濕精華",
            "brand": "品牌A",
            "price": 550,
            "effects": ["保濕"],
            "avoid_ingredients": ["fragrance"],
            "clicked_ingredient": True,
            "clicked_review": True
        },
        {
            "event_type": "compare",
            "product_id": "product_001",
            "product_name": "保濕精華",
            "brand": "品牌A",
            "price": 550,
            "effects": ["保濕"],
            "clicked_review": True
        },
        {
            "event_type": "view_product",
            "product_id": "product_002",
            "product_name": "舒緩乳液",
            "brand": "品牌B",
            "price": 680,
            "effects": ["舒緩", "修復"],
            "clicked_discount": True,
            "clicked_ingredient": True
        },
        {
            "event_type": "compare",
            "product_id": "product_002",
            "product_name": "舒緩乳液",
            "brand": "品牌B",
            "price": 680,
            "effects": ["舒緩", "修復"],
            "clicked_discount": True
        }
    ]

    for event in test_events:
        record_behavior_event(
            user_id,
            event
        )


def seed_quiz_result(user_id):

    quiz_answers = {
        "q1": "q1_photo_review",
        "q2": "q2_review_based",
        "q3": "q3_compare_again"
    }

    return record_quiz_result(
        user_id=user_id,
        selected_answers=quiz_answers
    )


def load_user_events(user_id):

    return list(
        db["user_behavior_events"].find(
            {
                "user_id": user_id
            }
        )
    )


def clean_test_data(user_id):

    db["user_behavior_events"].delete_many(
        {
            "user_id": user_id
        }
    )

    db["behavior_summaries"].delete_many(
        {
            "user_id": user_id
        }
    )

    db["customer_type_profiles"].delete_many(
        {
            "user_id": user_id
        }
    )

    db["user_preference_profiles"].delete_many(
        {
            "user_id": user_id
        }
    )


def print_db_result(user_id):

    print("檢查 DB 結果...")

    print("behavior_summaries:")
    print(
        db["behavior_summaries"].find_one(
            {
                "user_id": user_id
            }
        )
    )

    print("customer_type_profiles:")
    print(
        db["customer_type_profiles"].find_one(
            {
                "user_id": user_id
            }
        )
    )

    print("user_preference_profiles:")
    print(
        db["user_preference_profiles"].find_one(
            {
                "user_id": user_id
            }
        )
    )

    print("quiz_completed event:")
    print(
        db["user_behavior_events"].find_one(
            {
                "user_id": user_id,
                "event_type": "quiz_completed"
            }
        )
    )


def main():

    user_id = "test_user_001"

    clean_test_data(user_id)

    print("建立測試行為資料...")
    seed_behavior_events(user_id)

    print("建立 quiz result...")
    quiz_result = seed_quiz_result(user_id)
    print(quiz_result)

    print("讀取使用者行為資料...")
    events = load_user_events(user_id)
    print(f"共讀取 {len(events)} 筆 events")

    print("分析 behavior summary...")
    behavior_summary = analyze_behavior(events)
    print(behavior_summary)

    print("分析 customer type...")
    customer_profile = profile_customer_type(
        behavior_summary
    )
    print(customer_profile)

    print("產生 preference profile...")
    preference_profile = generate_preference_profile(
        behavior_summary,
        customer_profile
    )
    print(preference_profile)

    print("更新 user profile...")
    result = update_user_profile(
        user_id,
        behavior_summary,
        customer_profile,
        preference_profile
    )
    print(result)

    print_db_result(user_id)


if __name__ == "__main__":
    main()