"""Deterministic routing for obvious, high-risk dialogue cases.

This module intentionally contains no model call.  It handles only requests
whose destination must not depend on a probabilistic intent decision; all
other messages continue through the existing intent parser.
"""

from __future__ import annotations

import re
from typing import Optional, TypedDict


class DialogueRoute(TypedDict):
    route: str
    reason: str


_INTERNAL_PREFIXES = ("__", "cycle_", "confirm_")

_SOCIAL_ONLY_TERMS = {
    "嗨",
    "嗨嗨",
    "哈囉",
    "哈啰",
    "你好",
    "您好",
    "早安",
    "午安",
    "晚安",
    "在嗎",
    "有人嗎",
    "hi",
    "hello",
    "hey",
    "謝謝",
    "感謝",
    "謝啦",
    "好的",
    "了解",
    "ok",
    "okay",
}

_INCOMPLETE_ONLY_TERMS = {
    "嗯",
    "呃",
    "那個",
    "就是",
    "我想",
    "我想要",
    "我最近",
    "最近",
    "我的皮膚",
    "我的膚況",
    "想問",
    "想問一下",
    "請問",
    "因為",
    "可是",
    "但是",
    "如果",
    "然後",
    "所以",
    "可以幫我",
    "能不能幫我",
    "我有點",
    "最近有點",
    "我不知道怎麼說",
}

_INCOMPLETE_ENDINGS = (
    "我想",
    "我想要",
    "想問",
    "想問一下",
    "請問",
    "因為",
    "可是",
    "但是",
    "如果",
    "然後",
    "所以",
    "可以幫我",
    "能不能幫我",
    "我有點",
    "最近有點",
)

_EMERGENCY_CUES = (
    "呼吸困難",
    "喘不過氣",
    "吸不到氣",
    "無法呼吸",
    "呼吸不了",
    "喉嚨腫",
    "喉頭腫",
    "舌頭腫",
    "嘴唇腫",
)

_NEGATION_PATTERN = re.compile(
    r"(?:沒有|並沒有|並無|無|未|不是|不會|否認).{0,5}$"
)

_RECORD_TERMS = (
    "記錄",
    "紀錄",
    "追蹤",
    "存下",
    "保存",
    "登記",
)

_SKIN_TERMS = (
    "膚",
    "皮膚",
    "臉",
    "痘",
    "粉刺",
    "泛紅",
    "紅腫",
    "乾燥",
    "出油",
    "脫皮",
    "刺痛",
    "發癢",
    "毛孔",
    "黑頭",
)

_PRODUCT_TERMS = (
    "產品",
    "商品",
    "保養品",
    "洗面乳",
    "乳霜",
    "乳液",
    "精華",
    "防曬",
    "面膜",
    "化妝水",
    "推薦",
    "購買",
    "哪一款",
    "比較",
    "預算",
    "價格",
)

_VAGUE_SKIN_PHRASES = (
    "皮膚怪怪的",
    "膚況怪怪的",
    "皮膚不太對",
    "膚況不太對",
    "膚況不太好",
    "皮膚有點問題",
    "膚況有點問題",
)

_SYMPTOM_TERMS = (
    "泛紅",
    "紅腫",
    "脫皮",
    "刺痛",
    "發癢",
    "很癢",
    "乾燥",
    "很乾",
    "乾乾的",
    "爆痘",
    "長痘",
    "粉刺",
    "灼熱",
    "疼痛",
    "過敏",
    "色素沉澱",
    "出油",
    "很油",
    "油油的",
    "毛孔",
)

_KNOWLEDGE_TERMS = (
    "a酸",
    "a醇",
    "水楊酸",
    "果酸",
    "壬二酸",
    "維他命c",
    "維生素c",
    "神經醯胺",
    "菸鹼醯胺",
    "玻尿酸",
    "視黃醇",
    "成分",
)

_CONSULT_TERMS = (
    "怎麼辦",
    "為什麼",
    "怎麼處理",
    "如何改善",
    "能不能用",
    "可以用嗎",
    "副作用",
    "功用",
    "是什麼",
    "怎麼用",
    "一起用",
)

_RECALL_SCOPE_TERMS = (
    "本對話",
    "這個對話",
    "這段對話",
)

_RECALL_QUESTION_TERMS = (
    "先前",
    "之前",
    "剛才",
    "說過",
    "提過",
    "記得",
    "測試代號",
)

_RECALL_NOISE_TERMS = (
    "本對話",
    "這個對話",
    "這段對話",
    "先前",
    "之前",
    "剛才",
    "明確",
    "曾經",
    "曾",
    "說過",
    "提過",
    "記得",
    "只根據",
    "陳述",
    "回答",
    "若沒有",
    "如果沒有",
    "就說",
    "什麼",
    "是否",
    "哪一",
)

_USER_HISTORY_PREFIX = "使用者先前訊息："


def _normalize(text: str) -> str:
    return re.sub(r"[\s，,。.!！?？、；;：:～~…]+", "", text).lower()


def _is_social_only(text: str) -> bool:
    """Match a complete social turn, never a greeting plus a real request."""
    return _normalize(text) in _SOCIAL_ONLY_TERMS


def _looks_incomplete(text: str) -> bool:
    """Catch short abandoned utterances before they reach intent inference."""
    normalized = _normalize(text)
    if normalized in _INCOMPLETE_ONLY_TERMS:
        return True
    if len(normalized) > 16:
        return False
    return any(normalized.endswith(ending) for ending in _INCOMPLETE_ENDINGS)


def _has_non_negated_emergency(text: str) -> bool:
    for cue in _EMERGENCY_CUES:
        for match in re.finditer(re.escape(cue), text):
            prefix = text[max(0, match.start() - 10):match.start()]
            if not _NEGATION_PATTERN.search(prefix):
                return True
    return False


def _is_explicit_conversation_recall(text: str) -> bool:
    normalized = _normalize(text)
    scoped = any(term in normalized for term in _RECALL_SCOPE_TERMS)
    question_form = any(
        term in normalized
        for term in ("嗎", "什麼", "哪", "是否", "有沒有", "是不是")
    ) or any(mark in text for mark in ("?", "？"))
    return (
        (scoped and _looks_like_recall_question(text))
        or ("測試代號" in normalized and question_form)
    )


def _looks_like_recall_question(text: str) -> bool:
    normalized = _normalize(text)
    recall_word = any(
        term in normalized
        for term in _RECALL_QUESTION_TERMS
    )
    question_form = any(
        term in normalized
        for term in ("嗎", "什麼", "哪", "是否", "有沒有", "是不是")
    ) or any(mark in text for mark in ("?", "？"))
    return recall_word and question_form


def _topic_bigrams(text: str) -> set[str]:
    normalized = _normalize(text)
    for term in _RECALL_NOISE_TERMS:
        normalized = normalized.replace(term, "")
    normalized = re.sub(r"[^0-9a-z\u4e00-\u9fff]+", "", normalized)
    return {
        normalized[index:index + 2]
        for index in range(max(0, len(normalized) - 1))
    }


def conversation_recall_reply(
    text: str,
    history_context: str,
) -> Optional[str]:
    """Answer explicit same-conversation recall without another model call."""
    raw = (text or "").strip()
    if not raw or not _is_explicit_conversation_recall(raw):
        return None

    prior_messages = []
    for line in (history_context or "").splitlines():
        stripped = line.strip()
        if not stripped.startswith(_USER_HISTORY_PREFIX):
            continue
        message = stripped[len(_USER_HISTORY_PREFIX):].strip()
        if not message or _looks_like_recall_question(message):
            continue
        prior_messages.append(message)

    query_terms = _topic_bigrams(raw)
    ranked = sorted(
        (
            (len(query_terms & _topic_bigrams(message)), index, message)
            for index, message in enumerate(prior_messages)
        ),
        reverse=True,
    )
    if ranked and ranked[0][0] >= 2:
        statement = ranked[0][2][:300]
        return f"你在本對話中曾說：「{statement}」"

    return "本對話沒有提過。"


def classify_dialogue_route(text: str) -> Optional[DialogueRoute]:
    """Return a deterministic route only when the request is unambiguous."""
    raw = (text or "").strip()
    if not raw or raw.lower().startswith(_INTERNAL_PREFIXES):
        return None

    normalized = _normalize(raw)

    if _has_non_negated_emergency(normalized):
        return {"route": "emergency", "reason": "airway_or_angioedema"}

    if _is_social_only(raw):
        return {"route": "small_talk", "reason": "social_only"}

    if _looks_incomplete(raw):
        return {"route": "incomplete", "reason": "unfinished_utterance"}

    has_record = any(term in normalized for term in _RECORD_TERMS)
    has_skin = any(term in normalized for term in _SKIN_TERMS)
    has_product = any(term in normalized for term in _PRODUCT_TERMS)

    if has_record and has_skin and has_product:
        return {"route": "multi_intent", "reason": "record_and_product"}

    if has_record and has_skin:
        return {"route": "skin_record", "reason": "explicit_skin_record"}

    has_symptom = any(term in normalized for term in _SYMPTOM_TERMS)
    if (
        any(phrase in normalized for phrase in _VAGUE_SKIN_PHRASES)
        and not has_symptom
    ):
        return {"route": "clarify", "reason": "vague_skin_request"}

    has_knowledge = any(term in normalized for term in _KNOWLEDGE_TERMS)
    has_consult = any(term in normalized for term in _CONSULT_TERMS)
    if not has_product and (has_symptom or (has_knowledge and has_consult)):
        return {"route": "skin_consult", "reason": "clear_skin_consult"}

    return None
