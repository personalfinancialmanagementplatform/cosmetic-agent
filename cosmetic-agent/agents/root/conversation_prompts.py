"""Deterministic turn normalization, confirmation and intent refinement."""

import re
from schemas.intent import IntentParseResult, IntentType


def _needs_summary_confirmation(user_input, intent):
    return (
        len(user_input) > 40
        and intent.routing_confidence >= 0.5
        and intent.ambiguity_score < 0.7
        and intent.intent_type
        not in {
            IntentType.FIND_PRODUCT,
            IntentType.RECOMMENDATION,
            IntentType.PRICE_COMPARISON,
        }
    )


def _explicit_skin_consult_intent(query: str) -> IntentParseResult:
    # The API already chose skin consultation, so a second model classification is redundant.
    return IntentParseResult(
        intent_type=IntentType.SYMPTOM_SOLVING,
        raw_query=query,
        ambiguity_score=0.0,
        routing_confidence=1.0,
        task_completeness=1.0,
    )


def _build_confirm_message(pain_gain: dict, intent: IntentParseResult) -> str:
    """根據 Pain & Gain 分析結果，產出需求確認訊息"""
    skin_map = {
        "oily": "油性肌",
        "dry": "乾性肌",
        "sensitive": "敏感肌",
        "combination": "混合肌",
        "normal": "中性肌",
        "unknown": "尚待確認",
    }
    skin_label = skin_map.get(intent.skin_type.value, "尚待確認")
    concerns_str = (
        "、".join(intent.concern)
        if intent.concern
        else pain_gain.get("key_concerns", [])
    )
    if isinstance(concerns_str, list):
        concerns_str = "、".join(concerns_str)

    msg = "讓我確認一下您的需求 🌸\n\n"
    if pain_gain.get("pain"):
        msg += f"😟 您的困擾：{pain_gain['pain']}\n"
    if pain_gain.get("gain"):
        msg += f"✨ 您希望達到：{pain_gain['gain']}\n"
    msg += f"💆 膚質：{skin_label}\n"
    if concerns_str:
        msg += f"🎯 主要訴求：{concerns_str}\n"
    if pain_gain.get("budget_hint"):
        msg += f"💰 預算：{pain_gain['budget_hint']}\n"
    if pain_gain.get("special_notes"):
        msg += f"📝 特別注意：{pain_gain['special_notes']}\n"

    msg += "\n這樣理解正確嗎？\n還是有什麼需要補充或調整的？"
    return msg


_CONFIRM_FILLER_TOKENS = (
    "啊",
    "喔",
    "哦",
    "呀",
    "吧",
    "耶",
    "了",
    "的",
    "嗯",
    "啦",
    "呢",
    "唷",
)

_CONFIRM_AFFIRMATIVE_TOKENS = tuple(
    sorted(
        (
            "對",
            "對的",
            "對啊",
            "是",
            "是的",
            "好",
            "好的",
            "好啊",
            "確認",
            "沒錯",
            "沒問題",
            "正確",
            "可以",
            "就是",
            "就是這樣",
            "這樣",
            "就這樣",
            "下一步",
            "繼續",
            "謝謝",
            "謝",
            "麻煩了",
            "麻煩你",
            "ok",
            "okay",
            "yes",
            "yep",
            *_CONFIRM_FILLER_TOKENS,
        ),
        key=len,
        reverse=True,
    )
)

_CONFIRM_REJECT_TOKENS = tuple(
    sorted(
        (
            "不是",
            "不對",
            "不好",
            "不用",
            "不要",
            "錯",
            "錯了",
            "否",
            "no",
            "nope",
            "需要調整",
            "要調整",
            "調整",
            "修改",
            "重來",
            *_CONFIRM_FILLER_TOKENS,
        ),
        key=len,
        reverse=True,
    )
)


def _normalize_confirm_reply(reply: str) -> str:
    return re.sub(r"[\W_]+", "", (reply or "").lower())


def _consists_of(text: str, tokens: tuple[str, ...]) -> bool:
    if not text:
        return False
    while text:
        token = next((t for t in tokens if text.startswith(t)), None)
        if token is None:
            return False
        text = text[len(token) :]
    return True


def _is_confirmation(reply: str) -> bool:
    text = _normalize_confirm_reply(reply)
    if text in ("confirmyes", "next"):
        return True
    return not text.startswith("confirm") and _consists_of(
        text, _CONFIRM_AFFIRMATIVE_TOKENS
    )


def _is_bare_rejection(reply: str) -> bool:
    text = _normalize_confirm_reply(reply)
    return text == "confirmno" or _consists_of(text, _CONFIRM_REJECT_TOKENS)


def _clean_internal_user_message(value: str) -> str:
    """
    移除只供 Root Agent 分流使用的內部標記。
    這個標記不能寫入 GetZep、對話標題或前端紀錄。
    """
    message = str(value or "").strip()

    internal_prefixes = ("__knowledge_consult__:",)

    for prefix in internal_prefixes:
        if message.startswith(prefix):
            return message[len(prefix) :].strip()

    return message


def _is_product_refinement_query(value: str) -> bool:
    """Recognise a follow-up that refines an existing product result set."""
    text = str(value or "").strip().lower()
    brand_refinement = any(term in text for term in ("品牌", "牌子", "大牌")) and any(
        term in text
        for term in (
            "比較有名",
            "比較知名",
            "更有名",
            "更知名",
            "知名一點",
            "大牌一點",
            "有名的品牌",
            "有名的牌子",
            "更多",
            "其他",
            "換",
            "再給我",
        )
    )
    constraint_refinement = any(
        term in text
        for term in (
            "再便宜",
            "便宜一點",
            "清爽一點",
            "不要太厚重",
            "不要厚重",
            "不黏",
            "其他款",
            "更多款",
            "再給我",
            "換一款",
            "換一批",
            "換成",
            "改成",
        )
    )
    return brand_refinement or constraint_refinement


def _wants_new_product_batch(value: str) -> bool:
    text = str(value or "").strip().lower()
    return any(term in text for term in ("更多", "其他", "換", "再給我", "另一"))


def _merge_product_refinement_intent(
    previous: IntentParseResult,
    current: IntentParseResult,
    user_input: str,
) -> IntentParseResult:
    """Carry hard constraints forward without carrying an old brand restriction."""
    previous_data = previous.model_dump()
    current_data = current.model_dump()
    raw_query = str(user_input or "")
    unlimited_budget = any(
        marker in raw_query
        for marker in (
            "價格不限",
            "價錢不限",
            "預算不限",
            "不限預算",
            "沒有預算限制",
            "不設預算",
        )
    )

    if current_data.get("skin_type") in {None, "", "unknown"}:
        current_data["skin_type"] = previous_data.get("skin_type", "unknown")
    if not current_data.get("concern"):
        current_data["concern"] = list(previous_data.get("concern") or [])

    current_category = current_data.get("product_category")
    category_inherited = current_category in {None, "", "不明"}
    if category_inherited:
        current_data["product_category"] = previous_data.get("product_category", "不明")

    if not unlimited_budget and not current_data.get("budget_range"):
        current_data["budget_range"] = previous_data.get("budget_range")
    for field in ("texture_preference",):
        if field in current_data and current_data.get(field) in {
            None,
            "",
            "unknown",
            "不明",
        }:
            current_data[field] = previous_data.get(field, current_data.get(field))

    query_expansion = list(current_data.get("query_expansion") or [])
    if category_inherited:
        query_expansion = (
            list(previous_data.get("query_expansion") or []) + query_expansion
        )
    query_expansion.append(raw_query)
    current_data["query_expansion"] = list(
        dict.fromkeys(
            str(item).strip() for item in query_expansion if str(item).strip()
        )
    )
    current_data["intent_type"] = "find_product"
    current_data["raw_query"] = raw_query
    return IntentParseResult(**current_data)
