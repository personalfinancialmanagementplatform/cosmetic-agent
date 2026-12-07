"""
Root Agent Orchestrator v2
1. Input Guard 防護（惡意/無關輸入攔截）
2. 支援使用者長文字輸入
3. Pain & Gain 分析 → 需求摘要確認對話
4. End-to-end output 回應使用者痛點
5. 排序不符時繼續對話了解原因
6. Cycle Loop + Global Memory
"""

import os
import json
import re
import sys
import time
import inspect
from contextvars import ContextVar
from functools import wraps
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[2]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))
from core.turn_data import with_turn_data, with_turn_memory
from core.observability import log_event, observe_pipeline_stage
from core.conversation_state import (
    conversation_state_store_from_env,
    shared_conversation_state,
)
from typing import Optional
from dotenv import load_dotenv
from app.clients.terra_completion_client import TerraCompletionClient
from tools.agent.intent_parser import parse_intent
from tools.agent.experience_parser import (
    looks_like_experience,
    parse_product_experience,
)
from tools.getzep.zep_memory_adapter import ZepMemoryAdapter
from tools.getzep.conversation_memory_service import (
    ConversationMemoryService,
    ConversationMemoryContext,
)
from tools.getzep.conversation_title_service import (
    ConversationTitleService,
)
from tools.user.profile_context_bridge import (
    ProfileContextBridge,
    ProfileSyncResult,
)
from tools.user.user_analysis_context_bridge import (
    UserAnalysisContextBridge,
)
from tools.agent.clarification_tool import (
    QuickReply,
    SKIN_TYPE_REPLIES,
    CONCERN_REPLIES,
    CATEGORY_REPLIES,
)
from schemas.intent import (
    IntentParseResult,
    IntentType,
    calculate_ambiguity_score,
    calculate_routing_confidence,
    calculate_task_completeness,
)

try:
    from tools.a2a.productknowledge_orchestrator import run as product_agent_run

    print("[INIT] 使用 A2A 包裝層（Gate + 知識庫補強）")
except Exception as _e:
    print(
        f"[WARNING] Product safety adapter unavailable ({type(_e).__name__}); using degraded catalogue fallback"
    )
    from agents.product.product_agent import run as _fallback_product_agent_run

    def product_agent_run(*args, **kwargs):
        for key in ("checked_safety", "user_id", "conversation_id"):
            kwargs.pop(key, None)
        result = _fallback_product_agent_run(*args, **kwargs)
        return {
            **result,
            "status": "degraded",
            "error_code": "risk_check_unavailable",
            "retryable": True,
            "safety_check_status": "degraded",
            "warnings": list(result.get("warnings") or [])
            + ["成分風險檢查暫時無法完成，以下商品僅為部分查詢結果。"],
        }


from agents.product.product_agent import clean_ingredient_display, product_stable_key
from tools.agent.input_guard import guard_input
from tools.search.product_web_search import (
    build_product_evidence_packet,
    infer_product_detail_fields,
    should_search_named_product,
)
from tools.agent.dialogue_router import (
    classify_dialogue_route,
    conversation_recall_reply,
)
from app.services.temporal_freshness import (
    build_freshness_guard_reply,
    classify_freshness_query,
)
from app.services.weather_context_service import build_weather_reply
from tools.agent.product_turn_resolver import resolve_product_turn
from core.observability import monitor_agent_turn
from app.services.knowledge_errors import KnowledgeServiceUnavailable
from app.services.product_safety_reuse import capture_product_safety
from app.services.mcp_registry import invoke_tool
from app.services.tool_call_budget import (
    ManagedToolError,
    finalize_tool_budget,
    with_tool_call_budget,
)


try:
    from agents.knowledge.knowledge_sub_agent import run as knowledge_agent_run
except Exception as e:
    print(f"[WARNING] knowledge_agent 載入失敗：{e}")

    def knowledge_agent_run(**kwargs):
        raise KnowledgeServiceUnavailable()


def _run_knowledge_agent(**kwargs) -> dict:
    try:
        result = invoke_tool(
            "knowledge.query",
            knowledge_agent_run,
            agent_id="knowledge-agent",
            payload={"query": kwargs.get("user_query", "")},
            **kwargs,
        )
    except (KnowledgeServiceUnavailable, ManagedToolError):
        raise
    except Exception as error:
        raise KnowledgeServiceUnavailable() from error
    if result.get("status") == "error":
        error = KnowledgeServiceUnavailable("knowledge_generation_unavailable")
        error._managed_failure = {
            key: result[key]
            for key in ("trace_id", "task_id", "error_code", "retryable")
        }
        raise error
    if not isinstance(result.get("reply"), str) or not result["reply"].strip():
        raise KnowledgeServiceUnavailable()
    _knowledge_generated_reply.set(result["reply"])
    return result


try:
    from agents.skin_tracking.tracking_agent import run as skin_tracking_run
except Exception as e:
    print(f"[WARNING] skin_tracking_agent 載入失敗：{e}")

    def skin_tracking_run(**kwargs):
        return {"reply": "好的！請問您現在有什麼膚況困擾？"}


try:
    from tools.a2a.skin_product_bridge import get_skin_context
except Exception as _e:
    print(f"[WARNING] skin_product_bridge 載入失敗：{_e}")

    def get_skin_context(*a, **k):
        return None


load_dotenv()

# Resolve environment-backed state limits after the existing configuration load.
from agents.root.conversation_state import (
    ConversationState,
    _MAX_SESSION_HISTORY_MESSAGES,
    _MAX_SESSION_HISTORY_CHARS,
)
from agents.root.profile_context import ProfileContextMixin
from agents.root.clarification import ClarificationMixin
from agents.root.turn_routing import TurnRoutingMixin, TurnServices
from agents.root.product_presentation import (
    format_ranked_products,
    _trim_to_sentence,
    _build_product_decision_summary,
)
from agents.root.semantic_turn import SemanticTurnMixin
from agents.root.product_constraints import (
    PRODUCT_TYPES,
    product_snapshot,
    constraint_summary,
    current_preferences,
)
from agents.root.conversation_prompts import (
    build_direct_answer_messages,
    _needs_summary_confirmation,
    _explicit_skin_consult_intent,
    _build_confirm_message,
    _CONFIRM_FILLER_TOKENS,
    _CONFIRM_AFFIRMATIVE_TOKENS,
    _CONFIRM_REJECT_TOKENS,
    _normalize_confirm_reply,
    _consists_of,
    _is_confirmation,
    _is_bare_rejection,
    _clean_internal_user_message,
    _is_product_refinement_query,
    _wants_new_product_batch,
    _merge_product_refinement_intent,
)


_knowledge_delta_callback = ContextVar("knowledge_delta_callback", default=None)
_knowledge_generated_reply = ContextVar("knowledge_generated_reply", default="")


def _with_knowledge_stream(process):
    """Keep callbacks isolated when pooled worker threads process different users."""
    signature = inspect.signature(process)

    @wraps(process)
    def wrapped(*args, **kwargs):
        # Forward the full process contract, including future request-scoped
        # parameters. Bind once per call to preserve positional callback callers.
        bound = signature.bind(*args, **kwargs)
        token = _knowledge_delta_callback.set(bound.arguments.get("on_delta"))
        answer_token = _knowledge_generated_reply.set("")
        try:
            return process(*args, **kwargs)
        finally:
            _knowledge_delta_callback.reset(token)
            _knowledge_generated_reply.reset(answer_token)

    return wrapped


TERRA_MODEL = os.getenv("TERRA_MODEL", "gpt-5.6-terra")
_terra_client = TerraCompletionClient.from_env()


AMBIGUITY_THRESHOLD = 0.7


SAFETY_KEYWORDS = [
    "適合嗎",
    "能用嗎",
    "安全嗎",
    "會怎樣",
    "適合我嗎",
    "可以用嗎",
    "會刺激嗎",
    "敏感肌能",
    "敏感肌可以",
    "能一起用嗎",
    "會不會",
    "有沒有問題",
    "有影響嗎",
]


# 使用者正在回答商品經驗追問時，如果又明確提出另一個請求，
# 必須先離開商品經驗等待狀態，再交由 intent_parser 重新路由。
# 這些字只負責辨識「換話題」，不負責決定要呼叫哪一個 Agent。
EXPERIENCE_TOPIC_SWITCH_MARKERS = (
    "我想問",
    "請問",
    "想知道",
    "想了解",
    "幫我查",
    "幫我找",
    "幫我推薦",
    "推薦我",
    "為什麼",
    "怎麼",
    "如何",
    "是什麼",
    "有什麼功用",
    "有什麼作用",
    "有什麼功效",
)


# ──────────────────────────────────────────
# Pain & Gain 分析（Terra）
# ──────────────────────────────────────────


def _analyze_pain_gain(user_input: str) -> dict:
    """用 Terra 從使用者長文字中萃取 pain/gain/skin_summary/key_concerns"""
    system_prompt = """你是台灣藥妝保養品小幫手。
請從使用者的描述中，萃取以下資訊，用繁體中文輸出 JSON：
{
  "pain": "痛點描述，以「您」為主詞，禁止出現「使用者」三個字（1-2句）",
  "gain": "期待描述，以「您」為主詞，禁止出現「使用者」三個字（1-2句）",
  "skin_summary": "膚質與膚況摘要（1句）",
  "key_concerns": ["主要訴求1", "主要訴求2"],
  "budget_hint": "預算線索（若有提到，否則為null）",
  "special_notes": "其他特殊需求或限制（若有）"
}
只輸出 JSON，不要其他說明。"""

    try:
        text = _terra_client.complete(
            model=TERRA_MODEL,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_input},
            ],
            max_tokens=300,
            timeout_seconds=20,
        )

        start = text.find("{")
        end = text.rfind("}") + 1
        if start != -1 and end > start:
            parsed = json.loads(text[start:end])
            for k in ("pain", "gain", "skin_summary", "special_notes"):
                if isinstance(parsed.get(k), str):
                    parsed[k] = parsed[k].replace("使用者", "您")
            return parsed
    except Exception as e:
        print(f"[Pain&Gain] 分析失敗：{e}")

    return {
        "pain": "您提到了一些肌膚困擾",
        "gain": "希望找到適合的保養品",
        "skin_summary": "待確認",
        "key_concerns": [],
        "budget_hint": None,
        "special_notes": None,
    }


# 需求確認只有「整句都是肯定詞」才算同意；「不是」「沒有，我是乾肌」等否定、修正或補充
# 都不會直接分派，避免用使用者已經否定的需求推薦。
# 只有否定、沒有說要改什麼：不能拿這句重新解析需求（會蓋掉原本的 intent）。


# ──────────────────────────────────────────
# 排序回饋處理
# ──────────────────────────────────────────


def _handle_rank_feedback(
    user_feedback: str, products: list, intent: IntentParseResult
) -> str:
    """使用者對排序不滿意時，用 TAIDE 分析回饋並回應"""
    system_prompt = """你是台灣藥妝保養小幫手。
使用者對商品排序有意見，請：
1. 理解使用者的回饋重點
2. 解釋調整後的排序邏輯
3. 給出簡短的回應（不超過100字）
【鐵則】只能提及「目前推薦排序」清單內的商品，嚴禁提及、編造清單外任何商品名稱或價格
語氣親切，用繁體中文回覆。"""

    product_names = "、".join(
        [f"{p['name'][:20]}(NT${p.get('price', '?')})" for p in products[:5]]
    )
    user_prompt = f"""
目前推薦排序：{product_names}
使用者回饋：{user_feedback}
使用者膚質：{intent.skin_type.value if intent else "unknown"}
使用者訴求：{"、".join(intent.concern) if intent and intent.concern else "未指定"}
請回應使用者的回饋，並說明如何調整。"""

    try:
        reply = _terra_client.complete(
            model=TERRA_MODEL,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            max_tokens=200,
            temperature=0.5,
            timeout_seconds=20,
        )
        reply += "\n\n請問您希望優先考慮哪個方向？\n"
        reply += "（例如：更注重價格 / 更在意某個成分 / 偏好某個品牌）"
        return reply
    except Exception:
        return (
            "感謝您的回饋！\n"
            "了解您認為目前的排序不太符合您的需求。\n"
            "請問您最在意的是哪個面向？\n"
            "（價格、成分、品牌、功效、我的膚質）\n"
            "我來根據您的優先考量為您打造最適合的推薦😊"
        )


# ──────────────────────────────────────────
# RootAgentOrchestrator
# ──────────────────────────────────────────


def _format_ranked_products(
    result: dict, pain_gain: dict, intent: IntentParseResult
) -> str:
    """Compatibility entry; the renderer receives its text-normalization dependency."""
    return format_ranked_products(
        result,
        pain_gain,
        intent,
        clean_ingredient_display=clean_ingredient_display,
    )


class RootAgentOrchestrator(
    SemanticTurnMixin, ProfileContextMixin, ClarificationMixin, TurnRoutingMixin
):
    @property
    def turn_services(self) -> TurnServices:
        return TurnServices(
            classify_dialogue_route=classify_dialogue_route,
            conversation_recall_reply=conversation_recall_reply,
            classify_freshness_query=classify_freshness_query,
            build_weather_reply=build_weather_reply,
            build_freshness_guard_reply=build_freshness_guard_reply,
            guard_input=guard_input,
            _run_knowledge_agent=_run_knowledge_agent,
            looks_like_experience=looks_like_experience,
            resolve_product_turn=resolve_product_turn,
        )

    def __init__(
        self,
        model: str = "gpt-5.6-terra",
        user_id: str = "anonymous",
        conversation_id: str = "default",
    ):
        """
        建立 Root Agent 對話實例。

        user_id：
            登入帳號 ID。
            同一帳號的 Profile 與長期偏好共用。

        conversation_id：
            目前獨立對話 ID。
            每個 conversation_id 使用不同 GetZep Thread。

        未傳 conversation_id 時使用 default，
        保持舊程式相容。
        """

        self.model = model

        self.user_id = (user_id or "anonymous").strip()

        self.conversation_id = (conversation_id or "default").strip()

        if not self.user_id:
            self.user_id = "anonymous"

        if not self.conversation_id:
            self.conversation_id = "default"

        self.state = ConversationState()
        self._conversation_state_store = conversation_state_store_from_env()

        self.memory = ZepMemoryAdapter(
            user_id=self.user_id,
            conversation_id=self.conversation_id,
        )

        self.memory_service = ConversationMemoryService(self.memory)

        self.title_service = ConversationTitleService()

        self._turn_memory: Optional[ConversationMemoryContext] = None

        self.profile_bridge = ProfileContextBridge(
            user_id=self.user_id,
        )

        # User Analysis 只提供補充背景與商品排序權重，不參與 Root 路由。
        # Bridge 內所有資料庫與分析錯誤都會 fail-open，不中斷聊天。
        self.user_analysis_bridge = UserAnalysisContextBridge(
            user_id=self.user_id,
            conversation_id=self.conversation_id,
        )

        self.user_analysis_context: dict = {}

        self.basic_profile: dict = {}

        self._profile_load_error: str = ""

        self._pending_profile_sync: Optional[ProfileSyncResult] = None

    def _current_dialogue_step(self) -> str:
        if self.state.is_waiting_skin_tracking:
            phase = str((self.state.skin_session or {}).get("phase") or "collect")
            return f"skin_tracking:{phase}"
        if self.state.is_waiting_clarification:
            return f"clarification:{self.state.clarify_dimension or 'routing'}"
        if self.state.is_waiting_confirm:
            return "intent_confirmation"
        if self.state.is_waiting_rank_feedback:
            return "product_rank_feedback"
        if self.state.last_products:
            return "product_results"
        return "idle"

    def _routing_context(self) -> dict:
        intent = self.state.intent
        product = self.state.product_intent or (
            intent if intent and intent.intent_type in PRODUCT_TYPES else None
        )
        return {
            "semantic_turn": True,
            "product_snapshot": product_snapshot(product),
            "context_was_corrected": bool(self.state.context_reset_turn),
            "displayed_products": [
                {key: item.get(key) for key in ("name", "brand", "price")}
                for item in self.state.last_products[:5]
                if isinstance(item, dict)
            ],
            "active_flow": self.state.active_flow or "auto",
            "current_step": self._current_dialogue_step(),
            "intent_type": (intent.intent_type.value if intent is not None else None),
            "product_category": (
                intent.product_category.value if intent is not None else None
            ),
            "has_products": bool(self.state.last_products),
            "seen_product_count": len(self.state.seen_product_ids),
            "is_waiting_confirm": bool(self.state.is_waiting_confirm),
            "skin_session_active": bool(
                self.state.is_waiting_skin_tracking or self.state.skin_session
            ),
        }

    def _handle_resolved_product_turn(
        self,
        user_input: str,
        resolution: dict,
    ) -> dict:
        """Dispatch a product turn that is already unambiguous without an LLM call."""
        self._log(
            "PRODUCT_ROUTE",
            f"local reason={resolution.get('reason')} route={resolution.get('route')}",
        )
        action = resolution.get("action")
        if action:
            return self._handle_structured_action(
                action,
                _clean_internal_user_message(user_input),
            )

        if resolution.get("route") == "skin_consult":
            intent = IntentParseResult(
                intent_type=IntentType.KNOWLEDGE_QUERY,
                raw_query=user_input,
            )
            self.state.intent = intent
            self._refresh_intent_scores()
            return self._do_dispatch(self.state.intent)

        previous = self.state.intent
        current = IntentParseResult(
            intent_type=IntentType.FIND_PRODUCT,
            raw_query=user_input,
        )
        if (
            resolution.get("inherit_context")
            and previous is not None
            and previous.intent_type
            in {
                IntentType.FIND_PRODUCT,
                IntentType.RECOMMENDATION,
                IntentType.PRICE_COMPARISON,
            }
        ):
            current = _merge_product_refinement_intent(
                previous,
                current,
                user_input,
            )

        current_data = current.model_dump()
        patch = dict(resolution.get("intent_patch") or {})
        if patch.get("concern") and current_data.get("concern"):
            patch["concern"] = list(
                dict.fromkeys(current_data["concern"] + patch["concern"])
            )
        current_data.update(patch)
        current_data["intent_type"] = IntentType.FIND_PRODUCT.value
        current_data["raw_query"] = user_input
        query_expansion = list(current_data.get("query_expansion") or [])
        query_expansion.append(user_input)
        current_data["query_expansion"] = list(dict.fromkeys(query_expansion))
        self.state.intent = IntentParseResult(**current_data)
        self._refresh_intent_scores()

        if resolution.get("needs_clarification"):
            return self._ask_clarification("product_category")
        return self._do_dispatch(self.state.intent)

    def _run_product_agent(
        self,
        intent: IntentParseResult,
        excluded_product_ids: Optional[set[str]] = None,
        checked_safety=None,
    ) -> dict:
        disliked = list(
            dict.fromkeys(
                [
                    *(self.memory.get("disliked_ingredients", []) or []),
                    *intent.excluded_ingredients,
                ]
            )
        )
        # Explicit requirements in this request must reach the same hard
        # ingredient screen as saved preferences, including category follow-ups.
        if not intent.managed_product_constraints and re.search(
            r"(?:無|不含|不要|避免|不添加)\s*(?:香精|香料)", intent.raw_query or ""
        ):
            if "香料" not in disliked:
                disliked.append("香料")
        profile_allergens = list(self.basic_profile.get("allergens") or [])
        other_allergen = str(self.basic_profile.get("otherAllergen") or "").strip()
        if other_allergen:
            profile_allergens.extend(
                item.strip()
                for item in re.split(r"[、,，/／;；]+", other_allergen)
                if item.strip()
            )
        for ingredient in profile_allergens:
            if ingredient not in disliked:
                disliked.append(ingredient)
        for ingredient in self.user_analysis_context.get("avoid_ingredients", []):
            if ingredient not in disliked:
                disliked.append(ingredient)
        memory_parts = [self._memory_prompt()]
        personalization_context = self._product_personalization_context(
            intent,
            disliked_ingredients=disliked,
        )
        if personalization_context["applied"]:
            memory_parts.append(
                "【本次已驗證的個人化條件】\n- "
                + "\n- ".join(personalization_context["applied"])
            )
        consumer_prompt = self.user_analysis_bridge.build_prompt_context(
            self.user_analysis_context,
        )
        if (
            not intent.managed_product_constraints
            and consumer_prompt
            and consumer_prompt not in memory_parts[0]
        ):
            memory_parts.append(consumer_prompt)

        if excluded_product_ids is None:
            self.state.seen_product_ids.clear()

        result = invoke_tool(
            "product.search",
            product_agent_run,
            intent,
            agent_id="product-recommendation",
            payload={"query": intent.raw_query},
            **(
                {
                    "checked_safety": checked_safety,
                    "user_id": self.user_id,
                    "conversation_id": self.conversation_id,
                }
                if checked_safety is not None
                else {}
            ),
            disliked_ingredients=disliked,
            memory_context="\n".join(part for part in memory_parts if part),
            preference_context=current_preferences(intent, self.user_analysis_context),
            excluded_product_ids=sorted(excluded_product_ids or set()),
        )
        self._turn_product_result = result
        result["personalization_context"] = personalization_context
        products = result.get("products") or []
        self.state.last_products = products
        self.state.seen_product_ids.update(
            product_stable_key(product)
            for product in products
            if product_stable_key(product)
        )
        return result

    def _log(self, stage: str, message: str):
        # Call sites include user text, profiles and memory summaries. Preserve
        # stage telemetry without publishing those payloads to application logs.
        log_event(
            event="agent_stage",
            message="Root Agent stage",
            stage=stage,
            detail_length=len(message),
        )

    def _clear_experience_state(self):
        self.state.is_waiting_experience_product = False
        self.state.is_waiting_experience_detail = False
        self.state.pending_product_name = ""

    def _clear_skin_tracking_state(self):
        self.state.is_waiting_skin_tracking = False
        self.state.skin_session = None
        if self.state.active_flow == "skin_record":
            self.state.active_flow = "auto"

    def _handle_skin_tracking_input(
        self, user_input: str, action: str | None = None
    ) -> dict:
        """續接 Skin Tracking 多輪對話，並保存 Agent 回傳的 session。"""
        self.state.active_flow = "skin_record"
        try:
            result = invoke_tool(
                "skin.record",
                skin_tracking_run,
                agent_id="skin-tracking",
                payload={
                    "user_id": str(self.memory.user_id),
                    "message": user_input,
                    "action": action,
                },
                user_message=user_input,
                user_id=self.memory.user_id,
                session=self.state.skin_session,
                action=action,
            )
        except ManagedToolError:
            # Preserve the pending state; never retry a write automatically.
            raise
        except Exception as e:
            self._clear_skin_tracking_state()
            self._log("ERROR", f"skin_tracking_agent 執行失敗：{e}")
            reply = "抱歉，膚況紀錄暫時無法使用，請稍後再試一次。"
            self.state.add_turn("assistant", reply)
            return {
                "reply": reply,
                "quick_replies": [],
                "intent": self.state.intent.model_dump() if self.state.intent else {},
                "stage": "skin_tracking_error",
                "next_flow": "auto",
            }

        if not isinstance(result, dict):
            self._clear_skin_tracking_state()
            reply = "抱歉，膚況紀錄服務回傳格式異常，請稍後再試一次。"
            self._log("ERROR", "skin_tracking_agent 未回傳 dict")
            self.state.add_turn("assistant", reply)
            return {
                "reply": reply,
                "quick_replies": [],
                "intent": self.state.intent.model_dump() if self.state.intent else {},
                "stage": "skin_tracking_error",
                "next_flow": "auto",
            }

        done = bool(result.get("done", False))
        next_session = result.get("session")

        if not done and not isinstance(next_session, dict):
            self._clear_skin_tracking_state()
            reply = "抱歉，膚況紀錄無法保存目前進度，請稍後再試一次。"
            self._log("ERROR", "skin_tracking_agent 未回傳可續接的 session")
            self.state.add_turn("assistant", reply)
            return {
                "reply": reply,
                "quick_replies": [],
                "intent": self.state.intent.model_dump() if self.state.intent else {},
                "stage": "skin_tracking_session_error",
                "next_flow": "auto",
            }

        if done:
            self._clear_skin_tracking_state()
        else:
            self.state.skin_session = next_session
            self.state.is_waiting_skin_tracking = True

        reply = result.get("reply", "好的，請繼續描述今天的膚況。")
        self.state.add_turn("assistant", reply)
        self._log(
            "SKIN_TRACKING",
            f"stage={result.get('stage', 'unknown')}, done={done}",
        )

        return {
            "reply": reply,
            "quick_replies": self._annotate_skin_quick_replies(
                result.get("quick_replies", [])
            ),
            "intent": self.state.intent.model_dump() if self.state.intent else {},
            "stage": result.get(
                "stage",
                "skin_tracking_done" if done else "skin_tracking_collect",
            ),
            "route": "skin_record",
            "next_flow": "auto" if done else "skin_record",
        }

    def _is_experience_topic_switch(self, user_input: str) -> bool:
        """判斷等待商品資料期間，使用者是否明確提出另一個新請求。"""
        text = (user_input or "").strip()
        if not text:
            return False
        return any(marker in text for marker in EXPERIENCE_TOPIC_SWITCH_MARKERS)

    def _merge_product_identity_answer(
        self,
        user_input: str,
    ) -> tuple[str, str]:
        """
        合併等待中的泛稱商品與使用者補充的品牌／完整名稱。

        例：
        pending="美白面膜", answer="未來美" -> "未來美 美白面膜"
        pending="美白面膜", answer="未來美美白面膜" -> "未來美美白面膜"
        """
        answer = (user_input or "").strip(" ，,。！!？?")
        pending = (self.state.pending_product_name or "").strip()

        for prefix in ("品牌是", "牌子是", "商品是", "名稱是", "叫做", "是"):
            if answer.startswith(prefix):
                answer = answer[len(prefix) :].strip(" ：:，,。")
                break

        if not answer:
            return pending, ""

        if pending and pending in answer:
            product_name = answer
            brand_name = answer.split(pending, 1)[0].strip(" 的-－：:")
        elif pending and answer in pending:
            product_name = pending
            brand_name = ""
        elif pending:
            product_name = f"{answer} {pending}".strip()
            brand_name = answer
        else:
            product_name = answer
            brand_name = ""

        return product_name, brand_name

    def _handle_experience_input(self, user_input: str) -> Optional[dict]:
        if self.state.is_waiting_experience_product and self.state.pending_product_name:
            stage = "waiting_product_identity"
        elif self.state.is_waiting_experience_product:
            stage = "waiting_product_name"
        elif self.state.is_waiting_experience_detail:
            stage = "waiting_experience_detail"
        else:
            stage = ""

        last_product_names = [
            product.get("name", "")
            for product in self.state.last_products
            if product.get("name")
        ]

        parsed = parse_product_experience(
            user_input=user_input,
            pending_product_name=self.state.pending_product_name,
            conversation_stage=stage,
            session_history=self.state.history[:-1],
            memory_context=self._memory_prompt(),
            last_product_names=last_product_names,
            model=self.model,
        )

        # 已經明確追問品牌／完整名稱後，只要使用者正常補充商品資訊，
        # 就視為完成商品識別，不再因「美白面膜」等通用詞重複追問。
        if stage == "waiting_product_identity":
            merged_product_name, inferred_brand_name = (
                self._merge_product_identity_answer(user_input)
            )
            if merged_product_name:
                parsed["is_experience"] = True
                parsed["product_name"] = merged_product_name
                parsed["needs_product_name"] = False
                parsed["needs_product_identity"] = False

                if inferred_brand_name and not parsed.get("brand_name"):
                    parsed["brand_name"] = inferred_brand_name

                if not parsed.get("attributes"):
                    parsed["needs_experience_detail"] = True
                    parsed["reply"] = (
                        f"了解，是「{merged_product_name}」。使用後的感受如何呢？"
                    )

        if not parsed.get("is_experience"):
            self._clear_experience_state()
            return None

        product_name = (parsed.get("product_name") or "").strip()
        reply = (parsed.get("reply") or "").strip()

        if parsed.get("needs_product_name"):
            self.state.is_waiting_experience_product = True
            self.state.is_waiting_experience_detail = False
            self.state.pending_product_name = ""
            if not reply:
                reply = (
                    "了解，您之前有買過相關商品。"
                    "可以告訴我是什麼品牌，或包裝上的完整商品名稱嗎？"
                )
            stage_name = "experience_waiting_product"
        elif parsed.get("needs_product_identity"):
            self.state.is_waiting_experience_product = True
            self.state.is_waiting_experience_detail = False
            self.state.pending_product_name = product_name
            # 結構性追問由 Orchestrator 固定，避免模型跳過品牌問題。
            reply = (
                f"了解，您買過「{product_name}」。"
                "可以再告訴我是什麼品牌，或提供包裝上的完整商品名稱嗎？"
            )
            stage_name = "experience_waiting_identity"
        elif parsed.get("needs_experience_detail"):
            self.state.is_waiting_experience_product = False
            self.state.is_waiting_experience_detail = True
            self.state.pending_product_name = product_name
            if not reply:
                reply = f"了解，我記下您買過「{product_name}」。使用後的感受如何呢？"
            stage_name = "experience_waiting_detail"
        else:
            self.memory.record_product_experience(
                product_name=product_name,
                brand_name=parsed.get("brand_name", ""),
                sentiment=parsed.get("sentiment", "unknown"),
                attributes=parsed.get("attributes") or [],
                avoid_preferences=parsed.get("avoid_preferences") or [],
                preferred_features=parsed.get("preferred_features") or [],
            )
            self._clear_experience_state()
            if not reply:
                reply = "了解，我已記下這次使用經驗，之後推薦時會一起參考。"
            stage_name = "experience_recorded"
            self._log(
                "EXPERIENCE",
                json.dumps(parsed, ensure_ascii=False),
            )

        self.state.is_waiting_clarification = False
        self.state.clarify_dimension = ""
        self.state.add_turn("assistant", reply)

        return {
            "reply": reply,
            "quick_replies": [],
            "intent": self.state.intent.model_dump() if self.state.intent else {},
            "stage": stage_name,
        }

    def _update_intent(self, dimension: str, value: str):
        current = self.state.intent.model_dump()
        if dimension == "skin_type":
            current["skin_type"] = value
        elif dimension == "concern":
            if value not in current.get("concern", []):
                current.setdefault("concern", []).append(value)
        elif dimension == "product_category":
            current["product_category"] = value
        current["ambiguity_score"] = max(0.0, current.get("ambiguity_score", 1.0) - 0.4)
        try:
            self.state.intent = IntentParseResult(**current)
        except Exception as e:
            self._log("ERROR", f"更新 intent 失敗：{e}")

    def _refresh_intent_scores(self) -> None:
        """Refresh routing certainty and target Agent readiness after enrichment."""
        if self.state.intent is None:
            return
        current = self.state.intent.model_dump()
        current["routing_confidence"] = calculate_routing_confidence(self.state.intent)
        current["task_completeness"] = calculate_task_completeness(self.state.intent)
        try:
            self.state.intent = IntentParseResult(**current)
        except Exception as error:
            self._log("ERROR", f"更新 intent 分數失敗：{error}")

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

    def _handle_structured_action(self, action: str, user_input: str) -> dict:
        """Dispatch a trusted action without forcing it through generic intents."""
        self.state.last_action = action
        self._log("ACTION", f"action={action}, step={self._current_dialogue_step()}")

        if action in {"more_products", "replace_batch"}:
            cycle_action = (
                "cycle_more" if action == "more_products" else "cycle_replace_batch"
            )
            result = self._handle_cycle_action(cycle_action)
            result["action"] = action
            result["replace_products"] = action == "replace_batch"
            return result

        if action in {"record_location", "record_issue", "record_other_issue"}:
            self.state.active_flow = "skin_record"
            result = self._handle_skin_tracking_input(user_input, action=action)
            result["action"] = action
            return result
        if action in {"record_correction", "record_severity", "record_confirm"}:
            if action == "record_confirm" and not (
                self.state.is_waiting_skin_tracking or self.state.skin_session
            ):
                return {
                    "reply": "目前沒有待確認的膚況紀錄，請先描述今天的膚況。",
                    "quick_replies": [],
                    "intent": {},
                    "stage": "record_action_missing_session",
                    "action": action,
                }
            self.state.active_flow = "skin_record"
            tracking_input = "confirm_yes" if action == "record_confirm" else user_input
            result = self._handle_skin_tracking_input(tracking_input)
            result["action"] = action
            return result

        if action == "cancel":
            self.state.active_flow = "auto"
            self._clear_experience_state()
            self._clear_skin_tracking_state()
            self.state.is_waiting_clarification = False
            self.state.clarify_dimension = ""
            self.state.is_waiting_confirm = False
            self.state.is_waiting_rank_feedback = False
            self.state.intent = None
            self.state.product_intent = None
            self.state.last_products = []
            self.state.seen_product_ids.clear()
            return {
                "reply": "已取消目前的操作。你可以重新描述需求，或選擇其他功能。",
                "quick_replies": [],
                "intent": {},
                "stage": "action_cancelled",
                "next_flow": "auto",
                "action": "cancel",
            }

        return {
            "reply": "這個操作目前無法執行，請重新選擇。",
            "quick_replies": [],
            "intent": {},
            "stage": "unknown_action",
            "action": action,
        }

    def _handle_cycle_action(self, action: str) -> dict:
        self._log("CYCLE", f"action={action}")

        if action in {"cycle_more", "cycle_replace_batch"}:
            if self.state.product_intent:
                self.state.intent = self.state.product_intent.model_copy(deep=True)
            if self.state.intent and self.state.intent.pending_product_fields:
                return self._semantic_reply(
                    constraint_summary(self.state.intent)
                    + "\n請先補充待確認條件，再繼續找商品。",
                    "product_constraints_clarification",
                )
            is_replace_batch = action == "cycle_replace_batch"
            if not self.state.intent:
                return {
                    "reply": "目前沒有可延續的商品搜尋，請先告訴我想找的商品。",
                    "quick_replies": [],
                    "intent": {},
                    "stage": (
                        "cycle_replace_batch_missing_intent"
                        if is_replace_batch
                        else "cycle_more_missing_intent"
                    ),
                }

            product_result = self._run_product_agent(
                self.state.intent,
                excluded_product_ids=set(self.state.seen_product_ids),
            )
            products = product_result.get("products") or []
            self.state.last_products = products
            self.state.seen_product_ids.update(
                product_stable_key(product)
                for product in products
                if product_stable_key(product)
            )
            if not products:
                return {
                    "reply": "目前這組條件暫時找不到下一批商品。請點「調整推薦條件」縮放品類、需求或預算。",
                    "quick_replies": self._get_cycle_replies(
                        self.state.intent,
                        include_more=False,
                    ),
                    "intent": self.state.intent.model_dump(),
                    "stage": (
                        "cycle_replace_batch_exhausted"
                        if is_replace_batch
                        else "cycle_more_exhausted"
                    ),
                }

            return {
                "reply": _format_ranked_products(
                    product_result,
                    self.state.pain_gain,
                    self.state.intent,
                ),
                "quick_replies": self._get_cycle_replies(self.state.intent),
                "intent": self.state.intent.model_dump(),
                "products": products,
                "stage": ("cycle_replace_batch" if is_replace_batch else "cycle_more"),
            }
        elif action == "cycle_change_category":
            current = self.state.intent.model_dump()
            current["product_category"] = "不明"
            current["pending_product_fields"] = sorted(
                set(current.get("pending_product_fields", [])) | {"product_category"}
            )
            self.state.intent = IntentParseResult(**current)
            self.state.product_intent = self.state.intent.model_copy(deep=True)
            self.state.is_waiting_clarification = False
            self.state.skin_type_skipped = False
            self.state.seen_product_ids.clear()
            self.state.last_products = []
            return self._ask_clarification("product_category")
        elif action == "cycle_change_condition":
            self.state.active_flow = "product_search"
            self.state.is_waiting_confirm = False
            self.state.is_waiting_rank_feedback = False
            if self.state.intent and self.state.intent.intent_type in PRODUCT_TYPES:
                self.state.product_intent = self.state.intent.model_copy(deep=True)
            return {
                "reply": "可以一次告訴我想改的預算、膚況、品牌或質地，沒要求更改的條件會保留。",
                "quick_replies": [],
                "intent": {},
                "stage": "cycle_reset",
            }
        elif action == "cycle_skin_tracking":
            self._clear_experience_state()
            self.state.is_waiting_clarification = False
            self.state.clarify_dimension = ""
            self.state.is_waiting_confirm = False
            self.state.is_waiting_rank_feedback = False
            self._clear_skin_tracking_state()
            return self._handle_skin_tracking_input("開始記錄膚況")
        elif action == "cycle_rank_feedback":
            self.state.is_waiting_rank_feedback = True
            return {
                "reply": "好的！請告訴我您覺得這樣的排序哪裡不滿意呢？\n（例如：價格太高、想要某個成分、偏好某個品牌...）",
                "quick_replies": [],
                "intent": self.state.intent.model_dump() if self.state.intent else {},
                "stage": "rank_feedback_waiting",
            }
        elif action == "cycle_stale_skip":
            return {
                "reply": "這個跳過選項已失效，請使用目前顯示的最新選項。",
                "quick_replies": self._get_cycle_replies(self.state.intent)
                if self.state.intent
                else [],
                "intent": self.state.intent.model_dump() if self.state.intent else {},
                "stage": "cycle_stale_skip",
            }
        return {
            "reply": "請選擇一個選項",
            "quick_replies": self._get_cycle_replies(self.state.intent),
            "intent": self.state.intent.model_dump(),
            "stage": "cycle_unknown",
        }

    def _dispatch(self, intent: IntentParseResult) -> str:
        self._log("DISPATCH", f"intent_type={intent.intent_type.value}")

        # 特判：安全性諮詢
        if intent.intent_type == IntentType.FIND_PRODUCT and any(
            kw in (intent.raw_query or "") for kw in SAFETY_KEYWORDS
        ):
            self._log("DISPATCH", "偵測到安全性諮詢")
            return self._handle_safety_query(intent)

        if intent.intent_type == IntentType.FIND_PRODUCT:
            return self._handle_find_product(intent)
        elif intent.intent_type == IntentType.SYMPTOM_SOLVING:
            return self._handle_symptom_solving(intent)
        elif intent.intent_type == IntentType.RECOMMENDATION:
            return self._handle_recommendation(intent)
        elif intent.intent_type == IntentType.PRICE_COMPARISON:
            return self._handle_price_comparison(intent)
        elif intent.intent_type == IntentType.KNOWLEDGE_QUERY:
            if should_search_named_product(intent):
                # Product Agent is the local-first gate. Tavily is reached only when
                # the named product is absent from the reviewed local catalogue.
                product_result = self._run_product_agent(intent)
                products = product_result.get("products") or []
                is_web = product_result.get("source") == "tavily" or any(
                    product.get("is_web_result") for product in products
                )
                provider = "tavily" if is_web else "neo4j"
                evidence_packet = product_result.get(
                    "evidence_packet"
                ) or build_product_evidence_packet(
                    query=intent.raw_query,
                    products=products,
                    provider=provider,
                    requested_fields=infer_product_detail_fields(intent.raw_query),
                    fallback_reason=(
                        "local_catalogue_miss"
                        if is_web or not products
                        else "local_catalogue_hit"
                    ),
                )
                result = _run_knowledge_agent(
                    user_query=intent.raw_query,
                    user_skin_type=intent.skin_type.value,
                    session_id=f"{self.user_id}:{self.conversation_id}",
                    memory_context=self._memory_prompt(),
                    parsed_intent=intent,
                    external_evidence=evidence_packet,
                    on_delta=_knowledge_delta_callback.get(),
                )
                return result.get(
                    "reply",
                    "目前找到商品資料，但暫時無法整理回答，請稍後再試。",
                )
            result = _run_knowledge_agent(
                user_query=intent.raw_query,
                user_skin_type=intent.skin_type.value,
                session_id=f"{self.user_id}:{self.conversation_id}",
                memory_context=self._memory_prompt(),
                parsed_intent=intent,
                on_delta=_knowledge_delta_callback.get(),
            )
            return result.get("reply", "抱歉，查詢知識庫時發生錯誤。")
        else:
            return "抱歉，我不太理解您的需求，可以再詳細說明一下嗎？"

    def _handle_find_product(self, intent: IntentParseResult) -> str:
        exclude_previous = bool(
            self.state.last_products
            and _is_product_refinement_query(intent.raw_query)
            and _wants_new_product_batch(intent.raw_query)
        )
        result = self._run_product_agent(
            intent,
            excluded_product_ids=(
                set(self.state.seen_product_ids) if exclude_previous else None
            ),
        )
        products = result.get("products") or []
        self.state.last_products = products
        self.state.seen_product_ids.update(
            product_stable_key(product)
            for product in products
            if product_stable_key(product)
        )
        return _format_ranked_products(result, self.state.pain_gain, intent)

    def _handle_symptom_solving(self, intent: IntentParseResult) -> str:
        result = _run_knowledge_agent(
            user_query=intent.raw_query,
            user_skin_type=intent.skin_type.value,
            session_id=f"{self.user_id}:{self.conversation_id}",
            memory_context=self._memory_prompt(),
            parsed_intent=intent,
            on_delta=_knowledge_delta_callback.get(),
        )
        return result.get("reply", "目前無法取得相關膚況知識，請稍後再試。")

    def _handle_recommendation(self, intent: IntentParseResult) -> str:
        result = self._run_product_agent(intent)
        self.state.last_products = result.get("products", [])
        self._log("RECOMMENDATION", f"skin={intent.skin_type.value}")
        reply = _format_ranked_products(result, self.state.pain_gain, intent)
        reply += "\n（如需結合您的膚況紀錄做個人化調整，請選擇「記錄膚況」）"
        return reply

    def _handle_safety_query(self, intent: IntentParseResult) -> str:
        skin = intent.skin_type.value
        reply = ""
        knowledge_result = _run_knowledge_agent(
            user_query=intent.raw_query,
            user_skin_type=skin,
            session_id=f"{self.user_id}:{self.conversation_id}",
            memory_context=self._memory_prompt(),
            parsed_intent=intent,
        )
        k_reply = knowledge_result.get("reply", "")
        if k_reply:
            reply += f"【成分安全諮詢】\n{k_reply}\n\n"

        checked_safety = capture_product_safety(
            knowledge_result,
            intent,
            user_id=self.user_id,
            conversation_id=self.conversation_id,
        )
        product_result = self._run_product_agent(intent, checked_safety=checked_safety)
        self.state.last_products = product_result.get("products", [])

        if product_result.get("products"):
            reply += "【相關保養品推薦】\n"
            reply += _format_ranked_products(
                product_result, self.state.pain_gain, intent
            )
        return reply

    def _handle_price_comparison(self, intent: IntentParseResult) -> str:
        category = intent.product_category.value
        budget = (
            f"預算 {intent.budget_range} 元內" if intent.budget_range else "不限預算"
        )
        self._log("PRICE_COMPARISON", f"category={category}, budget={budget}")

        result = self._run_product_agent(intent)
        self.state.last_products = result.get("products", [])

        if not result.get("products"):
            return f"目前找不到{category}的比較結果，請試試調整條件。"

        reply = f"幫您比較{category}的 CP 值（{budget}）：\n\n"
        for i, p in enumerate(result["products"]):
            partner_tag = " ⭐三友" if p.get("is_partner") else ""
            budget_tag = "（超預算）" if p.get("over_budget") else ""
            ings = "、".join((p.get("ingredients") or [])[:3]) or "—"
            reply += f"{i + 1}. {p['name']}{partner_tag}\n"
            reply += f"   NT${p['price']}{budget_tag}｜主要成分：{ings}\n"
            if p.get("copy"):
                reply += f"   {_trim_to_sentence(p.get('copy', ''), 120)}\n"
            reply += "\n"
        reply += "💡 排序已綜合考量價格、成分與您的膚質訴求。"
        return reply

    # ─── 主流程 ───

    def get_welcome(self) -> dict:
        """
        對話開場：尚未輸入前的歡迎訊息 + 引導按鈕
        按鈕對應三個 sub-agent 能力：商品推薦 / 藥妝知識 / 膚況記錄
        老用戶根據 Global Memory 個人化建議
        """
        skin = self.memory.get("skin_type")
        cats = self.memory.get("preferred_categories") or []
        skin_zh = self._skin_label(skin) if skin else None

        if skin_zh and cats:
            # 老用戶：個人化開場
            reply = (
                f"歡迎回來！上次您找過{cats[-1]}，"
                f"今天想繼續為您的{skin_zh}找保養品，"
                f"還是查成分知識、記錄膚況呢？"
            )
            suggestions = [
                {"label": f"{skin_zh}找{cats[-1]}", "value": f"{skin_zh}找{cats[-1]}"},
                {"label": "換個品類逛逛", "value": "推薦其他保養品"},
                {"label": "查成分知識", "value": "我想了解保養品成分"},
                {"label": "記錄今天膚況", "value": "cycle_skin_tracking"},
            ]
        else:
            # 新用戶：能力導覽開場
            reply = (
                "嗨！我是您的藥妝保養小幫手\n"
                "可以幫您：\n"
                "1️⃣ 依膚質推薦保養品（含成分安全把關）\n"
                "2️⃣ 解答成分知識\n"
                "3️⃣ 記錄追蹤您的膚況變化\n\n"
                "請直接輸入需求，或點下方簡易範例："
            )
            suggestions = [
                {"label": "油肌找抗痘洗面乳", "value": "油肌找抗痘洗面乳"},
                {"label": "乾肌找保濕面膜", "value": "乾肌找保濕面膜"},
                {"label": "敏感肌找舒緩精華", "value": "敏感肌找舒緩精華液"},
                {"label": "水楊酸適合每天用嗎", "value": "水楊酸可以每天用嗎"},
                {"label": "記錄我的膚況", "value": "cycle_skin_tracking"},
            ]

        return {
            "reply": reply,
            "quick_replies": suggestions,
            "intent": {},
            "stage": "welcome",
        }

    @shared_conversation_state
    @_with_knowledge_stream
    @monitor_agent_turn
    @with_tool_call_budget
    @with_turn_data
    @with_turn_memory
    def process(
        self,
        user_input: str,
        conversation_flow: str | None = None,
        action: str | None = None,
        on_delta=None,
        freshness_context: dict | None = None,
        request_id: str | None = None,
        history_snapshot: list | None = None,
    ) -> dict:
        """每輪統一載入 GetZep context，並在任何回覆路徑寫回 assistant 訊息。"""
        self._turn_product_result = None
        requested_flow = str(conversation_flow or "").strip().lower()
        if requested_flow in {"product_search", "skin_record", "skin_consult", "auto"}:
            self.state.active_flow = requested_flow
        effective_flow = self.state.active_flow or "auto"
        # 每一輪都重新讀取主資料庫，避免 Profile 頁面更新後，既有
        # Agent session 仍使用舊值；同時只同步本輪明確自述的穩定膚質資料。
        profile_started = time.perf_counter()

        def prepare_profile():
            self._prepare_profile_context(user_input)
            if getattr(self, "_profile_load_error", ""):
                raise ManagedToolError("Member context unavailable")

        invoke_tool(
            "member.context",
            prepare_profile,
            agent_id="root-orchestrator",
            payload={"user_id": str(self.user_id), "query": user_input},
        )
        observe_pipeline_stage("root", "profile_context", profile_started)

        # 先讀取既有分析，讓本輪 intent parser 與其他 Agent 都能看到
        # 消費人格背景。此步驟不會觸發重新分析，也不改變 Root 路由。
        user_analysis_started = time.perf_counter()
        self.user_analysis_context = invoke_tool(
            "member.preferences",
            self.user_analysis_bridge.load,
            agent_id="root-orchestrator",
            payload={"user_id": str(self.user_id)},
            strict=True,
            basic_profile=self.basic_profile,
        )
        observe_pipeline_stage(
            "root",
            "user_analysis_preload",
            user_analysis_started,
        )

        # 必須在 begin_turn 寫入本輪 user message 前執行，
        # 才能確認這是不是目前 conversation 的第一句真實訊息。
        # Terra 或標題寫入失敗時，不能中斷原本聊天流程。
        title_updated = False
        title_started = time.perf_counter()

        try:
            title_updated = bool(
                self.title_service.maybe_title_conversation(
                    adapter=self.memory,
                    first_message=_clean_internal_user_message(user_input),
                    flow=effective_flow,
                )
            )
        except Exception as e:
            self._log(
                "WARNING",
                f"ConversationTitleService 失敗：{e}",
            )
        observe_pipeline_stage("root", "conversation_title", title_started)

        memory_started = time.perf_counter()
        if str(self.user_id).startswith("guest-"):
            self._turn_memory = None
            self._log("MEMORY", "訪客工作階段略過遠端長期記憶")
        else:
            try:
                self._turn_memory = self.memory_service.begin_turn(
                    user_message=_clean_internal_user_message(user_input),
                    profile_summary=self._profile_summary_for_prompt(),
                )
            except Exception as e:
                if self.memory.durable_sync:
                    raise
                self._turn_memory = None
                self._log("WARNING", f"ConversationMemoryService.begin_turn 失敗：{e}")
        observe_pipeline_stage("root", "memory_begin_turn", memory_started)

        try:
            result = self._process_current_turn(
                user_input,
                conversation_flow=effective_flow,
                explicit_action=action,
                on_delta=on_delta,
                freshness_context=freshness_context,
            )
        except ManagedToolError:
            result = {"reply": "", "stage": "tool_failure"}
        except Exception:
            self._pending_profile_sync = None
            if not self.memory.durable_sync:
                self.memory_service.finish_error_turn(
                    "抱歉，系統忙碌中，請稍後再試一次。"
                )
            raise

        sync_result = self._pending_profile_sync
        if (
            sync_result is not None
            and sync_result.changed_fields
            and not sync_result.update_only
            and isinstance(result.get("reply"), str)
        ):
            result["reply"] = sync_result.acknowledgement + "\n\n" + result["reply"]

        result = finalize_tool_budget(result)

        # One answer boundary covers clarification, empty search and navigation too.
        # Existing tool actions/cards stay authoritative; GPT only produces the text.
        raw_reply = str(result.get("reply") or "")
        stage = str(result.get("stage") or "")
        if (
            raw_reply
            and not result.get("error_code")
            and result.get("status") not in {"error", "degraded"}
            and stage != "emergency"
            and not stage.endswith("_error")
            and not stage.startswith("guarded_")
        ):
            reply_started = time.perf_counter()
            result["reply"] = self._compose_agent_reply(
                self.state.intent,
                raw_reply,
                user_query=_clean_internal_user_message(user_input),
                turn_result=result,
            )
            observe_pipeline_stage("root", "direct_gpt_answer", reply_started)
            # The text saved in shared state, durable history and SSE must agree.
            if self.state.history and self.state.history[-1].get("role") == "assistant":
                self.state.history[-1]["content"] = result["reply"]
            else:
                self.state.add_turn("assistant", result["reply"])

        response_metadata = {
            "quick_replies": result.get("quick_replies", []),
            "cards": result.get("cards", []),
            "products": result.get("products") or [],
            "route": result.get("route"),
            "action": result.get("action"),
            "replace_products": result.get("replace_products", False),
            "stage": result.get("stage"),
            **{
                key: result[key]
                for key in ("trace_id", "task_id", "status", "error_code", "retryable")
                if key in result
            },
        }

        memory_finish_started = time.perf_counter()
        self.memory_service.finish_turn(
            result.get("reply", ""),
            metadata=response_metadata,
        )
        observe_pipeline_stage(
            "root",
            "memory_finish_turn",
            memory_finish_started,
        )
        self._pending_profile_sync = None
        return result

    def _emergency_result(self, reason: str) -> dict:
        self._log("SAFETY", f"緊急症狀攔截：{reason}")
        return {
            "reply": (
                "這可能是嚴重過敏反應。請立即撥打 119，或請身旁的人協助叫救護車；"
                "不要自行駕車，也不要等待症狀自行消退。若您有醫師開立的緊急藥物，"
                "請依醫囑使用。"
            ),
            "quick_replies": [],
            "intent": {},
            "stage": "emergency",
            "route": "emergency",
        }

    def _handle_navigation_route(self, route: str, user_input: str) -> dict:
        """Deterministic navigation must precede stale multi-turn state and LLM guards."""
        if route == "small_talk":
            return {
                "reply": (
                    "嗨～很高興見到你！你可以直接告訴我想了解膚況、"
                    "記錄今天的狀況，或找／比較商品。"
                ),
                "quick_replies": [
                    {
                        "label": "了解膚況",
                        "value": "__knowledge_consult__:我想了解目前的膚況該怎麼處理",
                    },
                    {"label": "記錄膚況", "value": "cycle_skin_tracking"},
                    {"label": "找保養品", "value": "我想找適合目前膚況的保養品"},
                ],
                "intent": {},
                "stage": "small_talk",
                "route": "clarify",
            }

        if route == "incomplete":
            return {
                "reply": (
                    "我在聽，你可以把話說完～如果還不確定怎麼描述，也可以先選一個方向。"
                ),
                "quick_replies": [
                    {
                        "label": "了解膚況",
                        "value": "__knowledge_consult__:我想了解目前的膚況該怎麼處理",
                    },
                    {"label": "記錄膚況", "value": "cycle_skin_tracking"},
                    {"label": "找保養品", "value": "我想找適合目前膚況的保養品"},
                ],
                "intent": {},
                "stage": "incomplete_utterance",
                "route": "clarify",
            }

        if route == "skin_record":
            self._clear_experience_state()
            self.state.is_waiting_clarification = False
            self.state.clarify_dimension = ""
            self.state.is_waiting_confirm = False
            self.state.is_waiting_rank_feedback = False
            self._clear_skin_tracking_state()
            return self._handle_skin_tracking_input(user_input)

        if route == "clarify":
            return {
                "reply": "我先確認一下：您想了解膚況怎麼處理、記錄今天的膚況，還是找適合的商品？",
                "quick_replies": [
                    {
                        "label": "了解膚況",
                        "value": "__knowledge_consult__:我想了解目前的膚況該怎麼處理",
                    },
                    {"label": "記錄膚況", "value": "cycle_skin_tracking"},
                    {"label": "找保養品", "value": "我想找適合目前膚況的保養品"},
                ],
                "intent": {},
                "stage": "route_clarification",
            }

        if route == "multi_intent":
            return {
                "reply": (
                    "我辨識到您同時想記錄膚況與找商品。為避免誤存資料，"
                    "請先選一件開始；完成後再處理另一件。"
                ),
                "quick_replies": [
                    {"label": "先記錄膚況", "value": "cycle_skin_tracking"},
                    {"label": "先找商品", "value": "我想先找適合目前膚況的保養品"},
                ],
                "intent": {},
                "stage": "multi_intent_plan",
            }
        raise ValueError("Unsupported deterministic navigation route")

    def _handle_new_input(
        self,
        user_input: str,
        ignore_history: bool = False,
        routing_context: dict | None = None,
        allow_reasoning_fallback: bool = True,
    ) -> dict:
        self._log("STEP", "先解析 intent；只有需要時才補做 Pain & Gain 分析")

        context = dict(routing_context or self._routing_context())
        context["semantic_turn"] = True
        long_term = (
            "" if self.state.context_reset_turn else self._intent_memory_context()
        )
        if long_term:
            self._log(
                "MEMORY", f"已載入個人資料與 GetZep context，長度={len(long_term)}"
            )

        # 商品意圖已包含膚質、需求、類別與預算；不要先做第二次重複的 LLM 分析。
        self.state.pain_gain = {}
        previous_product_intent = self.state.intent
        had_product_results = bool(self.state.last_products)

        # Intent 解析
        intent_started = time.perf_counter()
        intent = parse_intent(
            user_query=user_input,
            session_history=([] if ignore_history else self.state.history[:-1]),
            long_term_summary=long_term,
            model=self.model,
            routing_context=context,
            allow_reasoning_fallback=False,
        )
        observe_pipeline_stage("root", "intent_parse", intent_started)
        if intent is None:
            self._log("ERROR", "intent_parser 回傳 None")
            intent = IntentParseResult(
                intent_type=IntentType.UNCLEAR,
                raw_query=user_input,
                ambiguity_score=1.0,
            )

        if context.get("semantic_turn"):
            return self._handle_semantic_intent(intent)

        intent = self._enrich_intent_from_memory(intent)
        if intent.intent_type in {
            IntentType.FIND_PRODUCT,
            IntentType.RECOMMENDATION,
            IntentType.PRICE_COMPARISON,
        }:
            skin_context = get_skin_context(self.memory.user_id)
            self._apply_skin_product_context(skin_context)
            history_concerns = list((skin_context or {}).get("concern_hints") or [])
            if history_concerns and not intent.concern:
                current = intent.model_dump()
                current["concern"] = history_concerns[:2]
                intent = IntentParseResult(**current)
                self._log("歷史膚況", f"補入訴求：{history_concerns[:2]}")
            # 歷史紀錄中的明確質地／預算偏好也要在補齊後再套用一次。
            intent = self._enrich_intent_from_memory(intent)
        if (
            had_product_results
            and previous_product_intent is not None
            and previous_product_intent.intent_type
            in {
                IntentType.FIND_PRODUCT,
                IntentType.RECOMMENDATION,
                IntentType.PRICE_COMPARISON,
            }
            and _is_product_refinement_query(user_input)
        ):
            try:
                intent = _merge_product_refinement_intent(
                    previous_product_intent,
                    intent,
                    user_input,
                )
                self._log(
                    "PRODUCT_REFINEMENT",
                    "沿用上一輪膚質、需求、品類與預算；品牌限制依本輪重新判斷",
                )
            except Exception as error:
                self._log("PRODUCT_REFINEMENT", f"條件繼承失敗：{error}")
        self.state.intent = intent
        self._refresh_intent_scores()
        intent = self.state.intent

        if intent.intent_type in (IntentType.FIND_PRODUCT, IntentType.RECOMMENDATION):
            raw_concerns = intent.concern or []
            if not isinstance(raw_concerns, (list, tuple, set)):
                raw_concerns = [raw_concerns]
            concerns = [
                str(getattr(item, "value", item)).strip()
                for item in raw_concerns
                if str(getattr(item, "value", item)).strip()
            ]
            skin_type = str(getattr(intent.skin_type, "value", intent.skin_type) or "")
            category = str(
                getattr(intent.product_category, "value", intent.product_category)
                or "商品"
            )
            budget = getattr(intent, "budget_range", None)
            self.state.pain_gain = {
                "pain": "、".join(concerns),
                "gain": f"找到符合條件的{category if category and category != '不明' else '商品'}",
                "skin_summary": skin_type,
                "key_concerns": concerns,
                "budget_hint": str(budget) if budget else "",
                "special_notes": "",
            }
            self._log(
                "PAIN_GAIN_FAST_PATH",
                json.dumps(self.state.pain_gain, ensure_ascii=False),
            )
        elif _needs_summary_confirmation(user_input, intent):
            pain_gain_started = time.perf_counter()
            self.state.pain_gain = _analyze_pain_gain(user_input)
            observe_pipeline_stage("root", "pain_gain_analysis", pain_gain_started)
            self._log("PAIN_GAIN", json.dumps(self.state.pain_gain, ensure_ascii=False))

        self._log(
            "INTENT",
            json.dumps(
                {
                    "intent_type": intent.intent_type.value,
                    "skin_type": intent.skin_type.value,
                    "concern": intent.concern,
                    "product_category": intent.product_category.value,
                    "ambiguity_score": intent.ambiguity_score,
                    "routing_confidence": intent.routing_confidence,
                    "task_completeness": intent.task_completeness,
                },
                ensure_ascii=False,
            ),
        )

        if intent.routing_confidence < 0.5:
            self._log("STEP", "目標 Agent 不明，先確認使用者要做的事")
            return self._ask_clarification("routing")

        # 商品複合需求要能一次執行，不得只因文字較長就要求再確認。
        if _needs_summary_confirmation(user_input, intent):
            confirm_msg = _build_confirm_message(self.state.pain_gain, intent)
            self.state.is_waiting_confirm = True
            self.state.add_turn("assistant", confirm_msg)
            return {
                "reply": confirm_msg,
                "quick_replies": [
                    {"label": "✅ 對，就是這樣", "value": "confirm_yes"},
                    {"label": "❌ 需要調整", "value": "confirm_no"},
                ],
                "intent": intent.model_dump(),
                "stage": "pain_gain_confirm",
            }

        # Agent 已確定，但資料不足時，只追問能讓該 Agent 開始工作的必要資訊。
        if intent.task_completeness < 1.0 and intent.intent_type in (
            IntentType.FIND_PRODUCT,
            IntentType.RECOMMENDATION,
        ):
            self._log("STEP", "產品 Agent 已確定，但缺少需求；只追問主要肌膚問題")
            return self._ask_clarification("concern")

        self._log("STEP", "意圖明確，直接分派")
        return self._do_dispatch(intent)

    def _handle_confirm_reply(self, user_input: str) -> dict:
        """使用者確認/修正需求摘要"""
        self.state.is_waiting_confirm = False

        # 使用者確認
        if _is_confirmation(user_input):
            self._log("CONFIRM", "使用者確認需求，直接分派")
            return self._do_dispatch(self.state.intent)

        # 使用者只說「不是」或按「需要調整」→ 保留原本的需求，請使用者說要改哪裡
        if _is_bare_rejection(user_input):
            self._log("CONFIRM", "使用者否定需求摘要，詢問要調整的項目")
            reply = (
                "好的，請直接告訴我哪裡需要調整，例如膚質、想解決的問題、品類或預算。"
            )
            self.state.is_waiting_confirm = True
            self.state.add_turn("assistant", reply)
            return {
                "reply": reply,
                "quick_replies": [{"label": "✅ 原本的就可以", "value": "confirm_yes"}],
                "intent": self.state.intent.model_dump() if self.state.intent else {},
                "stage": "pain_gain_confirm_adjust",
            }

        # 使用者要修正 → 重新收集
        self._log("CONFIRM", "使用者要修正需求")
        intent = parse_intent(
            user_query=user_input,
            session_history=self.state.history[:-1],
            long_term_summary=self._intent_memory_context(),
            model=self.model,
            routing_context=self._routing_context(),
            allow_reasoning_fallback=True,
        )
        if intent:
            self.state.intent = self._enrich_intent_from_memory(intent)

        confirm_msg = _build_confirm_message(self.state.pain_gain, self.state.intent)
        self.state.is_waiting_confirm = True
        self.state.add_turn("assistant", confirm_msg)
        return {
            "reply": f"了解！讓我重新整理一下：\n\n{confirm_msg}",
            "quick_replies": [
                {"label": "✅ 對，就是這樣", "value": "confirm_yes"},
                {"label": "❌ 需要調整", "value": "confirm_no"},
            ],
            "intent": self.state.intent.model_dump(),
            "stage": "pain_gain_confirm_retry",
        }

    def _handle_rank_feedback_reply(self, user_input: str) -> dict:
        """使用者對排序的回饋"""
        self.state.is_waiting_rank_feedback = False
        feedback_recorded = self.user_analysis_bridge.record_rank_feedback(
            user_input,
            self.state.last_products,
        )
        if not self.user_analysis_context:
            self.user_analysis_context = invoke_tool(
                "member.preferences",
                self.user_analysis_bridge.load,
                agent_id="root-orchestrator",
                payload={"user_id": str(self.user_id)},
                strict=True,
                basic_profile=self.basic_profile,
            )
        if feedback_recorded:
            # Rank feedback is an explicit learning boundary.  Persist one
            # snapshot here; normal intent dispatch remains read-only.
            self.user_analysis_context = self.user_analysis_bridge.persist_snapshot(
                self.user_analysis_context,
            )
        reply = _handle_rank_feedback(
            user_input, self.state.last_products, self.state.intent
        )
        self.state.add_turn("assistant", reply)
        return {
            "reply": reply,
            "quick_replies": [
                {"label": "重新推薦", "value": "cycle_change_condition"},
                {"label": "換搜尋條件", "value": "cycle_change_condition"},
                {"label": "我要記錄膚況", "value": "cycle_skin_tracking"},
            ],
            "intent": self.state.intent.model_dump() if self.state.intent else {},
            "stage": "rank_feedback_done",
        }

    def _compose_agent_reply(
        self,
        intent: IntentParseResult | None,
        raw_reply: str,
        *,
        user_query: str | None = None,
        turn_result: dict | None = None,
    ) -> str:
        """Generate directly with the existing GPT client; no polishing model."""
        if raw_reply == _knowledge_generated_reply.get():
            return raw_reply
        result = turn_result or {}
        products = result.get("products") or []
        facts = getattr(self, "_turn_product_result", None)
        messages = build_direct_answer_messages(
            user_query=user_query
            if user_query is not None
            else (intent.raw_query if intent else ""),
            profile_context=self._profile_summary_for_prompt(),
            history=self.state.history,
            intent=result.get("intent")
            or (intent.model_dump(mode="json") if intent else {}),
            tool_reply=raw_reply,
            product_result=facts,
            stage=str(result.get("stage") or ""),
            quick_replies=result.get("quick_replies") or [],
        )
        try:
            reply = _terra_client.complete(
                model=TERRA_MODEL,
                messages=messages,
                max_tokens=600,
                temperature=0.3,
                timeout_seconds=20,
            )
        except Exception as error:
            self._log("ANSWER", "GPT answer unavailable: " + type(error).__name__)
            # Preserve authoritative confirmations/safety facts on failure, no retry.
            return raw_reply
        terms = [
            str(p.get(k) or "")
            for p in products
            if isinstance(p, dict)
            for k in ("name", "brand")
        ]
        return clean_ingredient_display(reply, terms) if products else reply

    def _do_dispatch(self, intent: IntentParseResult) -> dict:
        """分派並回傳"""
        # A2A：膚況追蹤 context 併入訴求（有紀錄才生效）
        skin_context_started = time.perf_counter()
        skin_ctx = get_skin_context(self.memory.user_id)
        observe_pipeline_stage(
            "root",
            "skin_context",
            skin_context_started,
        )
        if not intent.product_turn and skin_ctx and skin_ctx.get("concern_hints"):
            current = intent.model_dump()
            added = [
                c
                for c in skin_ctx["concern_hints"]
                if c not in current.get("concern", [])
            ]
            if added:
                current.setdefault("concern", []).extend(added)
                try:
                    intent = IntentParseResult(**current)
                    self.state.intent = intent
                    self._log("SKIN_A2A", f"膚況紀錄補入訴求：{added}")
                except Exception as e:
                    self._log("SKIN_A2A", f"併入失敗：{e}")

        # Root 已完成原本的意圖判斷後，才把本輪選購訊號交給
        # UserAnalysisAgent。分析結果只作為推理背景與排序加權；
        # 不會反向改寫 intent，也不會改變要分派到哪個 Agent。
        user_analysis_dispatch_started = time.perf_counter()
        self.user_analysis_bridge.record_intent(
            intent,
            source_text=intent.raw_query,
        )
        if not self.user_analysis_context:
            self.user_analysis_context = invoke_tool(
                "member.preferences",
                self.user_analysis_bridge.load,
                agent_id="root-orchestrator",
                payload={"user_id": str(self.user_id)},
                strict=True,
                basic_profile=self.basic_profile,
            )
        self._apply_skin_product_context(skin_ctx)
        observe_pipeline_stage(
            "root",
            "user_analysis_dispatch",
            user_analysis_dispatch_started,
        )

        if intent.intent_type in PRODUCT_TYPES:
            self.state.product_intent = intent.model_copy(deep=True)
        agent_dispatch_started = time.perf_counter()
        raw_reply = self._dispatch(intent)
        observe_pipeline_stage(
            "root",
            "agent_dispatch",
            agent_dispatch_started,
        )

        reply = raw_reply
        self.state.add_turn("assistant", reply)

        memory_save_started = time.perf_counter()
        self.memory.update_from_intent(intent)
        self.memory.save()
        observe_pipeline_stage(
            "root",
            "memory_update_save",
            memory_save_started,
        )
        self._log("MEMORY", f"已更新：{self.memory.to_summary()}")
        route = (
            "skin_consult"
            if intent.intent_type
            in (
                IntentType.SYMPTOM_SOLVING,
                IntentType.KNOWLEDGE_QUERY,
            )
            else "product_search"
        )
        return {
            "reply": reply,
            "quick_replies": self._get_cycle_replies(intent),
            "intent": intent.model_dump(),
            "stage": "dispatch",
            "route": route,
            "products": (
                self.state.last_products if route == "product_search" else None
            ),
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

        self._log(
            "CLARIFICATION",
            (
                f"更新後 intent：skin={self.state.intent.skin_type.value}, "
                f"concern={self.state.intent.concern}, "
                f"category={self.state.intent.product_category.value}"
            ),
        )

        self._fix_unclear_intent()
        self._refresh_intent_scores()
        intent = self.state.intent
        if intent.routing_confidence < 0.5:
            return self._ask_clarification("routing")
        if intent.task_completeness < 1.0 and intent.intent_type in (
            IntentType.FIND_PRODUCT,
            IntentType.RECOMMENDATION,
        ):
            return self._ask_clarification("concern")
        self._log("STEP", "追問完成，分派")
        return self._do_dispatch(self.state.intent)
