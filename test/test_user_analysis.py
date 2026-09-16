from datetime import datetime

from database.cosmetic_db_router import db_router as db

from tools.user.behavior_event_tool import (
    record_behavior_event
)

from tools.user.behavior_analysis_tool import (
    analyze_behavior
)

from tools.user.customer_type_profiling_tool import (
    profile_customer_type
)

from tools.user.preference_profiling_tool import (
    generate_preference_profile
)

from tools.user.profile_update_tool import (
    update_user_profile
)

from tools.user.quiz_analysis_tool import (
    record_quiz_result
)


TEST_USER_ID = "test_user_analysis_001"


# =========================================================
# Common Helpers
# =========================================================

def model_to_dict(value):

    if isinstance(value, dict):
        return value

    if hasattr(value, "model_dump"):
        return value.model_dump()

    if hasattr(value, "dict"):
        return value.dict()

    return value


def print_header(title):

    print("\n" + "=" * 60)
    print(title)
    print("=" * 60)


def print_list(title, values):

    print(f"\n{title}")

    if not values:
        print("  無")
        return

    for value in values:
        print(f"  - {value}")


def clean_test_data(user_id):
    """
    每次測試前清除上一輪資料。
    """

    collections = [
        "user_behavior_events",
        "behavior_summaries",
        "customer_type_profiles",
        "user_preference_profiles",
        "recommendation_feedback",
        "user_quiz_results"
    ]

    for collection_name in collections:

        db[collection_name].delete_many(
            {
                "user_id": user_id
            }
        )


def load_user_events(user_id):
    """
    從 MongoDB 取得使用者全部行為事件。
    """

    return list(
        db["user_behavior_events"].find(
            {
                "user_id": user_id
            }
        )
    )


# =========================================================
# Test Data
# =========================================================

def seed_behavior_events(user_id):
    """
    模擬一位會查看成分、評價、比較商品，
    並修改推薦條件的使用者。
    """

    test_events = [
        {
            "event_type": "product_search_requested",
            "event_source": "conversation",
            "signal_type": "explicit",
            "context_scope": "session",
            "target_person": "self",

            "session_id": "test_session_001",
            "message_id": "message_001",

            "category": "精華液",

            "preferred_effects": [
                "保濕",
                "修護"
            ],

            "price_max": 800,

            "skin_concerns": [
                "敏感",
                "乾燥"
            ],

            "source_text": (
                "我想找八百元內，適合敏感肌的"
                "保濕修護精華。"
            )
        },

        {
            "event_type": "ingredient_question_asked",
            "event_source": "conversation",
            "signal_type": "explicit",
            "context_scope": "session",
            "target_person": "self",

            "session_id": "test_session_001",
            "message_id": "message_002",

            "product_ids": [
                "product_001"
            ],

            "source_text": (
                "這款裡面有酒精或香精嗎？"
            )
        },

        {
            "event_type": "review_question_asked",
            "event_source": "conversation",
            "signal_type": "explicit",
            "context_scope": "session",
            "target_person": "self",

            "session_id": "test_session_001",
            "message_id": "message_003",

            "product_ids": [
                "product_001"
            ],

            "source_text": (
                "這款的評價好嗎？"
            )
        },

        {
            "event_type": "product_comparison_requested",
            "event_source": "conversation",
            "signal_type": "explicit",
            "context_scope": "session",
            "target_person": "self",

            "session_id": "test_session_001",
            "message_id": "message_004",

            "product_ids": [
                "product_001",
                "product_002"
            ],

            "source_text": (
                "這兩款哪一個比較適合敏感肌？"
            )
        },

        {
            "event_type": "recommendation_refined",
            "event_source": "conversation",
            "signal_type": "explicit",
            "context_scope": "session",
            "target_person": "self",

            "session_id": "test_session_001",
            "message_id": "message_005",

            "avoid_ingredients": [
                "fragrance"
            ],

            "preferred_effects": [
                "保濕",
                "舒緩"
            ],

            "source_text": (
                "幫我改成沒有香精，而且有舒緩效果的。"
            )
        },

        {
            "event_type": "alternative_requested",
            "event_source": "conversation",
            "signal_type": "explicit",
            "context_scope": "session",
            "target_person": "self",

            "session_id": "test_session_001",
            "message_id": "message_006",

            "source_text": (
                "還有沒有其他類似的選擇？"
            )
        }
    ]

    for event in test_events:

        record_behavior_event(
            user_id=user_id,
            event=event
        )


def seed_quiz_result(user_id):
    """
    模擬完成消費人格 Quiz。
    """

    selected_answers = {
        "q1": "q1_save_for_later",
        "q2": "q2_observe_more_cases",
        "q3": "q3_familiar_routine",
        "q4": "q4_check_expected_timing",
        "q5": "q5_wait_for_clarity"
    }

    return record_quiz_result(
        user_id=user_id,
        selected_answers=selected_answers,
        session_id="quiz_session_001",
        message_id="quiz_message_001"
    )


# =========================================================
# Print Results
# =========================================================

def print_behavior_summary(summary):

    print_header("Behavior Summary")

    print(
        "total_event_count：",
        summary.total_event_count
    )

    print(
        "evidence_event_count：",
        summary.evidence_event_count
    )

    print(
        "explicit_preference_count：",
        summary.explicit_preference_count
    )

    print(
        "comparison_request_rate：",
        summary.comparison_request_rate
    )

    print(
        "ingredient_interest_rate：",
        summary.ingredient_interest_rate
    )

    print(
        "safety_interest_rate：",
        summary.safety_interest_rate
    )

    print(
        "review_interest_rate：",
        summary.review_interest_rate
    )

    print(
        "price_interest_rate：",
        summary.price_interest_rate
    )

    print(
        "effect_interest_rate：",
        summary.effect_interest_rate
    )

    print(
        "recommendation_refinement_rate：",
        summary.recommendation_refinement_rate
    )

    print(
        "alternative_request_rate：",
        summary.alternative_request_rate
    )

    price_range = summary.preferred_price_range

    print("\nPreferred Price Range")
    print("  min：", getattr(price_range, "min", None))
    print("  max：", getattr(price_range, "max", None))
    print("  avg：", getattr(price_range, "avg", None))

    print_list(
        "Preferred Effects",
        summary.preferred_effects
    )

    print_list(
        "Avoid Ingredients",
        summary.avoid_ingredients
    )

    print_list(
        "Skin Concerns",
        summary.frequent_skin_concerns
    )


def print_customer_profile(profile):

    print_header("Customer Type Profile")

    print("Primary Type：", profile.primary_type)
    print("Secondary Type：", profile.secondary_type)
    print("Confidence：", profile.confidence)

    print("\nScores")

    sorted_scores = sorted(
        profile.scores.items(),
        key=lambda item: item[1],
        reverse=True
    )

    for customer_type, score in sorted_scores:
        print(
            f"  {customer_type:<30} {score:.3f}"
        )

    print_list(
        "Supporting Signals",
        profile.supporting_signals
    )


def print_preference_profile(profile):

    profile_dict = model_to_dict(
        profile
    )

    print_header("Preference Profile")

    print(
        "Profile Confidence：",
        profile_dict.get(
            "profile_confidence"
        )
    )

    print_list(
        "Preference Tags",
        profile_dict.get(
            "preference_tags",
            []
        )
    )

    print("\nRanking Weights")

    ranking_weights = profile_dict.get(
        "ranking_weights",
        {}
    )

    for key, value in ranking_weights.items():
        print(
            f"  {key:<30} {value:.3f}"
        )

    print(
        "  total：",
        round(
            sum(ranking_weights.values()),
            4
        )
    )

    strategy = profile_dict.get(
        "presentation_strategy",
        {}
    )

    print(
        "\nRecommendation Style：",
        strategy.get(
            "recommendation_style"
        )
    )


# =========================================================
# MongoDB Verification
# =========================================================

def verify_database(user_id):

    print_header("MongoDB Verification")

    behavior_doc = db[
        "behavior_summaries"
    ].find_one(
        {
            "user_id": user_id
        }
    )

    customer_doc = db[
        "customer_type_profiles"
    ].find_one(
        {
            "user_id": user_id
        }
    )

    preference_doc = db[
        "user_preference_profiles"
    ].find_one(
        {
            "user_id": user_id
        }
    )

    quiz_doc = db[
        "user_quiz_results"
    ].find_one(
        {
            "user_id": user_id
        }
    )

    print(
        "behavior_summaries：",
        "Stored" if behavior_doc else "Missing"
    )

    print(
        "customer_type_profiles：",
        "Stored" if customer_doc else "Missing"
    )

    print(
        "user_preference_profiles：",
        "Stored" if preference_doc else "Missing"
    )

    print(
        "user_quiz_results：",
        "Stored" if quiz_doc else "Missing"
    )

    assert behavior_doc is not None
    assert customer_doc is not None
    assert preference_doc is not None
    assert quiz_doc is not None


# =========================================================
# Main Test
# =========================================================

def main():

    user_id = TEST_USER_ID

    print("\nUser Analysis Agent Test")

    try:
        print("\n1. 清除舊測試資料")
        clean_test_data(
            user_id
        )

        print("2. 建立使用者行為事件")
        seed_behavior_events(
            user_id
        )

        print("3. 建立 Quiz 結果")
        quiz_result = seed_quiz_result(
            user_id
        )

        print(
            "Quiz Primary Type：",
            quiz_result.get("primary_type")
        )

        print(
            "Quiz Secondary Type：",
            quiz_result.get("secondary_type")
        )

        print("4. 載入使用者事件")
        events = load_user_events(
            user_id
        )

        print(
            "Loaded Events：",
            len(events)
        )

        print("5. 執行 Behavior Analysis")
        behavior_summary = analyze_behavior(
            events
        )

        print_behavior_summary(
            behavior_summary
        )

        print("6. 執行 Customer Type Profiling")
        customer_profile = profile_customer_type(
            behavior_summary
        )

        print_customer_profile(
            customer_profile
        )

        print("7. 執行 Preference Profiling")
        preference_profile = (
            generate_preference_profile(
                behavior_summary,
                customer_profile
            )
        )

        print_preference_profile(
            preference_profile
        )

        print("8. 更新 User Profile")
        update_result = update_user_profile(
            user_id=user_id,
            behavior_summary=behavior_summary,
            customer_profile=customer_profile,
            preference_profile=preference_profile
        )

        # 基本功能檢查
        assert len(events) == 7

        assert (
            behavior_summary.evidence_event_count
            > 0
        )

        assert (
            behavior_summary.ingredient_interest_rate
            > 0
        )

        assert (
            behavior_summary.review_interest_rate
            > 0
        )

        assert (
            behavior_summary.comparison_request_rate
            > 0
        )

        assert (
            "fragrance"
            in behavior_summary.avoid_ingredients
        )

        assert (
            customer_profile.primary_type
            != "unknown"
        )

        assert (
            0
            <= customer_profile.confidence
            <= 1
        )

        preference_dict = model_to_dict(
            preference_profile
        )

        ranking_weights = preference_dict[
            "ranking_weights"
        ]

        assert (
            abs(
                sum(ranking_weights.values())
                - 1.0
            )
            < 0.001
        )

        assert update_result.get("ok") is True

        verify_database(
            user_id
        )

        print_header("Test Result")
        print("User Analysis Agent 測試成功")
        print("測試資料 user_id：", user_id)

    except Exception as error:

        print_header("Test Failed")
        print("錯誤類型：", type(error).__name__)
        print("錯誤內容：", str(error))

        raise


if __name__ == "__main__":
    main()
