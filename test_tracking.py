from datetime import datetime, timezone
import json

try:
    import mongomock
except ImportError:
    raise ImportError("請先安裝 mongomock：pip install mongomock")

from schemas.tracking_schema import (
    FaceMapRecordInput,
    TimelineInput,
    CustomerTypeAnalysisInput,
    QuizAnswer,
    PreferenceProfilingInput,
    ExportUserContextInput,
)

from tools.agent.tracking.face_map_record_tool import face_map_record_tool
from tools.agent.tracking.timeline_visualization_tool import timeline_visualization_tool
from tools.agent.tracking.customer_type_analysis_tool import customer_type_analysis_tool
from tools.agent.tracking.preference_profiling_tool import preference_profiling_tool
from tools.agent.tracking.export_user_context_tool import export_user_context_tool

from models.taide_client import TaideClient


def pretty_print(title, data):
    print("\n" + "=" * 60)
    print(title)
    print("=" * 60)
    print(json.dumps(data, ensure_ascii=False, indent=2, default=str))


def main():
    # 建立假的 MongoDB，不會寫進正式資料庫
    client = mongomock.MongoClient()
    db = client["test_cosmetic_rag"]

    user_id = "test_user_001"
    product_id = "product_retinol_001"

    # 先建立一筆 product usage session，模擬使用者買過商品
    db["product_usage_sessions"].insert_one({
        "user_id": user_id,
        "product_id": product_id,
        "start_date": datetime.now(timezone.utc),
        "status": "active"
    })

    # 先建立一筆訂單，模擬購買紀錄
    db["orders"].insert_one({
        "user_id": user_id,
        "order_id": "order_001",
        "product_ids": [product_id],
        "total_amount": 880,
        "created_at": datetime.now(timezone.utc)
    })

    # 1. 測 Face Map Record Tool
    record_result = face_map_record_tool(
        db,
        FaceMapRecordInput(
            user_id=user_id,
            session_id="session_001",
            face_area="left_cheek",
            condition="dryness",
            severity=3,
            note="今天左臉頰有點乾",
            linked_product_id=product_id
        )
    )
    pretty_print("1. Face Map Record Tool", record_result)

    # 再補一筆紀錄，讓 timeline 有資料可統計
    face_map_record_tool(
        db,
        FaceMapRecordInput(
            user_id=user_id,
            session_id="session_001",
            face_area="right_cheek",
            condition="tightness",
            severity=2,
            note="右臉頰有點緊繃",
            linked_product_id=product_id
        )
    )

    # 2. 測 Timeline Visualization Tool
    timeline_result = timeline_visualization_tool(
        db,
        TimelineInput(
            user_id=user_id,
            period_days=14
        )
    )
    pretty_print("2. Timeline Visualization Tool", timeline_result)

    # 3. 測 Customer Type Analysis Tool
    customer_type_result = customer_type_analysis_tool(
        db,
        CustomerTypeAnalysisInput(
            user_id=user_id,
            quiz_answers=[
                QuizAnswer(question_id="q1", answer_key="review"),
                QuizAnswer(question_id="q2", answer_key="price"),
                QuizAnswer(question_id="q3", answer_key="ingredient"),
            ],
            behavior_signals={
                "comparison_count": 4,
                "review_click_count": 6,
                "price_filter_used": True,
                "brand_page_click_count": 1,
                "ingredient_article_click_count": 3
            }
        )
    )
    pretty_print("3. Customer Type Analysis Tool", customer_type_result)

    # 4. 測 Preference Profiling Tool
    preference_result = preference_profiling_tool(
        db,
        PreferenceProfilingInput(
            user_id=user_id,
            customer_type=customer_type_result["customer_type"],
            interaction_signals={
                "preferred_texture": ["lightweight", "non_sticky"],
                "price_range": [300, 800],
                "avoid_keywords": ["fragrance"],
                "favorite_categories": ["serum", "toner"]
            }
        )
    )
    pretty_print("4. Preference Profiling Tool", preference_result)

    # 5. 測 Export User Context Tool
    context_result = export_user_context_tool(
        db,
        ExportUserContextInput(
            user_id=user_id,
            purpose="product_recommendation",
            period_days=30
        )
    )
    pretty_print("5. Export User Context Tool", context_result)

    # 6. 測 TAIDE 產生使用者回覆
    taide = TaideClient()

    reply = taide.chat([
        {
            "role": "system",
            "content": """
你是三友藥妝的膚況紀錄助理。
請用繁體中文、溫暖、簡短的語氣回覆。

限制：
1. 不可以醫療診斷
2. 不可以宣稱產品療效
3. 只能描述使用者主觀紀錄
"""
        },
        {
            "role": "user",
            "content": f"""
使用者剛完成膚況紀錄。

本次紀錄：
{record_result}

近期摘要：
{timeline_result.get("safe_summary")}

請產生一句給使用者看的回覆。
"""
        }
    ])

    pretty_print("6. TAIDE Response", {"reply": reply})


if __name__ == "__main__":
    main()