"""Deterministic clarification questions and navigation action normalization."""

from typing import Optional
from schemas.intent import IntentParseResult
from tools.agent.clarification_tool import (
    QuickReply,
    SKIN_TYPE_REPLIES,
    CONCERN_REPLIES,
    CATEGORY_REPLIES,
)


class ClarificationMixin:
    @staticmethod
    def _annotate_skin_quick_replies(replies: list | None) -> list:
        annotated = []
        for item in replies or []:
            if not isinstance(item, dict):
                annotated.append(item)
                continue
            entry = dict(item)
            value = str(entry.get("value") or "").strip().lower()
            if value in {"confirm_yes", "確認", "確定", "是", "對", "好", "ok", "yes"}:
                entry["action"] = "record_confirm"
            elif value in {
                "edit_skin_record",
                "修改",
                "我想改一下",
                "重新修改",
                "重新填寫",
            }:
                entry["action"] = "record_correction"
            elif value in {"取消", "算了", "停止", "離開", "cancel"}:
                entry["action"] = "cancel"
            elif value in {"1", "2", "3", "4", "5"}:
                entry["action"] = "record_severity"
            annotated.append(entry)
        return annotated

    def _skin_label(self, skin: str) -> str:
        mapping = {
            "oily": "油性肌",
            "dry": "乾性肌",
            "combination": "混合肌",
            "sensitive": "敏感肌",
            "normal": "中性肌",
            "unknown": "各膚質",
        }
        return mapping.get(skin, skin)

    def _normalize_clarification_answer(
        self,
        dimension: str,
        user_input: str,
    ) -> Optional[str]:
        text = (user_input or "").strip()
        if text in ("skip", "跳過", "⏭️ 跳過"):
            return "skip"

        aliases = {
            "skin_type": {
                "油性肌": "oily",
                "油肌": "oily",
                "oily": "oily",
                "乾性肌": "dry",
                "乾肌": "dry",
                "dry": "dry",
                "混合肌": "combination",
                "混合性肌膚": "combination",
                "combination": "combination",
                "敏感肌": "sensitive",
                "敏感性肌膚": "sensitive",
                "sensitive": "sensitive",
                "中性肌": "normal",
                "一般膚質": "normal",
                "normal": "normal",
            },
            "concern": {
                "痘痘": "抗痘",
                "粉刺": "抗痘",
                "抗痘": "抗痘",
                "毛孔": "毛孔",
                "乾燥": "保濕",
                "保濕": "保濕",
                "泛紅": "舒敏",
                "敏感": "舒敏",
                "舒緩": "舒緩",
                "出油": "控油",
                "控油": "控油",
                "暗沉": "透亮",
                "美白": "美白",
                "淡斑": "淡斑",
                "皺紋": "抗皺",
            },
            "product_category": {
                "洗面乳": "洗面乳",
                "化妝水": "化妝水",
                "面膜": "面膜",
                "精華": "精華液",
                "精華液": "精華液",
                "乳液": "乳液",
                "乳液/乳霜": "乳液",
                "乳霜": "乳霜",
                "保濕棉片": "保濕棉片",
                "防曬": "防曬乳",
                "防曬乳": "防曬乳",
            },
        }

        topic_switch_markers = (
            "換個問題",
            "另外想問",
            "順便問",
            "是什麼",
            "有什麼作用",
            "如何使用",
            "怎麼使用",
            "幫我比較",
            "哪個比較",
            "多少錢",
            "分享使用心得",
            "記錄膚況",
            "膚況紀錄",
        )
        if any(marker in text for marker in topic_switch_markers):
            return None

        dimension_aliases = aliases.get(dimension, {})
        if dimension == "concern" and text:
            return text
        if text in dimension_aliases:
            return dimension_aliases[text]
        for label, value in dimension_aliases.items():
            if label in text:
                return value
        return None

    def _next_missing_dimension(self) -> Optional[str]:
        intent = self.state.intent
        if intent.skin_type.value == "unknown" and not self.state.skin_type_skipped:
            return "skin_type"
        if not intent.concern:
            return "concern"
        if intent.product_category.value == "不明":
            return "product_category"
        return None

    def _ask_clarification(self, dimension: str) -> dict:
        questions = {
            "routing": (
                "想先確認一下：您現在主要想找產品、處理肌膚狀況、了解成分用法、比較產品，還是分享使用心得？",
                [
                    QuickReply(
                        label="🔎 找適合產品",
                        value="我想找適合的保養品",
                    ),
                    QuickReply(
                        label="🧴 改善肌膚狀況",
                        value="我想改善目前的肌膚問題",
                    ),
                    QuickReply(
                        label="💡 詢問成分用法",
                        value="我想了解保養成分或使用方式",
                    ),
                    QuickReply(label="⚖️ 比較產品", value="我想比較保養品"),
                    QuickReply(label="✍️ 分享使用心得", value="我想分享產品使用心得"),
                ],
            ),
            "skin_type": (
                "請問您是什麼膚質呢？選擇後我可以幫您推薦最適合的保養品！",
                SKIN_TYPE_REPLIES,
            ),
            "concern": (
                "您最想改善哪個肌膚問題呢？",
                CONCERN_REPLIES,
            ),
            "product_category": (
                "您想找哪種類型的保養品呢？",
                CATEGORY_REPLIES,
            ),
        }
        question_text, quick_replies = questions[dimension]
        self.state.is_waiting_clarification = True
        self.state.clarify_dimension = dimension
        self.state.add_turn("assistant", question_text)
        self._log("STEP", f"追問維度：{dimension}")
        return {
            "reply": question_text,
            "quick_replies": [
                {"label": qr.label, "value": qr.value} for qr in quick_replies
            ],
            "intent": self.state.intent.model_dump(),
            "stage": f"clarification_{dimension}",
        }

    def _get_cycle_replies(
        self,
        intent: IntentParseResult,
        include_more: bool = True,
    ) -> list:
        return [
            {
                "label": "調整推薦條件",
                "value": "cycle_change_condition",
                "action": "change_condition",
            },
            {
                "label": "我要記錄膚況",
                "value": "cycle_skin_tracking",
                "action": "skin_tracking",
            },
        ]

    def _normalize_cycle_action(self, user_input: str) -> Optional[str]:
        value = (user_input or "").strip()
        if value == "cycle_rank_feedback":
            return "cycle_change_condition"
        if value.startswith("cycle_"):
            return value

        aliases = {
            "看更多": "cycle_more",
            "看更多商品": "cycle_more",
            "換一批": "cycle_replace_batch",
            "下一批": "cycle_replace_batch",
            "不要重複": "cycle_replace_batch",
            "再多給我幾個": "cycle_more",
            "再多幾個": "cycle_more",
            "更換商品類型": "cycle_change_category",
            "換品類": "cycle_change_category",
            "換個品類": "cycle_change_category",
            "換商品類別": "cycle_change_category",
            "調整推薦條件": "cycle_change_condition",
            "調整條件": "cycle_change_condition",
            "排序不對，幫我調整": "cycle_change_condition",
            "換搜尋條件": "cycle_change_condition",
            "重新搜尋": "cycle_change_condition",
        }
        if value in {"skip", "跳過"}:
            return "cycle_stale_skip"

        if self.state.intent:
            category = self.state.intent.product_category.value
            if category and category != "不明" and value == f"換個{category}":
                return "cycle_more"

        return aliases.get(value)
