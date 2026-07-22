import json

from models.taide_client import TaideClient


PREFERENCE_PROMPT = """
    你是一個 User Preference Analysis AI。
    
    你的任務是：
    
    根據：
    1. behavior_summary
    2. customer_type_profile
    
    分析：
    
    1. 使用者比較容易被什麼資訊說服
    2. 使用者購買決策時最在意什麼
    3. Product Analysis Agent 應該如何調整商品排序
    4. 推薦文案應該強調什麼
    5. UI 應該優先呈現什麼資訊
    
    你需要產生：
    
    1. preference_tags
    2. ranking_weights
    3. presentation_strategy
    
    這些結果將直接影響：
    
    - 商品排序
    - 推薦文案
    - UI 呈現
    - 推薦策略
    - conversion rate
    
    -----------------------------------
    重要推理規則
    -----------------------------------
    
    1. 如果：
    - review_section_click_rate 高
    - compare_ratio 高
    
    代表使用者：
    - 容易猶豫
    - 依賴口碑
    - 害怕買錯
    
    應提高：
    - review_score
    - safety_score
    
    並偏向：
    - comparison_based
    - review_based
    
    2. 如果：
    - discount_click_rate 高
    
    代表使用者：
    - price_sensitive
    
    應提高：
    - price_value_score
    
    並偏向：
    - discount_highlight_based
    
    3. 如果：
    - ingredient_section_click_rate 高
    - avoid_ingredients 不為空
    
    代表使用者：
    - ingredient_researcher
    - 在意低刺激與安全性
    
    應提高：
    - safety_score
    - ingredient_match_score
    
    並偏向：
    - ingredient_explanation_based
    
    4. 如果：
    - brand_click_rate 高
    
    代表：
    - brand_oriented
    
    應提高：
    - brand_score
    
    5. 如果：
    - repeated_view_ratio 高
    - avg_decision_days 高
    
    代表：
    - hesitant_decision_maker
    
    應強調：
    - low_risk
    - clear_reason
    - popular_reviews
    
    6. ranking_weights 的五個分數總和必須等於 1.0。
    
    -----------------------------------
    輸出格式
    -----------------------------------
    
    請只輸出合法 JSON。
    
    {
      "preference_tags": [
        "string"
      ],
      "ranking_weights": {
        "safety_score": 0.0,
        "price_value_score": 0.0,
        "review_score": 0.0,
        "ingredient_match_score": 0.0,
        "brand_score": 0.0
      },
      "presentation_strategy": {
        "recommendation_style": "string",
        "copywriting_focus": [
          "string"
        ],
        "ui_hints": [
          "string"
        ]
      }
    }
    
    -----------------------------------
    限制
    -----------------------------------
    
    1. 只輸出 JSON
    2. 不要輸出 Markdown
    3. 不要輸出 ```json
    4. ranking_weights 必須是 float
    5. ranking_weights 加總必須等於 1.0
"""


def safe_json_loads(raw_result):
    """
    將 TAIDE 回傳結果轉成 Python dict。

    因為 LLM 有時候會回傳：
    1. 純 JSON
    2. ```json 包起來的 JSON
    3. JSON 前後多一些文字

    這個函式會盡量把 JSON 抽出來。
    """

    if isinstance(raw_result, dict):
        return raw_result

    if not isinstance(raw_result, str):
        raise ValueError("TAIDE 回傳格式不是 str 或 dict")

    cleaned = raw_result.strip()

    cleaned = cleaned.replace("```json", "")
    cleaned = cleaned.replace("```", "")
    cleaned = cleaned.strip()

    try:
        return json.loads(cleaned)

    except json.JSONDecodeError:
        start = cleaned.find("{")
        end = cleaned.rfind("}")

        if start == -1 or end == -1:
            raise ValueError("TAIDE 回傳內容中找不到 JSON object")

        json_text = cleaned[start:end + 1]

        return json.loads(json_text)


def normalize_ranking_weights(weights):
    """
    確保 ranking_weights：
    1. 五個欄位都存在
    2. value 都是 float
    3. 總和等於 1.0
    """

    required_keys = [
        "safety_score",
        "price_value_score",
        "review_score",
        "ingredient_match_score",
        "brand_score"
    ]

    normalized = {}

    for key in required_keys:
        value = weights.get(key, 0.0)

        try:
            value = float(value)
        except (TypeError, ValueError):
            value = 0.0

        normalized[key] = max(value, 0.0)

    total = sum(normalized.values())

    if total == 0:
        normalized = {
            "safety_score": 0.3,
            "price_value_score": 0.2,
            "review_score": 0.2,
            "ingredient_match_score": 0.2,
            "brand_score": 0.1
        }

    else:
        normalized = {
            key: round(value / total, 3)
            for key, value in normalized.items()
        }

        diff = round(
            1.0 - sum(normalized.values()),
            3
        )

        normalized["safety_score"] = round(
            normalized["safety_score"] + diff,
            3
        )

    return normalized


def validate_preference_profile(profile):
    """
    確保 TAIDE 產生的 preference profile
    符合系統需要的格式。
    """

    if not isinstance(profile, dict):
        raise ValueError("preference_profile 必須是 dict")

    preference_tags = profile.get(
        "preference_tags",
        []
    )

    if not isinstance(preference_tags, list):
        preference_tags = []

    ranking_weights = profile.get(
        "ranking_weights",
        {}
    )

    if not isinstance(ranking_weights, dict):
        ranking_weights = {}

    ranking_weights = normalize_ranking_weights(
        ranking_weights
    )

    presentation_strategy = profile.get(
        "presentation_strategy",
        {}
    )

    if not isinstance(presentation_strategy, dict):
        presentation_strategy = {}

    recommendation_style = presentation_strategy.get(
        "recommendation_style",
        "simple_direct_recommendation"
    )

    copywriting_focus = presentation_strategy.get(
        "copywriting_focus",
        []
    )

    ui_hints = presentation_strategy.get(
        "ui_hints",
        []
    )

    if not isinstance(copywriting_focus, list):
        copywriting_focus = [str(copywriting_focus)]

    if not isinstance(ui_hints, list):
        ui_hints = [str(ui_hints)]

    return {
        "preference_tags": preference_tags,
        "ranking_weights": ranking_weights,
        "presentation_strategy": {
            "recommendation_style": recommendation_style,
            "copywriting_focus": copywriting_focus,
            "ui_hints": ui_hints
        }
    }


def generate_preference_profile(
    behavior_summary,
    customer_profile
):

    taide_client = TaideClient()

    result = taide_client.chat(
        messages=[
            {
                "role": "system",
                "content": PREFERENCE_PROMPT
            },
            {
                "role": "user",
                "content": f"""
behavior_summary:
{behavior_summary}

customer_type_profile:
{customer_profile}
"""
            }
        ],
        max_tokens=512,
        temperature=0.1
    )

    parsed_result = safe_json_loads(result)

    preference_profile = validate_preference_profile(
        parsed_result
    )

    return preference_profile