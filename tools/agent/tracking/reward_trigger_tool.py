from datetime import datetime, timezone

from schemas.tracking_schema import RewardTriggerInput


REWARD_RULES = [
    {
        "record_days": 3,
        "reward_type": "points",
        "reward_value": 30,
        "message": "已完成 3 天膚況紀錄，獲得 30 點會員點數。"
    },
    {
        "record_days": 7,
        "reward_type": "coupon",
        "reward_value": "50_off_coupon",
        "message": "已完成 7 天膚況紀錄，獲得保養品折價券。"
    },
    {
        "record_days": 14,
        "reward_type": "badge",
        "reward_value": "skin_tracking_beginner",
        "message": "已達成 14 天連續紀錄，獲得『膚況觀察家』徽章。"
    },
    {
        "record_days": 30,
        "reward_type": "coupon",
        "reward_value": "100_off_coupon",
        "message": "已完成 30 天長期紀錄，獲得長期會員回饋。"
    }
]


def reward_trigger_tool(db, data: RewardTriggerInput) -> dict:
    """
    根據使用者累積的膚況紀錄數量，
    判斷是否觸發回饋。
    """

    now = datetime.now(timezone.utc)

    total_records = db["skin_logs"].count_documents({
        "user_id": data.user_id
    })

    triggered_rewards = []

    for rule in REWARD_RULES:

        if total_records < rule["record_days"]:
            continue

        existing_reward = db["tracking_rewards"].find_one({
            "user_id": data.user_id,
            "reward_value": rule["reward_value"]
        })

        if existing_reward:
            continue

        reward_doc = {
            "user_id": data.user_id,
            "reward_type": rule["reward_type"],
            "reward_value": rule["reward_value"],
            "record_days": rule["record_days"],
            "created_at": now,
            "status": "issued"
        }

        db["tracking_rewards"].insert_one(reward_doc)

        triggered_rewards.append({
            "reward_type": rule["reward_type"],
            "reward_value": rule["reward_value"],
            "message": rule["message"]
        })

    return {
        "ok": True,
        "total_skin_records": total_records,
        "triggered_rewards": triggered_rewards
    }