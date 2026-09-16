from database.cosmetic_db_router import db_router as db

from tools.user.quiz_analysis_tool import (
    get_quiz_questions,
    record_quiz_result
)


def main():

    user_id = "quiz_user_001"

    db["user_behavior_events"].delete_many({
        "user_id": user_id
    })

    print("取得 quiz 題目：")
    questions = get_quiz_questions()
    print(questions)

    selected_answers = {
        "q1": "q1_save_for_later",
        "q2": "q2_observe_more_cases",
        "q3": "q3_familiar_routine",
        "q4": "q4_check_expected_timing",
        "q5": "q5_wait_for_clarity"
    }

    print("送出使用者實際選擇：")
    result = record_quiz_result(
        user_id=user_id,
        selected_answers=selected_answers
    )

    print(result)

    print("檢查 MongoDB user_behavior_events：")
    print(
        db["user_behavior_events"].find_one({
            "user_id": user_id,
            "event_type": "quiz_completed"
        })
    )


if __name__ == "__main__":
    main()
