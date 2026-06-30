"""
Root Agent Orchestrator
負責：
1. 接收使用者輸入
2. 呼叫 intent_parser 解析意圖
3. 判斷是否需要 clarification
4. 根據意圖類型分派後續流程
5. 管理多輪對話狀態
6. Cycle Loop：輸出後提供選項讓使用者回流 MAS
7. Global Memory：跨對話記憶使用者偏好
"""
import sys
sys.path.insert(0, '/var/lib/jenkins/tomod/cosmetic-agent')

import json
from typing import Optional
from dotenv import load_dotenv

from tools.agent.intent_parser import parse_intent
from tools.agent.clarification_tool import (
    get_clarification,
    SKIN_TYPE_REPLIES,
    CONCERN_REPLIES,
    CATEGORY_REPLIES,
)
from schemas.intent import IntentParseResult, IntentType, calculate_ambiguity_score
from agents.root.global_memory import GlobalMemory
from agents.product.product_agent import run as product_agent_run
from agents.knowledge.knowledge_agent import run as knowledge_agent_run #0616 agent都連上root了 但是資料庫遷移中 暫時沒法測試!
from agents.skin_tracking.tracking_agent import run as skin_tracking_run #0616 agent都連上root了 但是資料庫遷移中 暫時沒法測試!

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

    def __init__(self, model: str = "openai/taide-12b", user_id: str = "anonymous"):
        self.model = model
        self.state = ConversationState()
        self.memory = GlobalMemory(user_id=user_id)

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

    def _get_cycle_replies(self, intent: IntentParseResult) -> list:
        category = intent.product_category.value
        return [
            {"label": "看更多商品", "value": "cycle_more", "action": "more"},
            {"label": f"換個{category}", "value": "cycle_change_category", "action": "change_category"},
            {"label": "換搜尋條件", "value": "cycle_change_condition", "action": "change_condition"},
            {"label": "我要記錄膚況", "value": "cycle_skin_tracking", "action": "skin_tracking"},
        ]

    def _enrich_intent_from_memory(self, intent: IntentParseResult) -> IntentParseResult:
        if intent is None:
            return intent

        current = intent.model_dump()
        changed = False

        if current['skin_type'] == 'unknown' and self.memory.get('skin_type'):
            current['skin_type'] = self.memory.get('skin_type')
            self._log("MEMORY", f"補入膚質：{current['skin_type']}")
            changed = True

        if not current['concern'] and self.memory.get('concerns'):
            current['concern'] = self.memory.get('concerns')[-2:]
            self._log("MEMORY", f"補入訴求：{current['concern']}")
            changed = True

        if not current['budget_range'] and self.memory.get('budget_range'):
            current['budget_range'] = self.memory.get('budget_range')
            self._log("MEMORY", f"補入預算：{current['budget_range']}")
            changed = True

        if changed:
            try:
                if current.get('intent_type') == 'unclear':
                    if current.get('product_category', '不明') != '不明':
                        current['intent_type'] = 'find_product'
                    elif current.get('concern'):
                        current['intent_type'] = 'symptom_solving'
                    else:
                        current['intent_type'] = 'recommendation'
                    self._log("MEMORY", f"修正 intent_type：{current['intent_type']}")

                new_intent = IntentParseResult(**current)
                new_intent.ambiguity_score = calculate_ambiguity_score(new_intent)
                self._log("MEMORY", f"補齊後 ambiguity_score：{new_intent.ambiguity_score}")
                return new_intent
            except Exception as e:
                self._log("ERROR", f"補齊 intent 失敗：{e}")
                return intent

        return intent

    def _handle_cycle_action(self, action: str) -> dict:
        self._log("CYCLE", f"action={action}")

        if action == "cycle_more":
            return {
                "reply": "為您找更多相關商品...",
                "quick_replies": self._get_cycle_replies(self.state.intent),
                "intent": self.state.intent.model_dump(),
                "stage": "cycle_more",
            }

        elif action == "cycle_change_category":
            current = self.state.intent.model_dump()
            current["product_category"] = "不明"
            self.state.intent = IntentParseResult(**current)
            self.state.is_waiting_clarification = False
            self.state.skin_type_skipped = False
            return self._ask_clarification("product_category")

        elif action == "cycle_change_condition":
            self.state.reset()
            return {
                "reply": "沒問題！重新幫您搜尋，請告訴我您的需求",
                "quick_replies": [],
                "intent": {},
                "stage": "cycle_reset",
            }

        elif action == "cycle_skin_tracking":
            result = skin_tracking_run(user_message="開始記錄膚況")
            return {
                "reply": result.get("reply", "好的！請問您現在有什麼膚況問題？"),
                "quick_replies": [],
                "intent": self.state.intent.model_dump() if self.state.intent else {},
                "stage": "skin_tracking_entry",
            }

        return {
            "reply": "請選擇一個選項",
            "quick_replies": self._get_cycle_replies(self.state.intent),
            "intent": self.state.intent.model_dump(),
            "stage": "cycle_unknown",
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
        elif intent.intent_type == IntentType.KNOWLEDGE_QUERY:
            result = knowledge_agent_run(
                user_query=intent.raw_query,
                user_skin_type=intent.skin_type.value,
            )
            return result.get("reply", "抱歉，查詢知識庫時發生錯誤。")
        else:
            return "抱歉，我不太理解您的需求，可以再說清楚一點嗎？"

    def _handle_find_product(self, intent: IntentParseResult) -> str:
        disliked = self.memory.get('disliked_ingredients', [])
        result = product_agent_run(intent, disliked_ingredients=disliked)

        if not result['products']:
            return "抱歉，找不到符合條件的商品，請試試調整搜尋條件。"

        reply = f"為您找到 {len(result['products'])} 款推薦商品：\n\n"
        for i, p in enumerate(result['products']):
            reply += f"{i+1}. {p['name']}\n"
            reply += f"   品牌：{p['brand']} | 品類：{p['category']} | NT${p['price']}\n"
            if p['brief']:
                reply += f"   {p['brief'][:80]}\n"
            reply += "\n"

        if result['warnings']:
            reply += f"⚠️ 注意：{'；'.join(result['warnings'][:2])}\n"

        if result['graph_summary']:
            reply += f"\n成分分析：\n{result['graph_summary']}"

        return reply

    def _handle_symptom_solving(self, intent: IntentParseResult) -> str:
        disliked = self.memory.get('disliked_ingredients', [])
        result = product_agent_run(intent, disliked_ingredients=disliked)

        concerns = "、".join(intent.concern) if intent.concern else "肌膚問題"
        skin = intent.skin_type.value

        if not result['products']:
            return f"了解您有【{concerns}】的困擾，但目前找不到符合的商品，請試試調整條件。"

        reply = f"了解您有【{concerns}】的困擾！\n"
        if skin != "unknown":
            reply += f"針對{self._skin_label(skin)}，為您找到以下保養方案：\n\n"

        for i, p in enumerate(result['products']):
            reply += f"{i+1}. {p['name']}\n"
            reply += f"   品牌：{p['brand']} | 品類：{p['category']} | NT${p['price']}\n"
            if p['brief']:
                reply += f"   {p['brief'][:80]}\n"
            reply += "\n"

        if result['warnings']:
            reply += f"⚠️ 注意：{'；'.join(result['warnings'][:2])}\n"

        if result['graph_summary']:
            reply += f"\n成分分析：\n{result['graph_summary']}"

        return reply

    def _handle_recommendation(self, intent: IntentParseResult) -> str:
        skin = intent.skin_type.value
        concerns = "、".join(intent.concern) if intent.concern else ""

        self._log("RECOMMENDATION", f"skin={skin}, concerns={concerns}")

        disliked = self.memory.get('disliked_ingredients', [])
        result = product_agent_run(intent, disliked_ingredients=disliked)

        reply = "為您量身打造保養建議！\n"
        if skin != "unknown":
            reply += f"膚質：{self._skin_label(skin)}\n"
        if concerns:
            reply += f"主要訴求：{concerns}\n"
        reply += "\n"

        if not result['products']:
            reply += "目前找不到符合條件的商品，請試試調整條件。"
            return reply

        for i, p in enumerate(result['products']):
            reply += f"{i+1}. {p['name']}\n"
            reply += f"   品牌：{p['brand']} | 品類：{p['category']} | NT${p['price']}\n"
            if p['brief']:
                reply += f"   {p['brief'][:80]}\n"
            reply += "\n"

        if result['warnings']:
            reply += f"⚠️ 注意：{'；'.join(result['warnings'][:2])}\n"

        if result['graph_summary']:
            reply += f"\n成分分析：\n{result['graph_summary']}"

        reply += "\n（如需結合您的膚況紀錄做個人化調整，請選擇「記錄膚況」）"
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

        if user_input.startswith("cycle_"):
            return self._handle_cycle_action(user_input)

        if self.state.is_waiting_clarification:
            return self._handle_clarification_reply(user_input)

        return self._handle_new_input(user_input)

    def _handle_new_input(self, user_input: str) -> dict:
        self._log("STEP", "呼叫 intent_parser")

        long_term = self.memory.to_summary()
        if long_term:
            self._log("MEMORY", f"長期偏好：{long_term}")

        intent = parse_intent(
            user_query=user_input,
            session_history=self.state.history[:-1],
            long_term_summary=long_term,
            model=self.model,
        )

        if intent is None:
            self._log("ERROR", "intent_parser 回傳 None，使用預設 unclear")
            intent = IntentParseResult(
                intent_type=IntentType.UNCLEAR,
                raw_query=user_input,
                ambiguity_score=1.0,
            )

        intent = self._enrich_intent_from_memory(intent)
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

        self.memory.update_from_intent(intent)
        self.memory.save()
        self._log("MEMORY", f"已更新：{self.memory.to_summary()}")

        return {
            "reply": reply,
            "quick_replies": self._get_cycle_replies(intent),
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

        self.memory.update_from_intent(self.state.intent)
        self.memory.save()
        self._log("MEMORY", f"已更新：{self.memory.to_summary()}")

        return {
            "reply": reply,
            "quick_replies": self._get_cycle_replies(self.state.intent),
            "intent": self.state.intent.model_dump(),
            "stage": "dispatch_after_clarification",
        }


if __name__ == "__main__":
    print("=" * 60)
    print("Root Agent Orchestrator 測試（含 Global Memory）")
    print("=" * 60)

    print("\n\n【測試 1】意圖明確 + Memory 更新")
    agent = RootAgentOrchestrator(user_id="test_emily_001")
    result = agent.process("找油皮痘肌洗面乳")
    print(f"Stage: {result['stage']}")
    print(f"Reply: {result['reply'][:100]}")
    print(f"按鈕：{[qr['label'] for qr in result['quick_replies']]}")

    print("\n\n【測試 2】第二次對話 — Memory 帶入上次偏好")
    agent2 = RootAgentOrchestrator(user_id="test_emily_001")
    print(f"讀取記憶：{agent2.memory.to_summary()}")
    r = agent2.process("推薦東西")
    print(f"Stage: {r['stage']}")
    print(f"Reply: {r['reply'][:80]}")

    print("\n\n【測試 3】Cycle Loop")
    agent3 = RootAgentOrchestrator(user_id="test_emily_002")
    c1 = agent3.process("找乾肌保濕面膜")
    print(f"\nTurn 1 [{c1['stage']}] {c1['reply'][:60]}")
    print(f"按鈕：{[qr['label'] for qr in c1['quick_replies']]}")
    c2 = agent3.process("cycle_change_category")
    print(f"\nTurn 2 [{c2['stage']}] {c2['reply']}")
    c3 = agent3.process("精華液")
    print(f"\nTurn 3 [{c3['stage']}] {c3['reply'][:60]}")
    print(f"Memory：{agent3.memory.to_summary()}")