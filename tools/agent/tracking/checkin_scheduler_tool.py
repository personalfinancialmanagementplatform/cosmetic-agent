from datetime import datetime, timezone, timedelta

from schemas.tracking_schema import CheckinSchedulerInput


def checkin_scheduler_tool(db, data: CheckinSchedulerInput) -> dict:
    """
    建立產品使用後的 check-in 提醒。
    預設建立第 3、7、14、30 天提醒。
    """

    now = datetime.now(timezone.utc)

    start_date = data.start_date
    if start_date.tzinfo is None:
        start_date = start_date.replace(tzinfo=timezone.utc)

    created_checkins = []

    for day in data.checkpoint_days:
        scheduled_at = start_date + timedelta(days=day)

        db["skin_tracking_checkins"].update_one(
            {
                "user_id": data.user_id,
                "tracking_session_id": data.tracking_session_id,
                "checkpoint_day": day
            },
            {
                "$set": {
                    "user_id": data.user_id,
                    "tracking_session_id": data.tracking_session_id,
                    "product_id": data.product_id,
                    "checkpoint_day": day,
                    "scheduled_at": scheduled_at,
                    "completed_at": None,
                    "status": "pending",
                    "message_type": data.message_type,
                    "updated_at": now
                },
                "$setOnInsert": {
                    "created_at": now
                }
            },
            upsert=True
        )

        created_checkins.append({
            "checkpoint_day": day,
            "scheduled_at": scheduled_at,
            "status": "pending"
        })

    return {
        "ok": True,
        "message": "已建立產品使用追蹤提醒",
        "tracking_session_id": data.tracking_session_id,
        "product_id": data.product_id,
        "checkins": created_checkins
    }