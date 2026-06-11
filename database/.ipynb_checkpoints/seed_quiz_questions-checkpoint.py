from datetime import datetime, timezone
from database.db_connect import db_instance

db = db_instance.client["cosmetic_rag"]

questions = [
    {
        "_id": "q1",
        "question": "你挑選保養品時最在意什麼？",
        "question_type": "single_choice",
        "status": "active",
        "options": [
            {
                "label": "大家評價好不好",
                "answer_key": "review"
            },
            {
                "label": "價格划不划算",
                "answer_key": "price"
            },
            {
                "label": "品牌是不是我熟悉的",
                "answer_key": "brand"
            },
            {
                "label": "成分與功效",
                "answer_key": "ingredient"
            }
        ],
        "created_at": datetime.now(timezone.utc)
    },

    {
        "_id": "q2",
        "question": "看到新商品時你通常會？",
        "question_type": "single_choice",
        "status": "active",
        "options": [
            {
                "label": "先看看評價再決定",
                "answer_key": "review"
            },
            {
                "label": "有優惠就容易心動",
                "answer_key": "price"
            },
            {
                "label": "喜歡嘗試新品",
                "answer_key": "new_product"
            },
            {
                "label": "直接選熟悉品牌",
                "answer_key": "brand"
            }
        ],
        "created_at": datetime.now(timezone.utc)
    },

    {
        "_id": "q3",
        "question": "你比較喜歡哪種推薦方式？",
        "question_type": "single_choice",
        "status": "active",
        "options": [
            {
                "label": "幫我快速推薦就好",
                "answer_key": "simple"
            },
            {
                "label": "想看詳細成分分析",
                "answer_key": "ingredient"
            },
            {
                "label": "想比較不同商品差異",
                "answer_key": "review"
            },
            {
                "label": "想看熱門排行榜",
                "answer_key": "brand"
            }
        ],
        "created_at": datetime.now(timezone.utc)
    },

    {
        "_id": "q4",
        "question": "以下哪種描述比較像你？",
        "question_type": "single_choice",
        "status": "active",
        "options": [
            {
                "label": "我會花很多時間比較商品",
                "answer_key": "review"
            },
            {
                "label": "我很容易被限時優惠吸引",
                "answer_key": "price"
            },
            {
                "label": "我喜歡研究保養知識",
                "answer_key": "ingredient"
            },
            {
                "label": "我很在意包裝與設計感",
                "answer_key": "packaging"
            }
        ],
        "created_at": datetime.now(timezone.utc)
    },

    {
        "_id": "q5",
        "question": "你平常購物比較偏向？",
        "question_type": "single_choice",
        "status": "active",
        "options": [
            {
                "label": "先觀望、多比較",
                "answer_key": "review"
            },
            {
                "label": "看到適合就快速下單",
                "answer_key": "new_product"
            },
            {
                "label": "固定買熟悉品牌",
                "answer_key": "brand"
            },
            {
                "label": "希望流程簡單快速",
                "answer_key": "simple"
            }
        ],
        "created_at": datetime.now(timezone.utc)
    }
]

for question in questions:
    db["quiz_questions"].update_one(
        {
            "_id": question["_id"]
        },
        {
            "$set": question
        },
        upsert=True
    )

print("✅ quiz_questions seeded")