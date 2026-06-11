from database.cosmetic_db_router import db_router as db


def init_tracking_indexes():
    """
    初始化 Tracking Agent 所需 collections indexes
    依照 cosmetic_ai 架構：
    - users / orders 在 business_db
    - tracking / memory 相關在 memory_db
    """

    db["users"].create_index(
        "user_id",
        unique=True
    )

    db["skin_logs"].create_index([
        ("user_id", 1),
        ("created_at", -1)
    ])

    db["skin_logs"].create_index([
        ("user_id", 1),
        ("linked_product_id", 1)
    ])

    db["product_usage_sessions"].create_index([
        ("user_id", 1),
        ("product_id", 1),
        ("status", 1)
    ])

    db["customer_profiles"].create_index(
        "user_id",
        unique=True
    )

    db["user_skin_profiles"].create_index(
        "user_id",
        unique=True
    )

    db["user_preferences"].create_index(
        "user_id",
        unique=True
    )

    db["orders"].create_index([
        ("user_id", 1),
        ("created_at", -1)
    ])

    db["user_context_snapshots"].create_index([
        ("user_id", 1),
        ("created_at", -1)
    ])

    db["tracking_history"].create_index([
        ("user_id", 1),
        ("created_at", -1)
    ])

    db["agent_memory"].create_index([
        ("user_id", 1),
        ("updated_at", -1)
    ])

    print("✅ Tracking Agent indexes initialized")
    print("✅ business_db: users, orders")
    print("✅ memory_db: skin_logs, product_usage_sessions, customer_profiles, user_skin_profiles, user_preferences, user_context_snapshots")


if __name__ == "__main__":
    init_tracking_indexes()