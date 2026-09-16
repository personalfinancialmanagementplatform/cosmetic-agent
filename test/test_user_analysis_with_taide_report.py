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
你是一位藥妝保養品 User Analysis Agent 的分析助手。

請根據輸入的：
1. behavior_summary
2. customer_type_profile
3. preference_profile

產生一份中文使用者分析摘要。

請以條列式輸出以下內容：

1. 主要消費決策風格
2. 次要消費決策風格
3. 判斷原因（依據行為摘要）
4. 使用者選購保養品時最重視哪些資訊
5. Product Analysis Agent 建議優先考量哪些排序因素
6. 推薦文案應強調哪些重點
7. UI 應優先呈現哪些資訊

請注意：

- 不要輸出 JSON。
- 不要重複列出輸入資料。
- 不要解釋分數計算方式。
- customer type scores 僅代表相對傾向，不代表百分比。
- 請使用自然、專業的繁體中文。
- 回覆控制在 300 字以內。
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
        "q1": "q1_save_for_later",
        "q2": "q2_observe_more_cases",
        "q3": "q3_familiar_routine",
        "q4": "q4_check_expected_timing",
        "q5": "q5_wait_for_clarity"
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
               content = f"""
                Behavior Summary:
                {behavior_summary.model_dump_json(indent=2)}
                
                Customer Type Profile:
                {customer_profile.model_dump_json(indent=2)}
                
                Preference Profile:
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
