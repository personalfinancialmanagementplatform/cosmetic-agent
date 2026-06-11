from datetime import datetime, timezone
from uuid import uuid4

from schemas.tracking_schema import ProductUsageTrackingInput


def product_usage_tracking_tool(db, data: ProductUsageTrackingInput) -> dict:
    """
    建立或更新使用者的產品使用追蹤 session。

    使用情境：
    使用者完成購買後，Root Agent 或測試流程觸發 purchase_completed，
    Skin Tracking Agent 會建立 product_usage_session。

    注意：
    這裡只做產品使用追蹤，不做商品推薦、不做療效判斷。
    """

    now = datetime.now(timezone.utc)
    start_date = data.start_date or now

    existing_session = db["product_usage_sessions"].find_one({
        "user_id": data.user_id,
        "product_id": data.product_id,
        "status": "active"
    })

    if existing_session:
        tracking_session_id = existing_session.get("tracking_session_id")

        db["product_usage_sessions"].update_one(
            {"_id": existing_session["_id"]},
            {
                "$set": {
                    "product_name": data.product_name,
                    "usage_frequency": data.usage_frequency,
                    "updated_at": now
                }
            }
        )

        return {
            "ok": True,
            "created": False,
            "message": "已存在使用中的產品追蹤紀錄，已更新資料",
            "tracking_session_id": tracking_session_id,
            "user_id": data.user_id,
            "product_id": data.product_id,
            "product_name": data.product_name,
            "start_date": existing_session.get("start_date"),
            "status": "active"
        }

    tracking_session_id = f"track_{uuid4().hex[:12]}"

    doc = {
        "tracking_session_id": tracking_session_id,
        "user_id": data.user_id,
        "product_id": data.product_id,
        "product_name": data.product_name,
        "start_date": start_date,
        "usage_frequency": data.usage_frequency,
        "status": data.status,
        "created_at": now,
        "updated_at": now,
        "compliance_note": "product_usage_tracking_only_not_efficacy_claim"
    }

    db["product_usage_sessions"].insert_one(doc)

    return {
        "ok": True,
        "created": True,
        "message": "已建立產品使用追蹤紀錄",
        "tracking_session_id": tracking_session_id,
        "user_id": data.user_id,
        "product_id": data.product_id,
        "product_name": data.product_name,
        "start_date": start_date,
        "status": data.status
    }