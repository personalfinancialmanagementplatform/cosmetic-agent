"""
Root Agent Orchestrator
負責：
1. 接收使用者輸入
2. 呼叫 intent_parser 解析意圖
3. 判斷是否需要 clarification
4. 根據意圖類型分派後續流程
5. 管理多輪對話狀態
"""
import json
from typing import Optional
from dotenv import load_dotenv

from tools.intent_parser import parse_intent
from tools.clarification_tool import (
    get_clarification,
    SKIN_TYPE_REPLIES,
    CONCERN_REPLIES,
    CATEGORY_REPLIES,
)
from schemas.intent import IntentParseResult, IntentType

load_dotenv()

AMBIGUITY_THRESHOLD = 0.7


class ConversationState:
    def __init__(self):
        self.intent: Optional[IntentParseResult] = None
        self.clarify_dimension: str = ""
        self.is_waiting_clarification: bool = False
        self.skin_type_skipped: bool = False
        self.history: list = []
        self.turn_count: int = 0

    def add_turn(self, role: str, content: str):
        self.history.append({"role": role, "content": content})
        if role == "user":
            self.turn_count += 1

    def reset(self):
        self.__init__()


class RootAgentOrchestrator:

    def __init__(self, model: str = "openai/taide-12b"):
        self.model = model
        self.state = ConversationState()

    def _log(self, stage: str, message: str):
        print(f"[{stage}] {message}")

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

    def _update_intent(self, dimension: str, value: str):
        current = self.state.intent.model_dump()

        if dimension == "skin_type":
            current["skin_type"] = value
        elif dimension == "concern":
            if value not in current.get("concern", []):
                current.setdefault("concern", []).append(value)
        elif dimension == "product_category":
            current["product_category"] = value

        current["ambiguity_score"] = max(
            0.0, current.get("ambiguity_score", 1.0) - 0.4
        )

        try:
            self.state.intent = IntentParseResult(**current)
        except Exception as e:
            self._log("ERROR", f"更新 intent 失敗：{e}")

    def _fix_unclear_intent(self):
        if self.state.intent.intent_type != IntentType.UNCLEAR:
            return

        current = self.state.intent.model_dump()

        if self.state.intent.product_category.value != "不明":
            current["intent_type"] = "find_product"
        elif self.state.intent.concern:
            current["intent_type"] = "symptom_solving"
        else:
            current["intent_type"] = "recommendation"

        try:
            self.state.intent = IntentParseResult(**current)
        except Exception as e:
            self._log("ERROR", f"推斷 intent_type 失敗：{e}")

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
                {"label": qr.label, "value": qr.value}
                for qr in quick_replies
            ],
            "intent": self.state.intent.model_dump(),
            "stage": f"clarification_{dimension}",
        }

    def _dispatch(self, intent: IntentParseResult) -> str:
        self._log("DISPATCH", f"intent_type={intent.intent_type.value}")

        if intent.intent_type == IntentType.FIND_PRODUCT:
            return self._handle_find_product(intent)
        elif intent.intent_type == IntentType.SYMPTOM_SOLVING:
            return self._handle_symptom_solving(intent)
        elif intent.intent_type == IntentType.RECOMMENDATION:
            return self._handle_recommendation(intent)
        elif intent.intent_type == IntentType.PRICE_COMPARISON:
            return self._handle_price_comparison(intent)
        else:
            return "抱歉，我不太理解您的需求，可以再說清楚一點嗎？"

    def _handle_find_product(self, intent: IntentParseResult) -> str:
        category = intent.product_category.value
        skin = intent.skin_type.value
        concerns = "、".join(intent.concern) if intent.concern else "無特定需求"
        keywords = "、".join(intent.query_expansion[:3]) if intent.query_expansion else ""

        self._log("FIND_PRODUCT", f"category={category}, skin={skin}, concerns={concerns}")

        reply = f"好的！幫您找適合{self._skin_label(skin)}的{category}"
        if concerns != "無特定需求":
            reply += f"，主打【{concerns}】功效"
        if keywords:
            reply += f"\n🔍 搜尋關鍵字：{keywords}"
        reply += "\n\n（商品推薦列表將由 Agent 2 產出）"
        return reply

    def _handle_symptom_solving(self, intent: IntentParseResult) -> str:
        concerns = "、".join(intent.concern) if intent.concern else "肌膚問題"
        skin = intent.skin_type.value

        self._log("SYMPTOM_SOLVING", f"concerns={concerns}, skin={skin}")

        reply = f"了解您有【{concerns}】的困擾！"
        if skin != "unknown":
            reply += f"\n針對{self._skin_label(skin)}，"
        reply += "我幫您找最適合的保養方案～"
        reply += "\n\n（商品推薦列表將由 Agent 2 產出）"
        return reply

    def _handle_recommendation(self, intent: IntentParseResult) -> str:
        skin = intent.skin_type.value
        concerns = "、".join(intent.concern) if intent.concern else ""

        self._log("RECOMMENDATION", f"skin={skin}, concerns={concerns}")

        reply = "為您量身打造保養建議！"
        if skin != "unknown":
            reply += f"\n膚質：{self._skin_label(skin)}"
        if concerns:
            reply += f"\n主要訴求：{concerns}"
        reply += "\n\n（個人化推薦將由 Agent 3 產出）"
        return reply

    def _handle_price_comparison(self, intent: IntentParseResult) -> str:
        category = intent.product_category.value
        budget = f"預算 {intent.budget_range} 元內" if intent.budget_range else "不限預算"

        self._log("PRICE_COMPARISON", f"category={category}, budget={budget}")

        reply = f"幫您比較{category}的 CP 值！{budget}"
        reply += "\n\n（比價結果將由比價工具產出）"
        return reply

    def process(self, user_input: str) -> dict:
        self.state.add_turn("user", user_input)
        self._log("INPUT", f"turn={self.state.turn_count}, input={user_input!r}")

        if self.state.is_waiting_clarification:
            return self._handle_clarification_reply(user_input)

        return self._handle_new_input(user_input)

    def _handle_new_input(self, user_input: str) -> dict:
        self._log("STEP", "呼叫 intent_parser")
        intent = parse_intent(
            user_query=user_input,
            session_history=self.state.history[:-1],
            model=self.model,
        )
        self.state.intent = intent

        self._log("INTENT", json.dumps({
            "intent_type": intent.intent_type.value,
            "skin_type": intent.skin_type.value,
            "concern": intent.concern,
            "product_category": intent.product_category.value,
            "ambiguity_score": intent.ambiguity_score,
        }, ensure_ascii=False))

        clarification = get_clarification(
            ambiguity_score=intent.ambiguity_score,
            skin_type=intent.skin_type.value,
            concern=intent.concern,
            product_category=intent.product_category.value,
            raw_query=user_input,
        )

        if clarification.should_clarify:
            self._log("STEP", f"觸發 clarification，追問維度：{clarification.clarify_dimension}")
            return self._ask_clarification(clarification.clarify_dimension)

        self._log("STEP", "意圖明確，直接分派")
        reply = self._dispatch(intent)
        self.state.add_turn("assistant", reply)

        return {
            "reply": reply,
            "quick_replies": [],
            "intent": intent.model_dump(),
            "stage": "dispatch",
        }

    def _handle_clarification_reply(self, user_input: str) -> dict:
        self._log("STEP", f"處理追問回覆，維度：{self.state.clarify_dimension}")

        is_skip = user_input.strip() in ["skip", "⏭️ 跳過", "跳過"]
        self.state.is_waiting_clarification = False

        if not is_skip:
            self._update_intent(self.state.clarify_dimension, user_input.strip())
        else:
            self._log("CLARIFICATION", "使用者選擇跳過")
            if self.state.clarify_dimension == "skin_type":
                self.state.skin_type_skipped = True
            current = self.state.intent.model_dump()
            current["ambiguity_score"] = max(
                0.0, current.get("ambiguity_score", 1.0) - 0.4
            )
            try:
                self.state.intent = IntentParseResult(**current)
            except Exception as e:
                self._log("ERROR", f"跳過更新失敗：{e}")

        self._log("CLARIFICATION", (
            f"更新後 intent："
            f"skin={self.state.intent.skin_type.value}, "
            f"concern={self.state.intent.concern}, "
            f"category={self.state.intent.product_category.value}, "
            f"ambiguity={self.state.intent.ambiguity_score}"
        ))

        next_dim = self._next_missing_dimension()

        if next_dim:
            return self._ask_clarification(next_dim)

        self._fix_unclear_intent()
        self._log("STEP", "追問完成，分派")

        reply = self._dispatch(self.state.intent)
        self.state.add_turn("assistant", reply)

        return {
            "reply": reply,
            "quick_replies": [],
            "intent": self.state.intent.model_dump(),
            "stage": "dispatch_after_clarification",
        }


if __name__ == "__main__":
    print("=" * 60)
    print("Root Agent Orchestrator 測試")
    print("=" * 60)

    # 測試 1：意圖明確
    print("\n\n【測試 1】意圖明確")
    agent = RootAgentOrchestrator()
    result = agent.process("找油皮痘肌洗面乳")
    print(f"Stage: {result['stage']}")
    print(f"Reply: {result['reply']}")

    # 測試 2：完全模糊 → 三輪追問 → 分派
    print("\n\n【測試 2】模糊輸入 → 完整追問流程")
    agent2 = RootAgentOrchestrator()

    r1 = agent2.process("推薦東西")
    print(f"\nTurn 1 [{r1['stage']}] {r1['reply']}")
    print(f"按鈕：{[qr['label'] for qr in r1['quick_replies']]}")

    r2 = agent2.process("oily")
    print(f"\nTurn 2 [{r2['stage']}] {r2['reply']}")
    print(f"按鈕：{[qr['label'] for qr in r2['quick_replies']]}")

    r3 = agent2.process("抗痘")
    print(f"\nTurn 3 [{r3['stage']}] {r3['reply']}")
    print(f"按鈕：{[qr['label'] for qr in r3['quick_replies']]}")

    r4 = agent2.process("洗面乳")
    print(f"\nTurn 4 [{r4['stage']}] {r4['reply']}")

    # 測試 3：跳過膚質 → 繼續追問訴求 → 品類 → 分派
    print("\n\n【測試 3】跳過膚質 → 繼續追問訴求")
    agent3 = RootAgentOrchestrator()

    s1 = agent3.process("推薦保養品")
    print(f"\nTurn 1 [{s1['stage']}] {s1['reply']}")

    s2 = agent3.process("skip")
    print(f"\nTurn 2 [{s2['stage']}] {s2['reply']}")
    print(f"按鈕：{[qr['label'] for qr in s2['quick_replies']]}")

    s3 = agent3.process("保濕")
    print(f"\nTurn 3 [{s3['stage']}] {s3['reply']}")
    print(f"按鈕：{[qr['label'] for qr in s3['quick_replies']]}")

    s4 = agent3.process("面膜")
    print(f"\nTurn 4 [{s4['stage']}] {s4['reply']}")