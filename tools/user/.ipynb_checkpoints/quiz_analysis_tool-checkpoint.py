from datetime import datetime

from database.cosmetic_db_router import db_router as db


CUSTOMER_TYPES = [
    "hesitant_decision_maker",
    "ingredient_researcher",
    "price_sensitive",
    "review_dependent",
    "brand_oriented",
    "explorer",
    "function_oriented",
    "impulse_buyer"
]


QUIZ_QUESTIONS = [
    {
        "question_id": "q1",
        "question": "你週末逛藥妝店，看到一款新出的精華液，你的第一個念頭是？",
        "answers": [
            {
                "answer_id": "q1_buy_directly",
                "label": "直接拿進購物籃",
                "description": "看起來不錯，先買再說",
                "scores": {
                    "impulse_buyer": 1.0,
                    "explorer": 0.4
                }
            },
            {
                "answer_id": "q1_photo_review",
                "label": "先拍照，回家查評價",
                "description": "這種大事不能衝動",
                "scores": {
                    "hesitant_decision_maker": 0.7,
                    "review_dependent": 0.5
                }
            },
            {
                "answer_id": "q1_check_ingredient",
                "label": "翻到背面看成分表",
                "description": "有沒有酒精？有沒有香精？",
                "scores": {
                    "ingredient_researcher": 1.0,
                    "function_oriented": 0.3
                }
            },
            {
                "answer_id": "q1_check_discount",
                "label": "看價錢，然後找看看有沒有折扣",
                "description": "如果有打折我就考慮",
                "scores": {
                    "price_sensitive": 1.0
                }
            }
        ]
    },
    {
        "question_id": "q2",
        "question": "朋友問你：「你用的那瓶保濕乳超好用，我也想買！」你會怎麼推薦？",
        "answers": [
            {
                "answer_id": "q2_ingredient_explain",
                "label": "開始細講成分",
                "description": "裡面有神經醯胺跟玻尿酸，主打修護屏障",
                "scores": {
                    "ingredient_researcher": 0.8,
                    "function_oriented": 0.6
                }
            },
            {
                "answer_id": "q2_cp_value",
                "label": "強調現在特價，CP 值超高",
                "description": "價格是最強說服力",
                "scores": {
                    "price_sensitive": 1.0
                }
            },
            {
                "answer_id": "q2_review_based",
                "label": "叫他去看評價",
                "description": "網路評分很高，大家都說好用",
                "scores": {
                    "review_dependent": 1.0
                }
            },
            {
                "answer_id": "q2_trust_me",
                "label": "就是很好用，你買就對了",
                "description": "信我就好",
                "scores": {
                    "impulse_buyer": 0.7,
                    "brand_oriented": 0.2
                }
            }
        ]
    },
    {
        "question_id": "q3",
        "question": "你的購物車裡躺著一瓶精華液三天了，現在你會怎麼做？",
        "answers": [
            {
                "answer_id": "q3_compare_again",
                "label": "再看一次評價，比較另一款，繼續想",
                "description": "多想幾天不會怎樣",
                "scores": {
                    "hesitant_decision_maker": 1.0,
                    "review_dependent": 0.4
                }
            },
            {
                "answer_id": "q3_wait_discount",
                "label": "等到有折扣或湊免運才結帳",
                "description": "原價買會良心不安",
                "scores": {
                    "price_sensitive": 1.0
                }
            },
            {
                "answer_id": "q3_check_brand_story",
                "label": "去查這牌子的品牌故事跟配方來源",
                "description": "要買就要買得明白",
                "scores": {
                    "brand_oriented": 0.6,
                    "ingredient_researcher": 0.5
                }
            },
            {
                "answer_id": "q3_checkout",
                "label": "直接結帳，想那麼多幹嘛",
                "description": "三天前就該買了",
                "scores": {
                    "impulse_buyer": 1.0
                }
            }
        ]
    }
]


def get_quiz_questions():
    """
    給前端呼叫，用來取得 quiz 題目。
    注意：這裡不要把 scores 給前端也可以。
    如果你不想讓前端看到分數，可以只回傳題目與選項文字。
    """

    questions_for_frontend = []

    for question in QUIZ_QUESTIONS:
        questions_for_frontend.append({
            "question_id": question["question_id"],
            "question": question["question"],
            "answers": [
                {
                    "answer_id": answer["answer_id"],
                    "label": answer["label"],
                    "description": answer["description"]
                }
                for answer in question["answers"]
            ]
        })

    return questions_for_frontend


def build_answer_score_lookup():
    """
    建立 answer_id → scores 的查詢表。
    後端會用這個表根據使用者實際選的答案算分數。
    """

    lookup = {}

    for question in QUIZ_QUESTIONS:
        for answer in question["answers"]:
            lookup[answer["answer_id"]] = answer["scores"]

    return lookup


def calculate_quiz_scores(selected_answers):
    """
    selected_answers 是前端傳來的使用者實際選擇。

    格式範例：
    {
        "q1": "q1_photo_review",
        "q2": "q2_review_based",
        "q3": "q3_compare_again"
    }
    """

    answer_score_lookup = build_answer_score_lookup()

    scores = {
        customer_type: 0.0
        for customer_type in CUSTOMER_TYPES
    }

    answered_count = 0

    for question_id, answer_id in selected_answers.items():

        if answer_id not in answer_score_lookup:
            raise ValueError(
                f"無效的答案 ID: {answer_id}"
            )

        answer_scores = answer_score_lookup[answer_id]

        for customer_type, score in answer_scores.items():
            scores[customer_type] += score

        answered_count += 1

    total_questions = max(answered_count, 1)

    normalized_scores = {
        customer_type: round(score / total_questions, 3)
        for customer_type, score in scores.items()
    }

    return normalized_scores


def get_primary_secondary_type(scores):
    sorted_scores = sorted(
        scores.items(),
        key=lambda x: x[1],
        reverse=True
    )

    return {
        "primary_type": sorted_scores[0][0],
        "secondary_type": sorted_scores[1][0],
        "scores": scores
    }


def build_quiz_behavior_event(
    user_id,
    selected_answers,
    quiz_result
):
    scores = quiz_result["scores"]

    event = {
        "user_id": user_id,
        "event_type": "quiz_completed",
        "event_source": "quiz",
        "created_at": datetime.utcnow(),

        "product_id": None,
        "product_name": None,
        "brand": None,
        "price": None,

        "effects": [],
        "avoid_ingredients": [],

        "clicked_discount": scores.get("price_sensitive", 0) > 0,
        "clicked_review": scores.get("review_dependent", 0) > 0,
        "clicked_ingredient": scores.get("ingredient_researcher", 0) > 0,
        "clicked_brand": scores.get("brand_oriented", 0) > 0,
        "is_new_product": scores.get("explorer", 0) > 0,

        "metadata": {
            "selected_answers": selected_answers,
            "quiz_scores": scores,
            "quiz_primary_type": quiz_result["primary_type"],
            "quiz_secondary_type": quiz_result["secondary_type"]
        }
    }

    return event


def record_quiz_result(user_id, selected_answers):
    """
    這個 function 才是真正讓前端呼叫的。

    前端只需要傳：
    {
        "q1": "使用者選的 answer_id",
        "q2": "使用者選的 answer_id",
        "q3": "使用者選的 answer_id"
    }
    """

    scores = calculate_quiz_scores(
        selected_answers
    )

    quiz_result = get_primary_secondary_type(
        scores
    )

    event = build_quiz_behavior_event(
        user_id,
        selected_answers,
        quiz_result
    )

    insert_result = db["user_behavior_events"].insert_one(
        event
    )

    return {
        "ok": True,
        "event_id": str(insert_result.inserted_id),
        "primary_type": quiz_result["primary_type"],
        "secondary_type": quiz_result["secondary_type"],
        "scores": quiz_result["scores"]
    }