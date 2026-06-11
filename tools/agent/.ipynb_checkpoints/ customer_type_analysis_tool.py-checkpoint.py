from datetime import datetime, timezone
from schemas.tracking_schema import CustomerTypeAnalysisInput


CUSTOMER_TYPES = [
    "hesitant_decision_maker",
    "brand_oriented",
    "ingredient_researcher",
    "price_sensitive",
    "review_dependent",
    "impulsive_buyer",
    "practical_efficiency",
    "new_product_explorer",
    "packaging_oriented"
]


ANSWER_SCORE_RULES = {
    "review": ["review_dependent", "hesitant_decision_maker"],
    "price": ["price_sensitive"],
    "brand": ["brand_oriented"],
    "ingredient": ["ingredient_researcher"],
    "new_product": ["new_product_explorer", "impulsive_buyer"],
    "simple": ["practical_efficiency"],
    "packaging": ["packaging_oriented"]
}


def customer_type_analysis_tool(db, data: CustomerTypeAnalysisInput) -> dict:
    """
    根據互動測驗與行為訊號分析使用者消費決策風格。
    不判斷膚況，不推薦商品。
    """

    scores = {customer_type: 0 for customer_type in CUSTOMER_TYPES}
    evidence = []

    for answer in data.quiz_answers:
        mapped_types = ANSWER_SCORE_RULES.get(answer.answer_key, [])

        for customer_type in mapped_types:
            scores[customer_type] += 2

        if mapped_types:
            evidence.append({
                "source": "quiz_answer",
                "question_id": answer.question_id,
                "answer_key": answer.answer_key,
                "mapped_types": mapped_types
            })

    signals = data.behavior_signals

    if signals.get("comparison_count", 0) >= 3:
        scores["hesitant_decision_maker"] += 3
        evidence.append({
            "source": "behavior",
            "signal": "comparison_count",
            "reason": "多次使用商品比較功能"
        })

    if signals.get("review_click_count", 0) >= 5:
        scores["review_dependent"] += 3
        evidence.append({
            "source": "behavior",
            "signal": "review_click_count",
            "reason": "多次查看評論"
        })

    if signals.get("price_filter_used"):
        scores["price_sensitive"] += 3
        evidence.append({
            "source": "behavior",
            "signal": "price_filter_used",
            "reason": "使用價格篩選"
        })

    if signals.get("brand_page_click_count", 0) >= 3:
        scores["brand_oriented"] += 3
        evidence.append({
            "source": "behavior",
            "signal": "brand_page_click_count",
            "reason": "多次查看品牌資訊"
        })

    if signals.get("ingredient_article_click_count", 0) >= 3:
        scores["ingredient_researcher"] += 3
        evidence.append({
            "source": "behavior",
            "signal": "ingredient_article_click_count",
            "reason": "多次查看成分內容"
        })

    top_type, top_score = max(scores.items(), key=lambda item: item[1])
    total_score = sum(scores.values()) or 1
    confidence = round(top_score / total_score, 2)

    result = {
        "ok": True,
        "customer_type": top_type,
        "scores": scores,
        "confidence": confidence,
        "evidence": evidence
    }

    db["customer_profiles"].update_one(
        {"user_id": data.user_id},
        {
            "$set": {
                "user_id": data.user_id,
                "customer_type": top_type,
                "customer_type_scores": scores,
                "customer_type_confidence": confidence,
                "customer_type_evidence": evidence,
                "updated_at": datetime.now(timezone.utc)
            }
        },
        upsert=True
    )

    return result