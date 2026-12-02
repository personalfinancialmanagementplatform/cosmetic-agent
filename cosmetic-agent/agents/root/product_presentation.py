"""Render already-ranked product evidence without model or database access."""

import re
from schemas.intent import IntentParseResult


def _trim_to_sentence(text: str, limit: int = 80) -> str:
    """截斷到 limit 內最後一個完整句子；找不到句尾標點就整句保留到 limit"""
    if not text or len(text) <= limit:
        return text or ""
    cut = text[:limit]
    for punct in ("。", "！", "？", "～"):
        idx = cut.rfind(punct)
        if idx > 20:  # 至少留 20 字才截，避免只剩一小段
            return cut[: idx + 1]
    return cut + "…"


def _build_product_decision_summary(
    intent: IntentParseResult,
    applied_context: list[str],
) -> str:
    """用個人資料說明「為何這次要這樣篩」，而不是重述查詢條件。"""

    def join_zh(values: list[str]) -> str:
        if len(values) < 2:
            return "".join(values)
        return "、".join(values[:-1]) + "與" + values[-1]

    context: dict[str, str] = {}
    for item in applied_context:
        label, separator, value = item.partition("：")
        if not separator:
            label, separator, value = item.partition(":")
        if separator and label.strip() and value.strip():
            context[label.strip()] = value.strip()

    raw_query = str(getattr(intent, "raw_query", "") or "")
    requested_category = str(
        getattr(getattr(intent, "product_category", None), "value", "") or ""
    ).strip()
    if requested_category == "不明":
        requested_category = ""

    concern_order = (
        "保濕",
        "抗痘",
        "控油",
        "舒緩",
        "舒敏",
        "毛孔",
        "亮白",
        "美白",
        "淡斑",
        "抗皺",
        "緊緻",
    )
    explicit_concerns = [value for value in concern_order if value in raw_query]
    recent_concerns = [
        value.strip()
        for value in re.split(r"[、,，/／]", context.get("近期膚況", ""))
        if value.strip()
    ]
    secondary_concerns = [
        value for value in recent_concerns if value not in explicit_concerns
    ]

    avoid = context.get("避開", "")
    texture = context.get("質地偏好", "")
    skin_type = context.get("膚質", "")
    all_concerns = list(dict.fromkeys(explicit_concerns + secondary_concerns))
    daytime = any(token in raw_query for token in ("白天", "日間"))

    # 第一句只講個人資料帶來的取捨，避免把使用者剛說的話換句話說。
    if "保濕" in all_concerns and any(
        value in all_concerns for value in ("抗痘", "控油", "毛孔")
    ):
        balancing = [
            value for value in ("抗痘", "控油", "毛孔") if value in all_concerns
        ]
        first_sentence = (
            f"你近期一邊需要補水，一邊也在處理{join_zh(balancing[:2])}；"
            + (
                "白天若選得太厚重，可能增加悶黏感。"
                if daytime
                else "若只追求滋潤度，可能不符合你想要的清爽使用感。"
            )
        )
    elif any(value in all_concerns for value in ("舒緩", "舒敏")):
        first_sentence = (
            "你近期更在意肌膚舒適度，因此這次不能只看熱門度或單一功效，"
            "配方耐受性也會影響排序。"
        )
    elif "保濕" in all_concerns and any(value in skin_type for value in ("乾", "敏感")):
        first_sentence = (
            f"你的{skin_type or '近期膚況'}需要補水，但日常使用還要兼顧舒適度；"
            "因此不會只用滋潤度判斷。"
        )
    elif all_concerns:
        first_sentence = (
            f"你近期最需要處理的是{join_zh(all_concerns[:2])}，"
            "所以這次排序會看商品能否同時回應這些需求，而不是只看單一成分。"
        )
    else:
        first_sentence = (
            "這次會把你的日常使用情境放在熱門度之前，"
            "避免選到看似符合品類、實際使用感卻不合適的商品。"
        )

    benefit_map = {
        "保濕": "補水",
        "抗痘": "痘痘照護",
        "控油": "油脂調理",
        "舒緩": "穩定膚況",
        "舒敏": "溫和照護",
        "毛孔": "毛孔調理",
        "亮白": "提亮膚色",
        "美白": "提亮膚色",
        "淡斑": "改善暗沉斑點",
        "抗皺": "細紋照護",
        "緊緻": "彈力照護",
    }
    benefits: list[str] = []
    for concern in all_concerns:
        benefit = benefit_map.get(concern)
        if benefit and benefit not in benefits:
            benefits.append(benefit)

    decision_parts: list[str] = []
    if texture:
        decision_parts.append(f"保留{texture}的使用感")
    if benefits:
        decision_parts.append(f"兼顧{join_zh(benefits[:3])}")
    if not decision_parts:
        decision_parts.append("依需求吻合度與可核對的商品資料排序")

    second_sentence = "因此我會優先" + "、".join(decision_parts)
    if avoid:
        second_sentence += f"，並先排除{avoid}，避免和你的耐受條件衝突"
    second_sentence += "。"

    return first_sentence + second_sentence


def format_ranked_products(
    result: dict,
    pain_gain: dict,
    intent: IntentParseResult,
    *,
    clean_ingredient_display,
) -> str:
    """
    將 Product Agent 已排序的商品整理成前端顯示文字。

    注意：
    1. 這裡不會重新排序商品。
    2. 商品順序由 Product Agent 決定。
    3. 手機回覆最多顯示三項商品。
    4. 只顯示影響決策的重點，不重複商品長文案。
    """

    products = result.get("products") or []
    seen_product_keys: set[str] = set()
    deduped_products = []
    for product in products:
        if not isinstance(product, dict):
            continue
        product_key = (
            str(product.get("name") or product.get("id") or "").strip().casefold()
        )
        if not product_key or product_key in seen_product_keys:
            continue
        seen_product_keys.add(product_key)
        deduped_products.append(product)
    products = deduped_products

    warnings = result.get("warnings") or []

    if not products:
        message = result.get("message")
        if isinstance(message, dict):
            detailed_message = str(message.get("main") or "").strip()
            sub_message = str(message.get("sub") or "").strip()
            if sub_message:
                detailed_message += "\n- " + sub_message
        else:
            detailed_message = str(message or "").strip()
        if detailed_message:
            return detailed_message
        return (
            "目前沒有找到很符合的商品。"
            "你可以再告訴我預算、偏好的品牌，"
            "或喜歡清爽還是滋潤的質地，我再幫你找。"
        )

    result_count = min(3, len(products))
    reply = f"我已把條件一次合併，先縮小到 {result_count} 款：\n"
    personalization = result.get("personalization_context") or {}
    applied_context = [
        str(item).strip()
        for item in (personalization.get("applied") or [])
        if str(item).strip()
    ]
    if applied_context:
        reply += "\n**本次需求摘要（請確認）**\n"
        reply += "- " + "｜".join(applied_context[:5]) + "\n"

    decision_summary = _build_product_decision_summary(intent, applied_context)
    if decision_summary:
        reply += "\n**適合你的原因**\n"
        reply += decision_summary + "\n"

    # =====================================================
    # 商品內容
    # =====================================================

    for index, product in enumerate(products[:3]):
        # 只顯示數字排名。
        label = f"{index + 1}."

        name = str(product.get("name") or "未提供商品名稱").strip()

        brand = str(product.get("brand") or "").strip()
        title = name
        if brand and name.casefold().startswith(brand.casefold()):
            title = name[len(brand) :].lstrip(" ｜|—-・") or name

        category = str(product.get("category") or "").strip()
        requested_category = str(
            getattr(getattr(intent, "product_category", None), "value", "") or ""
        ).strip()
        if category in {
            "",
            "臉部保養",
            "身體保養",
            "其他",
            "unknown",
        } and requested_category not in {"", "不明"}:
            category = requested_category

        price = product.get("price")

        rank_reason = str(
            product.get("rank_reason") or product.get("recommendation_reason") or ""
        ).strip()

        over_budget = bool(product.get("over_budget"))

        budget_tag = "（略超預算）" if over_budget else ""

        reply += f"\n### {label} {title}\n"
        if product.get("is_partner"):
            reply += "- **通路：** 三友藥妝商品\n"
        if brand:
            reply += f"- **品牌：** {brand}\n"
        if category:
            reply += f"- **類型：** {category}\n"

        # 推薦原因
        if rank_reason:
            natural_reason = rank_reason.replace(
                "使用者",
                "你",
            ).replace(
                "您的",
                "你的",
            )

            reply += f"- **適合你的原因：** {_trim_to_sentence(natural_reason, 92)}\n"

        ingredients = product.get("key_ingredients") or product.get("ingredients") or []
        ingredient_text = "、".join(
            str(value).strip()
            for value in ingredients[:3]
            if str(value).strip()
            and len(str(value).strip()) <= 45
            and not any(
                marker in str(value)
                for marker in (
                    "適合",
                    "有效",
                    "使用後",
                    "肌膚",
                    "質地",
                    "主打",
                    "解決",
                    "呈現",
                )
            )
        )
        if ingredient_text:
            reply += f"- **重點成分：** {_trim_to_sentence(ingredient_text, 72)}\n"

        if price not in {None, ""}:
            reply += f"- **價格：** NT${price}{budget_tag}\n"

        sources = product.get("sources") or []
        for source in sources[:1]:
            if not isinstance(source, dict):
                continue
            source_url = str(source.get("url") or "").strip()
            if source_url.startswith(("https://", "http://")):
                reply += f"- [查看商品資料]({source_url})\n"

    # =====================================================
    # 注意事項
    # =====================================================

    if warnings:
        warning_text = "；".join(str(item) for item in warnings[:2] if item)

        if warning_text:
            reply += f"\n**共同留意：** {warning_text}\n"

    reply += "\n想改價格、質地或品牌，直接說要改哪一項就好。"

    protected_terms = [
        str(product.get(key) or "").strip()
        for product in products
        if isinstance(product, dict)
        for key in ("name", "brand")
    ]
    return clean_ingredient_display(reply, protected_terms)
