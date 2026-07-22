from datetime import datetime

from database.cosmetic_db_router import db_router as db

from tools.user.behavior_event_tool import record_behavior_event
from tools.user.behavior_analysis_tool import analyze_behavior
from tools.user.customer_type_profiling_tool import profile_customer_type
from tools.user.preference_profiling_tool import generate_preference_profile
from tools.user.profile_update_tool import update_user_profile
from tools.user.quiz_analysis_tool import record_quiz_result


def print_header(title):
    print("\n" + "=" * 60)
    print(f"📌 {title}")
    print("=" * 60)


def print_step(step_name, status="✓"):
    print(f"{status} {step_name}")


def print_key_value(key, value):
    print(f"{key:<28} {value}")


def print_list(title, values):
    print(f"\n{title}")

    if not values:
        print("  - 無")
        return

    for value in values:
        print(f"  - {value}")


def print_scores(scores):
    print("\nCustomer Type Scores")

    sorted_scores = sorted(
        scores.items(),
        key=lambda item: item[1],
        reverse=True
    )

    for key, value in sorted_scores:
        print(f"  {key:<30} {value:.3f}")


def print_ranking_weights(weights):
    print("\nRanking Weights")

    for key, value in weights.items():
        print(f"  {key:<30} {value:.3f}")


def format_datetime(value):
    if isinstance(value, datetime):
        return value.isoformat()

    return value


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
    collections = [
        "user_behavior_events",
        "behavior_summaries",
        "customer_type_profiles",
        "user_preference_profiles",
        "recommendation_feedback"
    ]

    for collection in collections:
        db[collection].delete_many(
            {
                "user_id": user_id
            }
        )


def print_quiz_result(quiz_result):
    print_header("Quiz Result")

    print_key_value("Status", "Success" if quiz_result.get("ok") else "Failed")
    print_key_value("Primary Type", quiz_result.get("primary_type"))
    print_key_value("Secondary Type", quiz_result.get("secondary_type"))

    print_scores(
        quiz_result.get("scores", {})
    )


def print_behavior_summary(summary):
    print_header("Behavior Summary")

    print_key_value("compare_ratio", f"{summary.compare_ratio:.3f}")
    print_key_value("avg_decision_days", f"{summary.avg_decision_days:.3f}")
    print_key_value("purchase_count", summary.purchase_count)
    print_key_value("repeated_view_ratio", f"{summary.repeated_view_ratio:.3f}")

    print_key_value("discount_click_rate", f"{summary.discount_click_rate:.3f}")
    print_key_value("review_click_rate", f"{summary.review_section_click_rate:.3f}")
    print_key_value("ingredient_click_rate", f"{summary.ingredient_section_click_rate:.3f}")
    print_key_value("brand_click_rate", f"{summary.brand_click_rate:.3f}")
    print_key_value("new_product_view_rate", f"{summary.new_product_view_rate:.3f}")

    price_range = summary.preferred_price_range

    print("\nPreferred Price Range")
    print_key_value("min", price_range.get("min"))
    print_key_value("max", price_range.get("max"))
    print_key_value("avg", price_range.get("avg"))

    print_list(
        "Preferred Effects",
        summary.preferred_effects
    )

    print_list(
        "Avoid Ingredients",
        summary.avoid_ingredients
    )


def print_customer_profile(profile):
    print_header("Customer Type Profile")

    print_key_value("Primary Type", profile.primary_type)
    print_key_value("Secondary Type", profile.secondary_type)
    print_key_value("Confidence", f"{profile.confidence:.3f}")

    print_scores(profile.scores)


def print_preference_profile(profile):
    print_header("Preference Profile")

    print_list(
        "Preference Tags",
        profile.get("preference_tags", [])
    )

    print_ranking_weights(
        profile.get("ranking_weights", {})
    )

    strategy = profile.get(
        "presentation_strategy",
        {}
    )

    print("\nPresentation Strategy")
    print_key_value(
        "Recommendation Style",
        strategy.get("recommendation_style")
    )

    print_list(
        "Copywriting Focus",
        strategy.get("copywriting_focus", [])
    )

    print_list(
        "UI Hints",
        strategy.get("ui_hints", [])
    )


def print_profile_update_result(result):
    print_header("Profile Update Result")

    print_key_value("Status", "Success" if result.get("ok") else "Failed")

    updated_profile = result.get(
        "updated_profile",
        {}
    )

    print_preference_profile(updated_profile)


def print_db_status(user_id):
    print_header("MongoDB Verification")

    behavior_doc = db["behavior_summaries"].find_one(
        {
            "user_id": user_id
        }
    )

    customer_doc = db["customer_type_profiles"].find_one(
        {
            "user_id": user_id
        }
    )

    preference_doc = db["user_preference_profiles"].find_one(
        {
            "user_id": user_id
        }
    )

    quiz_doc = db["user_behavior_events"].find_one(
        {
            "user_id": user_id,
            "event_type": "quiz_completed"
        }
    )

    print_key_value(
        "behavior_summaries",
        "✓ Stored" if behavior_doc else "✗ Missing"
    )

    print_key_value(
        "customer_type_profiles",
        "✓ Stored" if customer_doc else "✗ Missing"
    )

    print_key_value(
        "user_preference_profiles",
        "✓ Stored" if preference_doc else "✗ Missing"
    )

    print_key_value(
        "quiz_completed event",
        "✓ Stored" if quiz_doc else "✗ Missing"
    )

    if behavior_doc:
        print("\nBehavior Summary DB Snapshot")
        print_key_value("user_id", behavior_doc.get("user_id"))
        print_key_value(
            "updated_at",
            format_datetime(behavior_doc.get("updated_at"))
        )

    if customer_doc:
        print("\nCustomer Type DB Snapshot")
        print_key_value("user_id", customer_doc.get("user_id"))
        print_key_value("primary_type", customer_doc.get("primary_type"))
        print_key_value("secondary_type", customer_doc.get("secondary_type"))
        print_key_value("confidence", customer_doc.get("confidence"))
        print_key_value(
            "updated_at",
            format_datetime(customer_doc.get("updated_at"))
        )

    if preference_doc:
        print("\nPreference Profile DB Snapshot")
        print_key_value("user_id", preference_doc.get("user_id"))
        print_key_value(
            "updated_at",
            format_datetime(preference_doc.get("updated_at"))
        )

    if quiz_doc:
        metadata = quiz_doc.get(
            "metadata",
            {}
        )

        print("\nQuiz Event DB Snapshot")
        print_key_value("user_id", quiz_doc.get("user_id"))
        print_key_value("event_type", quiz_doc.get("event_type"))
        print_key_value("quiz_primary_type", metadata.get("quiz_primary_type"))
        print_key_value("quiz_secondary_type", metadata.get("quiz_secondary_type"))


def main():
    user_id = "test_user_001"

    print("\n🚀 User Analysis Agent Test")

    print("\n────────────────────────────────────────")
    print_step("Clean old test data")
    clean_test_data(user_id)

    print_step("Generate behavior events")
    seed_behavior_events(user_id)

    print_step("Generate quiz result")
    quiz_result = seed_quiz_result(user_id)

    print_step("Load user behavior events")
    events = load_user_events(user_id)
    print_key_value("Loaded Events", len(events))

    print_quiz_result(quiz_result)

    print("\n────────────────────────────────────────")
    print_step("Run Behavior Analysis Tool")
    behavior_summary = analyze_behavior(events)
    print_behavior_summary(behavior_summary)

    print("\n────────────────────────────────────────")
    print_step("Run Customer Type Profiling Tool")
    customer_profile = profile_customer_type(
        behavior_summary
    )
    print_customer_profile(customer_profile)

    print("\n────────────────────────────────────────")
    print_step("Run Preference Profiling Tool")
    preference_profile = generate_preference_profile(
        behavior_summary,
        customer_profile
    )
    print_preference_profile(preference_profile)

    print("\n────────────────────────────────────────")
    print_step("Run Profile Update Tool")
    result = update_user_profile(
        user_id,
        behavior_summary,
        customer_profile,
        preference_profile
    )
    print_profile_update_result(result)

    print_db_status(user_id)

    print("\n✅ User Analysis Agent Test Passed")


if __name__ == "__main__":
    main()