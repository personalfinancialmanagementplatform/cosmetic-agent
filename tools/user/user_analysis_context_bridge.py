"""Fail-open bridge between Root Agent, UserAnalysisAgent and Product Agent.

This module is deliberately a side channel: failures in MongoDB or in the
analysis model are logged and converted to an empty context, so the existing
Root Agent routing and product recommendation flow can continue unchanged.
"""

from __future__ import annotations

import re
from typing import Any


CUSTOMER_TYPE_LABELS = {
    "hesitant_decision_maker": "猶豫決策型",
    "ingredient_researcher": "成分研究型",
    "price_sensitive": "價格敏感型",
    "review_dependent": "評價依賴型",
    "brand_oriented": "品牌導向型",
    "explorer": "探索嘗鮮型",
    "function_oriented": "功效導向型",
    "impulse_buyer": "衝動購買型",
}


TYPE_RANKING_WEIGHTS = {
    "hesitant_decision_maker": {
        "safety_score": 0.25,
        "price_value_score": 0.20,
        "review_score": 0.30,
        "ingredient_match_score": 0.20,
        "brand_score": 0.05,
    },
    "ingredient_researcher": {
        "safety_score": 0.30,
        "price_value_score": 0.10,
        "review_score": 0.10,
        "ingredient_match_score": 0.45,
        "brand_score": 0.05,
    },
    "price_sensitive": {
        "safety_score": 0.15,
        "price_value_score": 0.50,
        "review_score": 0.10,
        "ingredient_match_score": 0.20,
        "brand_score": 0.05,
    },
    "review_dependent": {
        "safety_score": 0.15,
        "price_value_score": 0.10,
        "review_score": 0.50,
        "ingredient_match_score": 0.20,
        "brand_score": 0.05,
    },
    "brand_oriented": {
        "safety_score": 0.15,
        "price_value_score": 0.10,
        "review_score": 0.10,
        "ingredient_match_score": 0.20,
        "brand_score": 0.45,
    },
    "explorer": {
        "safety_score": 0.15,
        "price_value_score": 0.15,
        "review_score": 0.15,
        "ingredient_match_score": 0.35,
        "brand_score": 0.20,
    },
    "function_oriented": {
        "safety_score": 0.25,
        "price_value_score": 0.10,
        "review_score": 0.10,
        "ingredient_match_score": 0.45,
        "brand_score": 0.10,
    },
    "impulse_buyer": {
        "safety_score": 0.20,
        "price_value_score": 0.30,
        "review_score": 0.10,
        "ingredient_match_score": 0.25,
        "brand_score": 0.15,
    },
}


def _unique(values: Any) -> list[str]:
    if not isinstance(values, (list, tuple, set)):
        return []
    result: list[str] = []
    for value in values:
        text = str(value or "").strip()
        if text and text not in result:
            result.append(text)
    return result


def _normalized_weights(value: Any, customer_type: str) -> dict[str, float]:
    keys = (
        "safety_score",
        "price_value_score",
        "review_score",
        "ingredient_match_score",
        "brand_score",
    )
    supplied = value if isinstance(value, dict) else {}
    weights: dict[str, float] = {}
    for key in keys:
        try:
            weights[key] = max(float(supplied.get(key, 0)), 0.0)
        except (TypeError, ValueError):
            weights[key] = 0.0

    if sum(weights.values()) <= 0:
        weights = dict(TYPE_RANKING_WEIGHTS.get(customer_type, {}))

    total = sum(weights.values())
    if total <= 0:
        return {}
    return {key: round(weights.get(key, 0.0) / total, 4) for key in keys}


class UserAnalysisContextBridge:
    """Collect behavior and expose a small, safe personalization context."""

    ANALYZE_EVERY = 3

    def __init__(self, user_id: str, conversation_id: str = "default") -> None:
        self.user_id = str(user_id or "anonymous").strip() or "anonymous"
        self.conversation_id = str(conversation_id or "default").strip() or "default"
        self._attempted_event_count = -1

    @property
    def enabled(self) -> bool:
        return self.user_id != "anonymous"

    @staticmethod
    def _db():
        from database.cosmetic_db_router import db_router

        return db_router

    def _latest_quiz(self) -> dict[str, Any]:
        try:
            from tools.user.quiz_analysis_tool import get_latest_quiz_result

            payload = get_latest_quiz_result(self.user_id)
            result = payload.get("result") if isinstance(payload, dict) else None
            return result if isinstance(result, dict) else {}
        except Exception:
            return {}

    def _events(self) -> list[dict[str, Any]]:
        cursor = self._db()["user_behavior_events"].find(
            {"user_id": self.user_id}
        ).sort("occurred_at", 1).limit(100)
        return [dict(event) for event in cursor]

    def _synthetic_quiz_event(self, quiz: dict[str, Any]) -> dict[str, Any]:
        if not quiz:
            return {}
        return {
            "event_type": "quiz_completed",
            "event_source": "quiz",
            "signal_type": "explicit",
            "confidence": quiz.get("confidence", 0.7),
            "context_scope": "long_term",
            "target_person": "self",
            "metadata": {
                "quiz_scores": quiz.get("scores", {}),
                "quiz_primary_type": quiz.get("primary_type"),
                "quiz_secondary_type": quiz.get("secondary_type"),
                "quiz_confidence": quiz.get("confidence", 0),
            },
            "occurred_at": quiz.get("completed_at"),
        }

    def _read_context(self, basic_profile: dict[str, Any] | None = None) -> dict[str, Any]:
        profile = basic_profile if isinstance(basic_profile, dict) else {}
        quiz = self._latest_quiz()
        db = self._db()
        customer_doc = db["customer_type_profiles"].find_one(
            {"user_id": self.user_id}
        ) or {}
        preference_doc = db["user_preference_profiles"].find_one(
            {"user_id": self.user_id}
        ) or {}
        summary_doc = db["behavior_summaries"].find_one(
            {"user_id": self.user_id}
        ) or {}

        preference = preference_doc.get("profile") or {}
        summary = summary_doc.get("summary") or {}
        analyzed_count = int(summary.get("total_event_count", 0) or 0)

        # The verified quiz/profile remains the cold-start source. Once at least
        # three real behavior signals exist, UserAnalysisAgent may refine it.
        cold_start_type = str(
            profile.get("customerType")
            or quiz.get("primary_type")
            or ""
        ).strip()
        analyzed_type = str(customer_doc.get("primary_type") or "").strip()
        customer_type = (
            analyzed_type if analyzed_type and analyzed_count >= self.ANALYZE_EVERY
            else cold_start_type or analyzed_type
        )

        return {
            "enabled": bool(customer_type),
            "has_analysis_profile": bool(
                customer_doc and preference_doc.get("profile")
            ),
            "customer_type": customer_type,
            "customer_type_label": CUSTOMER_TYPE_LABELS.get(
                customer_type, customer_type
            ),
            "confidence": float(
                preference.get("profile_confidence")
                or customer_doc.get("confidence")
                or quiz.get("confidence")
                or 0
            ),
            "ranking_weights": _normalized_weights(
                preference.get("ranking_weights"), customer_type
            ),
            "preferred_brands": _unique(summary.get("preferred_brands")),
            "avoided_brands": _unique(summary.get("avoided_brands")),
            "preferred_effects": _unique(summary.get("preferred_effects")),
            "avoid_ingredients": _unique(summary.get("avoid_ingredients")),
            "preferred_price_range": summary.get("preferred_price_range") or {},
            "recommendation_style": (
                preference.get("presentation_strategy") or {}
            ).get("recommendation_style", ""),
            "analyzed_event_count": analyzed_count,
        }

    def refresh(
        self,
        basic_profile: dict[str, Any] | None = None,
        analyze_if_needed: bool = False,
        force: bool = False,
    ) -> dict[str, Any]:
        if not self.enabled:
            return {}
        try:
            if analyze_if_needed:
                events = self._events()
                quiz = self._latest_quiz()
                if quiz and not any(e.get("event_type") == "quiz_completed" for e in events):
                    events.append(self._synthetic_quiz_event(quiz))

                current = self._read_context(basic_profile)
                analyzed_count = int(current.get("analyzed_event_count", 0) or 0)
                has_cold_start = bool(
                    (basic_profile or {}).get("customerType")
                    or quiz.get("primary_type")
                )
                should_run = bool(events) and (
                    force
                    or (
                        not current.get("has_analysis_profile")
                        and (has_cold_start or len(events) >= self.ANALYZE_EVERY)
                    )
                    or len(events) - analyzed_count >= self.ANALYZE_EVERY
                )
                if should_run and len(events) != self._attempted_event_count:
                    self._attempted_event_count = len(events)
                    from agents.user_analysis.user_analysis_agent import UserAnalysisAgent

                    result = UserAnalysisAgent().run(self.user_id, events)
                    if not result.get("ok"):
                        print(f"[USER_ANALYSIS] 分析失敗，沿用既有排序：{result.get('error', '')}")

            return self._read_context(basic_profile)
        except Exception as error:
            print(f"[USER_ANALYSIS] 載入失敗，略過個人化：{error}")
            return {}

    def record_intent(self, intent: Any, source_text: str = "") -> None:
        if not self.enabled:
            return
        try:
            intent_type = str(getattr(getattr(intent, "intent_type", ""), "value", ""))
            raw_query = str(source_text or getattr(intent, "raw_query", "") or "")
            budget = str(getattr(intent, "budget_range", "") or "")
            price_numbers = re.findall(r"\d+(?:\.\d+)?", budget)
            brands = _unique(getattr(intent, "brand_preference", []))
            concerns = _unique(getattr(intent, "concern", []))
            category_obj = getattr(intent, "product_category", "")
            category = str(getattr(category_obj, "value", category_obj) or "")
            if category == "不明":
                category = ""

            if "評價" in raw_query or "口碑" in raw_query:
                event_type = "review_question_asked"
            elif "成分" in raw_query:
                event_type = "ingredient_question_asked"
            elif any(word in raw_query for word in ("安全", "刺激", "敏感肌能", "適合我")):
                event_type = "safety_question_asked"
            elif intent_type == "price_comparison" or "價格" in raw_query:
                event_type = "price_question_asked"
            elif brands:
                event_type = "brand_preference_expressed"
            elif price_numbers:
                event_type = "price_constraint_expressed"
            elif intent_type in {
                "find_product", "recommendation", "symptom_solving", "price_comparison"
            }:
                event_type = "product_search_requested"
            else:
                return

            from tools.user.behavior_event_tool import record_behavior_event

            record_behavior_event(self.user_id, {
                "event_type": event_type,
                "event_source": "conversation",
                "signal_type": "inferred",
                "confidence": 0.8,
                "session_id": self.conversation_id,
                "intent": intent_type,
                "agent_name": "root_agent",
                "context_scope": "session",
                "target_person": "self",
                "category": category or None,
                "preferred_effects": concerns,
                "skin_concerns": concerns,
                "preferred_brands": brands,
                "price_max": float(price_numbers[-1]) if price_numbers else None,
                "source_text": raw_query,
            })
        except Exception as error:
            print(f"[USER_ANALYSIS] 行為記錄失敗，不影響本輪：{error}")

    def record_rank_feedback(self, message: str, products: list[dict[str, Any]]) -> None:
        if not self.enabled:
            return
        try:
            text = str(message or "").strip()
            reason = "other"
            if any(word in text for word in ("貴", "便宜", "價格", "預算")):
                reason = "too_expensive"
            elif "成分" in text:
                reason = "ingredient_concern"
            elif "品牌" in text:
                reason = "brand_not_preferred"
            elif any(word in text for word in ("功效", "效果", "需求")):
                reason = "effect_not_matched"
            elif any(word in text for word in ("評價", "口碑")):
                reason = "review_not_convincing"

            from tools.user.behavior_event_tool import record_behavior_event

            record_behavior_event(self.user_id, {
                "event_type": "recommendation_feedback",
                "event_source": "feedback",
                "signal_type": "explicit",
                "confidence": 1.0,
                "session_id": self.conversation_id,
                "agent_name": "root_agent",
                "context_scope": "long_term",
                "target_person": "self",
                "product_ids": [p.get("id") for p in products if p.get("id")],
                "feedback_type": "refine",
                "feedback_reason": reason,
                "source_text": text,
            })
        except Exception as error:
            print(f"[USER_ANALYSIS] 排序回饋記錄失敗，不影響本輪：{error}")

    @staticmethod
    def build_prompt_context(context: dict[str, Any]) -> str:
        if not context or not context.get("customer_type"):
            return ""
        items = [f"消費人格：{context.get('customer_type_label')}"]
        if context.get("preferred_brands"):
            items.append("偏好品牌：" + "、".join(context["preferred_brands"]))
        if context.get("avoided_brands"):
            items.append("避開品牌：" + "、".join(context["avoided_brands"]))
        if context.get("preferred_effects"):
            items.append("常見功效偏好：" + "、".join(context["preferred_effects"]))
        return (
            "【消費偏好分析】\n"
            + "\n".join(f"- {item}" for item in items)
            + "\n僅作推薦排序與說明的輔助；本輪明確需求、預算與安全限制優先。"
        )
