from datetime import datetime, timezone
from models.taide_client import TaideClient

from database.cosmetic_db_router import db_router as db
from agents.skin_tracking.tracking_agent import tracking_agent


def seed_test_data():
    """
    建立測試資料
    orders 會進 business_db
    product_usage_sessions 會進 memory_db
    """

    db["users"].update_one(
        {
            "user_id": "user_001"
        },
        {
            "$set": {
                "user_id": "user_001",
                "display_name": "測試使用者",
                "status": "active",
                "created_at": datetime.now(timezone.utc),
                "updated_at": datetime.now(timezone.utc)
            }
        },
        upsert=True
    )

    db["product_usage_sessions"].update_one(
        {
            "user_id": "user_001",
            "product_id": "product_001"
        },
        {
            "$set": {
                "user_id": "user_001",
                "product_id": "product_001",
                "product_name": "測試保濕精華",
                "start_date": datetime.now(timezone.utc),
                "status": "active",
                "updated_at": datetime.now(timezone.utc)
            }
        },
        upsert=True
    )

    db["orders"].update_one(
        {
            "order_id": "order_001"
        },
        {
            "$set": {
                "order_id": "order_001",
                "user_id": "user_001",
                "product_ids": ["product_001"],
                "total_amount": 580,
                "created_at": datetime.now(timezone.utc),
                "status": "paid"
            }
        },
        upsert=True
    )

    print("✅ seed test data completed")


def test_record_skin():
    print("\n" + "=" * 60)
    print("TEST: record_skin")
    print("=" * 60)

    state = {
        "intent": "record_skin",
        "user_id": "user_001",
        "face_map_input": {
            "user_id": "user_001",
            "face_area": "left_cheek",
            "condition": "dryness",
            "severity": 3,
            "note": "今天左臉頰有點乾",
            "linked_product_id": "product_001"
        }
    }

    result = tracking_agent(db, state)
    print(result)


def test_take_quiz():
    print("\n" + "=" * 60)
    print("TEST: take_quiz")
    print("=" * 60)

    state = {
        "intent": "take_quiz",
        "user_id": "user_001",
        "quiz_answers": [
            {
                "question_id": "q1",
                "answer_key": "review"
            },
            {
                "question_id": "q2",
                "answer_key": "price"
            }
        ],
        "behavior_signals": {
            "comparison_count": 4,
            "review_click_count": 6,
            "price_filter_used": True
        },
        "interaction_signals": {
            "preferred_texture": [
                "lightweight",
                "non_sticky"
            ],
            "price_range": [0, 500],
            "avoid_keywords": [
                "fragrance"
            ],
            "favorite_categories": [
                "serum"
            ]
        }
    }

    result = tracking_agent(db, state)
    print(result)


def test_export_user_context():
    print("\n" + "=" * 60)
    print("TEST: export_user_context")
    print("=" * 60)

    state = {
        "intent": "export_user_context",
        "user_id": "user_001",
        "purpose": "product_recommendation",
        "period_days": 30
    }

    result = tracking_agent(db, state)
    print(result)


def check_documents_count():
    print("\n" + "=" * 60)
    print("CHECK: MongoDB documents count")
    print("=" * 60)

    collections = [
        "users",
        "orders",
        "skin_logs",
        "product_usage_sessions",
        "customer_profiles",
        "user_preferences",
        "user_skin_profiles",
        "user_context_snapshots"
    ]

    for collection_name in collections:
        count = db[collection_name].count_documents({
            "user_id": "user_001"
        })

        print(f"{collection_name}: {count}")


if __name__ == "__main__":
    print("🚀 Start Tracking Agent Test")
    print("✅ Architecture: business_db + knowledge_db + domain_db + memory_db")

    seed_test_data()

    test_record_skin()

    test_take_quiz()

    test_export_user_context()

    check_documents_count()

    print("\n✅ All tracking tests completed")