from database.cosmetic_db_router import db_router as db
from agents.skin_tracking.tracking_agent import tracking_agent


def create_product_tracking(user_id: str):
    state = {
        "intent": "purchase_completed",
        "user_id": user_id,
        "product_usage_input": {
            "user_id": user_id,
            "product_id": "product_retinol_001",
            "product_name": "測試A醇精華",
            "usage_frequency": "nightly",
            "status": "active"
        }
    }

    return tracking_agent(db, state)

def record_skin(
    user_id: str,
    face_area: str,
    condition: str,
    severity: int,
    note: str,
    product_id=None,
    tracking_session_id=None
):
    state = {
        "intent": "record_skin",
        "user_id": user_id,
        "face_map_input": {
            "user_id": user_id,
            "tracking_session_id": tracking_session_id,

            "face_area": face_area,
            "condition": condition,
            "severity": severity,

            "note": note,
            "raw_user_input": note,

            "linked_product_id": product_id,
            "linked_product_name": "測試A醇精華" if product_id else None,

            "source": "chat",
            "channel": "internal_test",
            "environment": "test",

            "confidence": 1.0,
            "need_clarification": False,
            "parser_version": "manual_test_v1",

            "tags": ["auto_test", "skin_tracking_flow"],

            "metadata": {
                "test_case": True
            }
        }
    }

    return tracking_agent(db, state)
def export_context(user_id: str):
    state = {
        "intent": "export_skin_context",
        "user_id": user_id,
        "purpose": "skin_tracking_test",
        "period_days": 30
    }

    return tracking_agent(db, state)


def test_full_skin_tracking_flow():
    user_id = "test_skin_flow_001"
    product_id = "product_retinol_001"

    print("\n=== 1. 建立產品追蹤 ===")
    product_result = create_product_tracking(user_id)
    print(product_result)

    assert product_result["ok"] is True
    assert product_result["usage_result"]["product_id"] == product_id

    print("\n=== 2. 建立第一筆膚況紀錄 ===")
    result_1 = record_skin(
        user_id=user_id,
        face_area="left_cheek",
        condition="dryness",
        severity=3,
        note="我用了A醇第三天，左臉有點乾",
        product_id=product_id
    )
    print(result_1)

    assert result_1["ok"] is True
    assert result_1["record_result"]["record_summary"]["condition"] == "dryness"

    print("\n=== 3. 建立第二筆膚況紀錄 ===")
    result_2 = record_skin(
        user_id=user_id,
        face_area="nose",
        condition="redness_feeling",
        severity=3,
        note="今天鼻翼有點泛紅",
        product_id=product_id
    )
    print(result_2)

    assert result_2["ok"] is True

    print("\n=== 4. 建立第三筆穩定紀錄 ===")
    result_3 = record_skin(
        user_id=user_id,
        face_area="overall",
        condition="stable",
        severity=1,
        note="今天還好，沒什麼特別",
        product_id=product_id
    )
    print(result_3)

    assert result_3["ok"] is True

    print("\n=== 5. 匯出 Skin Context ===")
    context_result = export_context(user_id)
    print(context_result)

    assert context_result["ok"] is True

    skin_context = context_result["context_result"]["skin_context"]

    assert skin_context["skin_records_summary"]["record_count"] >= 3
    assert "dryness" in skin_context["skin_records_summary"]["frequent_conditions"]
    assert "left_cheek" in skin_context["skin_records_summary"]["frequent_areas"]

    print("\n✅ Skin Tracking Flow 測試完成")


if __name__ == "__main__":
    test_full_skin_tracking_flow()