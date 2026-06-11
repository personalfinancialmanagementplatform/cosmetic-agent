from database.cosmetic_db_router import db_router as db


def init_skin_tracking_indexes():
    """
    初始化 Skin Tracking Agent 所需 indexes
    """

    # users
    db["users"].create_index(
        "user_id",
        unique=True
    )

    # orders
    db["orders"].create_index([
        ("user_id", 1),
        ("created_at", -1)
    ])

    # skin logs
    db["skin_logs"].create_index([
        ("user_id", 1),
        ("created_at", -1)
    ])

    db["skin_logs"].create_index([
        ("user_id", 1),
        ("linked_product_id", 1)
    ])

    # tracking session
    db["product_usage_sessions"].create_index([
        ("user_id", 1),
        ("product_id", 1),
        ("status", 1)
    ])

    # skin profile
    db["user_skin_profiles"].create_index(
        "user_id",
        unique=True
    )

    # timeline cache
    db["skin_timeline_summaries"].create_index([
        ("user_id", 1),
        ("period_days", 1),
        ("generated_at", -1)
    ])

    # checkin scheduler
    db["skin_tracking_checkins"].create_index([
        ("user_id", 1),
        ("tracking_session_id", 1),
        ("checkpoint_day", 1)
    ], unique=True)

    db["skin_tracking_checkins"].create_index([
        ("status", 1),
        ("scheduled_at", 1)
    ])

    print("✅ Skin Tracking indexes initialized")


if __name__ == "__main__":
    init_skin_tracking_indexes()