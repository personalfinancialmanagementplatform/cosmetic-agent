import json

from database.cosmetic_db_router import db_router as db

from models.taide_client import TaideClient

from tools.user.behavior_event_tool import record_behavior_event
from tools.user.quiz_analysis_tool import record_quiz_result
from tools.user.behavior_analysis_tool import analyze_behavior
from tools.user.customer_type_profiling_tool import profile_customer_type
from tools.user.preference_profiling_tool import generate_preference_profile
from tools.user.profile_update_tool import update_user_profile


TAIDE_REPORT_PROMPT = """
你是一個 User Analysis Agent 的分析解釋器。

請根據系統產生的：
1. behavior_summary
2. customer_type_profile
3. preference_profile

用中文產生一份完整使用者分析報告。

請包含：
1. 使用者主要消費類型
2. 次要消費類型
3. 為什麼這樣判斷
4. 使用者比較容易被什麼資訊說服
5. Product Analysis Agent 應該如何調整商品排序
6. 推薦文案應該強調什麼
7. UI 應該優先呈現什麼
8. confidence 是否足夠，以及原因

請不要輸出 JSON，請用條列式中文說明。

注意：

1. customer type scores 為 normalized scores
2. 分數代表相對傾向程度
3. 不代表真實百分比機率
4. 請不要使用「佔 74%」這種說法
5. 請改用：
   - 傾向較高
   - 明顯偏向
   - 具有較強 tendency
   
"""


def clean_test_data(user_id):

    collections = [
        "user_behavior_events",
        "behavior_summaries",
        "customer_type_profiles",
        "user_preference_profiles"
    ]

    for collection in collections:
        db[collection].delete_many({
            "user_id": user_id
        })


def seed_behavior_events(user_id):

    events = [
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

    for event in events:
        record_behavior_event(
            user_id,
            event
        )


def seed_quiz_result(user_id):

    selected_answers = {
        "q1": "q1_photo_review",
        "q2": "q2_review_based",
        "q3": "q3_compare_again"
    }

    return record_quiz_result(
        user_id=user_id,
        selected_answers=selected_answers
    )


def load_user_events(user_id):

    return list(
        db["user_behavior_events"].find(
            {
                "user_id": user_id
            }
        )
    )


def generate_taide_report(
    behavior_summary,
    customer_profile,
    preference_profile
):

    taide_client = TaideClient()

    result = taide_client.chat(
        messages=[
            {
                "role": "system",
                "content": TAIDE_REPORT_PROMPT
            },
            {
                "role": "user",
                "content": f"""
behavior_summary:
{behavior_summary}

customer_type_profile:
{customer_profile}

preference_profile:
{json.dumps(preference_profile, ensure_ascii=False, indent=2)}
"""
            }
        ]
    )

    return result


def main():

    user_id = "test_user_taide_001"

    print("清除舊測試資料...")
    clean_test_data(user_id)

    print("建立行為事件...")
    seed_behavior_events(user_id)

    print("建立 quiz 測驗結果...")
    quiz_result = seed_quiz_result(user_id)
    print(quiz_result)

    print("讀取 user_behavior_events...")
    events = load_user_events(user_id)
    print(f"共讀取 {len(events)} 筆 events")

    print("執行 Behavior Analysis Tool...")
    behavior_summary = analyze_behavior(events)
    print(behavior_summary)

    print("執行 Customer Type Profiling Tool...")
    customer_profile = profile_customer_type(
        behavior_summary
    )
    print(customer_profile)

    print("執行 Preference Profiling Tool，這一步會使用 TAIDE...")
    preference_profile = generate_preference_profile(
        behavior_summary,
        customer_profile
    )
    print(preference_profile)

    print("執行 Profile Update Tool...")
    update_result = update_user_profile(
        user_id,
        behavior_summary,
        customer_profile,
        preference_profile
    )
    print(update_result)

    print("請 TAIDE 產生完整中文使用者分析報告...")
    report = generate_taide_report(
        behavior_summary,
        customer_profile,
        preference_profile
    )

    print("\n================ TAIDE 使用者分析報告 ================\n")
    print(report)

    print("\n================ MongoDB 檢查 ================\n")

    print("customer_type_profiles:")
    print(
        db["customer_type_profiles"].find_one(
            {
                "user_id": user_id
            }
        )
    )

    print("user_preference_profiles:")
    print(
        db["user_preference_profiles"].find_one(
            {
                "user_id": user_id
            }
        )
    )


if __name__ == "__main__":
    main()