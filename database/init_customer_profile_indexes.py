from database.cosmetic_db_router import db_router as db


def init_customer_profile_indexes():
    """
    初始化 Customer Profiling Agent 所需 indexes
    """

    # customer profile
    db["customer_profiles"].create_index(
        "user_id",
        unique=True
    )

    # user preferences
    db["user_preferences"].create_index(
        "user_id",
        unique=True
    )

    # context snapshots
    db["user_context_snapshots"].create_index([
        ("user_id", 1),
        ("created_at", -1)
    ])

    # tracking history
    db["tracking_history"].create_index([
        ("user_id", 1),
        ("created_at", -1)
    ])

    # agent memory
    db["agent_memory"].create_index([
        ("user_id", 1),
        ("updated_at", -1)
    ])

    print("✅ Customer Profile indexes initialized")


if __name__ == "__main__":
    init_customer_profile_indexes()