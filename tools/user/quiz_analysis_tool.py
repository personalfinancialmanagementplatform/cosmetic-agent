from datetime import datetime, timezone
import os
from uuid import uuid4

from database.cosmetic_db_router import db_router as db

from tools.user.behavior_event_tool import (
    normalize_behavior_event
)


# =========================================================
# Constants
# =========================================================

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


QUIZ_VERSION = "v2"


QUIZ_QUESTIONS = [
    {
        "question_id": "q1",
        "question": (
            "你週末逛藥妝店，看到一款新出的精華液，"
            "你的第一個念頭是？"
        ),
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
        "question": (
            "朋友問你：「你用的那瓶保濕乳超好用，"
            "我也想買！」你會怎麼推薦？"
        ),
        "answers": [
            {
                "answer_id": "q2_ingredient_explain",
                "label": "開始細講成分",
                "description": (
                    "裡面有神經醯胺跟玻尿酸，"
                    "主打修護屏障"
                ),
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
        "question": (
            "你的購物車裡躺著一瓶精華液三天了，"
            "現在你會怎麼做？"
        ),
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


# =========================================================
# Frontend Questions
# =========================================================

def get_quiz_questions():
    """
    提供前端顯示 Quiz 題目。

    scores 不會傳給前端，
    避免前端直接看到人格計分規則。
    """

    result = []

    for question in QUIZ_QUESTIONS:

        result.append(
            {
                "question_id": question[
                    "question_id"
                ],

                "question": question[
                    "question"
                ],

                "answers": [
                    {
                        "answer_id": answer[
                            "answer_id"
                        ],

                        "label": answer[
                            "label"
                        ],

                        "description": answer[
                            "description"
                        ]
                    }
                    for answer in question[
                        "answers"
                    ]
                ]
            }
        )

    return result


# =========================================================
# Quiz Validation
# =========================================================

def get_question_lookup():
    """
    建立 question_id 對應題目資料。
    """

    return {
        question["question_id"]: question
        for question in QUIZ_QUESTIONS
    }


def validate_selected_answers(
    selected_answers
):
    """
    驗證 Quiz 答案。

    前端傳入格式：

    {
        "q1": "q1_photo_review",
        "q2": "q2_review_based",
        "q3": "q3_compare_again"
    }
    """

    if not isinstance(
        selected_answers,
        dict
    ):
        raise ValueError(
            "selected_answers 必須是 dict"
        )

    if not selected_answers:
        raise ValueError(
            "selected_answers 不可為空"
        )

    question_lookup = (
        get_question_lookup()
    )

    valid_question_ids = set(
        question_lookup.keys()
    )

    submitted_question_ids = set(
        selected_answers.keys()
    )

    missing_question_ids = (
        valid_question_ids
        - submitted_question_ids
    )

    unknown_question_ids = (
        submitted_question_ids
        - valid_question_ids
    )

    if missing_question_ids:
        raise ValueError(
            "尚未完成所有 Quiz 題目，缺少："
            + ", ".join(
                sorted(missing_question_ids)
            )
        )

    if unknown_question_ids:
        raise ValueError(
            "包含不存在的 question_id："
            + ", ".join(
                sorted(unknown_question_ids)
            )
        )

    for question_id, answer_id in (
        selected_answers.items()
    ):

        if not isinstance(answer_id, str):
            raise ValueError(
                f"{question_id} 的 answer_id 必須是字串"
            )

        valid_answer_ids = {
            answer["answer_id"]
            for answer in question_lookup[
                question_id
            ]["answers"]
        }

        if answer_id not in valid_answer_ids:
            raise ValueError(
                f"{answer_id} 不屬於 {question_id}"
            )

    return True


# =========================================================
# Quiz Score Calculation
# =========================================================

def calculate_quiz_scores(
    selected_answers
):
    """
    根據選項分數計算各 Customer Type 傾向。

    Quiz 僅作為冷啟動資料，
    不等同於真實對話或購買行為。
    """

    validate_selected_answers(
        selected_answers
    )

    question_lookup = (
        get_question_lookup()
    )

    scores = {
        customer_type: 0.0
        for customer_type in CUSTOMER_TYPES
    }

    for question_id, answer_id in (
        selected_answers.items()
    ):

        selected_answer = next(
            answer
            for answer in question_lookup[
                question_id
            ]["answers"]
            if answer["answer_id"] == answer_id
        )

        for customer_type, score in (
            selected_answer["scores"].items()
        ):

            if customer_type in scores:

                scores[
                    customer_type
                ] += float(score)

    question_count = len(
        selected_answers
    )

    normalized_scores = {
        customer_type: round(
            min(
                score / question_count,
                1.0
            ),
            3
        )
        for customer_type, score
        in scores.items()
    }

    return normalized_scores


def calculate_quiz_confidence(
    sorted_scores
):
    """
    計算 Quiz 判斷可信度。

    Quiz 屬於冷啟動資料，
    因此最高可信度限制為 0.7。
    """

    if len(sorted_scores) < 2:
        return 0.0

    primary_score = sorted_scores[0][1]
    secondary_score = sorted_scores[1][1]

    score_gap = max(
        primary_score
        - secondary_score,
        0.0
    )

    gap_score = min(
        score_gap / 0.5,
        1.0
    )

    confidence = (
        gap_score * 0.6
        + 0.4
    )

    return round(
        min(confidence, 0.7),
        3
    )


def analyze_quiz_result(
    selected_answers
):
    """
    回傳主要類型、次要類型、完整分數與可信度。
    """

    scores = calculate_quiz_scores(
        selected_answers
    )

    sorted_scores = sorted(
        scores.items(),
        key=lambda item: item[1],
        reverse=True
    )

    primary_type = sorted_scores[0][0]
    secondary_type = sorted_scores[1][0]

    confidence = calculate_quiz_confidence(
        sorted_scores
    )

    return {
        "primary_type": primary_type,
        "secondary_type": secondary_type,
        "scores": scores,
        "confidence": confidence
    }


# =========================================================
# Quiz Behavior Event
# =========================================================

def build_quiz_behavior_event(
    user_id,
    selected_answers,
    quiz_result,
    session_id=None,
    message_id=None
):
    """
    建立 quiz_completed 行為事件。

    Behavior Analysis Tool 會從 metadata.quiz_scores
    讀取問卷結果，並以較低權重使用。
    """

    now = datetime.now(
        timezone.utc
    )

    event = {
        "event_id": str(
            uuid4()
        ),

        "event_type": (
            "quiz_completed"
        ),

        "event_source": (
            "quiz"
        ),

        "signal_type": (
            "explicit"
        ),

        "confidence": quiz_result[
            "confidence"
        ],

        "session_id": session_id,

        "message_id": message_id,

        "agent_name": (
            "user_analysis_agent"
        ),

        "intent": (
            "customer_type_quiz"
        ),

        "context_scope": (
            "long_term"
        ),

        "target_person": (
            "self"
        ),

        "metadata": {
            "quiz_version": (
                QUIZ_VERSION
            ),

            "selected_answers": (
                selected_answers
            ),

            "quiz_scores": quiz_result[
                "scores"
            ],

            "quiz_primary_type": (
                quiz_result[
                    "primary_type"
                ]
            ),

            "quiz_secondary_type": (
                quiz_result[
                    "secondary_type"
                ]
            ),

            "quiz_confidence": (
                quiz_result[
                    "confidence"
                ]
            ),

            "answered_count": (
                len(selected_answers)
            ),

            "total_question_count": (
                len(QUIZ_QUESTIONS)
            )
        },

        "occurred_at": now
    }

    normalized_event = (
        normalize_behavior_event(
            event
        )
    )

    normalized_event["user_id"] = (
        user_id
    )

    normalized_event["created_at"] = (
        now
    )

    return normalized_event


# =========================================================
# Save Quiz Result
# =========================================================

def build_quiz_result_document(
    user_id,
    selected_answers,
    quiz_result,
    behavior_event_id,
    session_id=None
):
    """
    建立 user_quiz_results 文件。
    """

    now = datetime.now(
        timezone.utc
    )

    return {
        "quiz_result_id": str(
            uuid4()
        ),

        "user_id": user_id,

        "quiz_version": (
            QUIZ_VERSION
        ),

        "session_id": session_id,

        "selected_answers": (
            selected_answers
        ),

        "primary_type": (
            quiz_result[
                "primary_type"
            ]
        ),

        "secondary_type": (
            quiz_result[
                "secondary_type"
            ]
        ),

        "scores": (
            quiz_result[
                "scores"
            ]
        ),

        "confidence": (
            quiz_result[
                "confidence"
            ]
        ),

        "behavior_event_id": (
            behavior_event_id
        ),

        "completed_at": now,

        "created_at": now
    }


def record_quiz_result(
    user_id,
    selected_answers,
    session_id=None,
    message_id=None
):
    """
    儲存 Quiz 結果及 quiz_completed 行為事件。

    寫入：

    1. user_behavior_events
    2. user_quiz_results
    """

    if not user_id:
        raise ValueError(
            "user_id 不可為空"
        )

    quiz_result = analyze_quiz_result(
        selected_answers
    )

    if os.getenv("AUTH_STORAGE_BACKEND", "neo4j").strip().lower() == "postgres":
        from database.postgres.repositories.quiz import postgres_quiz_repository

        return postgres_quiz_repository.record(
            user_id=user_id,
            quiz_version=QUIZ_VERSION,
            selected_answers=selected_answers,
            quiz_result=quiz_result,
            session_id=session_id,
            message_id=message_id,
        )

    behavior_event = (
        build_quiz_behavior_event(
            user_id=user_id,
            selected_answers=selected_answers,
            quiz_result=quiz_result,
            session_id=session_id,
            message_id=message_id
        )
    )

    event_result = db[
        "user_behavior_events"
    ].insert_one(
        behavior_event
    )

    quiz_document = (
        build_quiz_result_document(
            user_id=user_id,
            selected_answers=selected_answers,
            quiz_result=quiz_result,
            behavior_event_id=(
                behavior_event["event_id"]
            ),
            session_id=session_id
        )
    )

    quiz_result_insert = db[
        "user_quiz_results"
    ].insert_one(
        quiz_document
    )

    return {
        "ok": True,

        "event_id": (
            behavior_event[
                "event_id"
            ]
        ),

        "event_mongo_id": str(
            event_result.inserted_id
        ),

        "quiz_result_id": (
            quiz_document[
                "quiz_result_id"
            ]
        ),

        "quiz_result_mongo_id": str(
            quiz_result_insert.inserted_id
        ),

        "quiz_version": (
            QUIZ_VERSION
        ),

        "primary_type": (
            quiz_result[
                "primary_type"
            ]
        ),

        "secondary_type": (
            quiz_result[
                "secondary_type"
            ]
        ),

        "scores": (
            quiz_result[
                "scores"
            ]
        ),

        "confidence": (
            quiz_result[
                "confidence"
            ]
        )
    }# =========================================================
# Get Latest Quiz Result
# =========================================================

def get_latest_quiz_result(
    user_id
):
    """
    取得使用者最新一次消費人格 Quiz 結果。

    用途：
    - Profile 判斷是否做過 Quiz
    - 顯示目前最新消費人格
    """

    if not user_id:
        raise ValueError(
            "user_id 不可為空"
        )

    if os.getenv("AUTH_STORAGE_BACKEND", "neo4j").strip().lower() == "postgres":
        from database.postgres.repositories.quiz import postgres_quiz_repository

        return postgres_quiz_repository.latest(user_id=user_id)

    document = db[
        "user_quiz_results"
    ].find_one(
        {
            "user_id": user_id
        },
        sort=[
            (
                "completed_at",
                -1
            )
        ]
    )

    if not document:
        return {
            "ok": True,
            "has_completed": False,
            "result": None,
        }

    return {
        "ok": True,

        "has_completed":
            True,

        "result": {
            "quiz_result_id":
                document.get(
                    "quiz_result_id"
                ),

            "quiz_version":
                document.get(
                    "quiz_version"
                ),

            "primary_type":
                document.get(
                    "primary_type"
                ),

            "secondary_type":
                document.get(
                    "secondary_type"
                ),

            "scores":
                document.get(
                    "scores",
                    {}
                ),

            "confidence":
                document.get(
                    "confidence",
                    0
                ),

            "completed_at":
                (
                    document.get(
                        "completed_at"
                    ).isoformat()
                    if document.get(
                        "completed_at"
                    )
                    else None
                ),
        },
    }
