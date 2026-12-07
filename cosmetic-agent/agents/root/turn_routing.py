"""Route one conversation turn before dispatch, with explicit external adapters.

This module owns turn precedence (navigation, safety, tracking and product flow).
It never constructs a model or a database client.
"""

import os
from dataclasses import dataclass
from typing import Any, Callable
from schemas.intent import IntentParseResult, IntentType
from app.services.knowledge_errors import KnowledgeServiceUnavailable
from agents.root.conversation_prompts import (
    _clean_internal_user_message,
    _explicit_skin_consult_intent,
)


@dataclass(frozen=True)
class TurnServices:
    classify_dialogue_route: Callable[..., Any]
    conversation_recall_reply: Callable[..., Any]
    classify_freshness_query: Callable[..., Any]
    build_weather_reply: Callable[..., Any]
    build_freshness_guard_reply: Callable[..., Any]
    guard_input: Callable[..., Any]
    _run_knowledge_agent: Callable[..., Any]
    looks_like_experience: Callable[..., Any]
    resolve_product_turn: Callable[..., Any]


class TurnRoutingMixin:
    # The orchestrator supplies the adapters for each turn. Tests can use fakes.
    turn_services: TurnServices

    def _process_current_turn(
        self,
        user_input: str,
        conversation_flow: str | None = None,
        explicit_action: str | None = None,
        on_delta=None,
        freshness_context: dict | None = None,
    ) -> dict:
        services = self.turn_services
        if conversation_flow in {
            "product_search",
            "skin_record",
            "skin_consult",
            "auto",
        }:
            self.state.active_flow = conversation_flow
        elif (
            self.state.active_flow == "skin_record"
            and not self.state.is_waiting_skin_tracking
            and self.state.skin_session is None
        ):
            # Recover conversations completed before skin-record flow release existed.
            self.state.active_flow = "auto"
        self.state.add_turn("user", _clean_internal_user_message(user_input))
        self._log("INPUT", f"turn={self.state.turn_count}, input={user_input!r}")

        # 緊急症狀只看本句文字，必須先於任何資料查詢與多輪狀態，
        # 避免「我是什麼膚質？…呼吸困難」被基本資料查詢先接走。
        emergency_route = services.classify_dialogue_route(user_input)
        if emergency_route and emergency_route["route"] == "emergency":
            return self._emergency_result(emergency_route["reason"])

        # 基本資料查詢與純資料更新不交給 LLM 猜測，也必須放在
        # Input Guard 與多輪狀態之前，避免「我是什麼膚質」被誤攔截。
        profile_result = self._handle_profile_interaction(user_input)
        if profile_result is not None:
            return profile_result

        routing_context = self._routing_context()
        dialogue_route = services.classify_dialogue_route(
            user_input,
            conversation_flow=self.state.active_flow,
            current_step=routing_context["current_step"],
            structured_state=routing_context,
            history=self.state.history[:-1],
            action=explicit_action,
        )
        if dialogue_route and dialogue_route["route"] == "emergency":
            return self._emergency_result(dialogue_route["reason"])

        if dialogue_route and dialogue_route["route"] == "action":
            return self._handle_structured_action(
                dialogue_route.get("action", ""),
                _clean_internal_user_message(user_input),
            )

        navigation_route = dialogue_route.get("route") if dialogue_route else None
        if navigation_route in {"small_talk", "incomplete"} or (
            self.state.active_flow == "skin_consult"
            and navigation_route in {"skin_record", "multi_intent"}
        ):
            return self._handle_navigation_route(navigation_route, user_input)

        recall_reply = None
        if self._turn_memory and self._turn_memory.context_loaded:
            recall_reply = services.conversation_recall_reply(
                user_input,
                self._turn_memory.zep_context,
            )
        if recall_reply is not None:
            self._log(
                "MEMORY",
                "使用同一 conversation 的明確使用者陳述回答回憶問題",
            )
            return {
                "reply": recall_reply,
                "quick_replies": [],
                "intent": {
                    "intent_type": IntentType.KNOWLEDGE_QUERY.value,
                },
                "stage": "dispatch",
            }

        # ── Fresh external-data gate (no model call) ──
        # Weather is the first enabled domain.  Other volatile domains are
        # classified by the service but remain outside this skincare agent.
        if os.getenv("TEMPORAL_FRESHNESS_GUARD_ENABLED", "1").strip().lower() not in {
            "0",
            "false",
            "off",
            "no",
        }:
            freshness_decision = (freshness_context or {}).get(
                "decision"
            ) or services.classify_freshness_query(user_input)
            if freshness_decision and freshness_decision["requires_external_data"]:
                self._log(
                    "FRESHNESS_GUARD",
                    ",".join(freshness_decision["reason_codes"]),
                )
                grounded_reply = services.build_weather_reply(freshness_context or {})
                return {
                    "reply": grounded_reply
                    or services.build_freshness_guard_reply(freshness_decision),
                    "quick_replies": [],
                    "intent": {"intent_type": IntentType.KNOWLEDGE_QUERY.value},
                    "stage": "freshness_grounded"
                    if grounded_reply
                    else "freshness_guard",
                    "route": "skin_consult" if grounded_reply else "clarify",
                    "freshness": freshness_decision,
                    "weather": (freshness_context or {}).get("observation"),
                }

        # ── Default question deterministic routing ──
        #
        # 這兩類入口不交給 LLM 自由判斷：
        #
        # 1. 「你最想改善哪個肌膚問題？」
        #    → 固定進 concern clarification
        #
        # 2. 「你的/我的膚質最適合哪個保養品？」
        #    → 有已知膚質：改寫成明確商品推薦 query
        #    → 無已知膚質：固定進 skin_type clarification
        #
        normalized_input = user_input.strip().replace("？", "").replace("?", "")

        concern_default_triggers = (
            "你最想改善哪個肌膚問題",
            "您最想改善哪個肌膚問題",
            "我最想改善哪個肌膚問題",
        )

        if any(trigger in normalized_input for trigger in concern_default_triggers):
            self.state.intent = IntentParseResult(
                raw_query=user_input,
            )
            return self._ask_clarification("concern")

        skin_product_triggers = (
            "你的膚質最適合哪個保養品",
            "我的膚質最適合哪個保養品",
            "依我的膚質推薦保養品",
            "依膚質推薦保養品",
            "什麼保養品適合我的膚質",
            "什麼保養品最適合我的膚質",
        )

        if any(trigger in normalized_input for trigger in skin_product_triggers):
            memory_skin = str(self.memory.get("skin_type") or "").strip()

            skin_type_map = {
                "油性肌": "oily",
                "油肌": "oily",
                "oily": "oily",
                "乾性肌": "dry",
                "乾肌": "dry",
                "dry": "dry",
                "混合肌": "combination",
                "混合性肌": "combination",
                "combination": "combination",
                "敏感肌": "sensitive",
                "sensitive": "sensitive",
                "中性肌": "normal",
                "normal": "normal",
            }

            normalized_skin = skin_type_map.get(
                memory_skin.lower()
            ) or skin_type_map.get(memory_skin)

            if not normalized_skin:
                self.state.intent = IntentParseResult(
                    raw_query=user_input,
                )
                return self._ask_clarification("skin_type")

            skin_zh_map = {
                "oily": "油性肌",
                "dry": "乾性肌",
                "combination": "混合肌",
                "sensitive": "敏感肌",
                "normal": "中性肌",
            }

            original_input = user_input

            user_input = f"{skin_zh_map[normalized_skin]}找適合的保養品"

            self._log(
                "DEFAULT_ROUTE",
                (f"{original_input!r} -> {user_input!r}"),
            )

        # ── Unsupported product category guard ──
        # 商品資料庫目前沒有粉底液。
        # 不可因 category 無法解析，就 fallback 成一般保養品推薦。
        normalized_product_input = user_input.strip().replace(" ", "")

        unsupported_product_terms = ("粉底液",)

        matched_unsupported_product = next(
            (
                term
                for term in unsupported_product_terms
                if term in normalized_product_input
            ),
            None,
        )

        if matched_unsupported_product:
            self._log(
                "UNSUPPORTED_PRODUCT",
                f"目前資料庫未支援：{matched_unsupported_product}",
            )

            return {
                "reply": (
                    f"目前商品資料庫還沒有「{matched_unsupported_product}」的資料，"
                    "所以我不會用其他保養品代替推薦。"
                    "目前可以幫你找洗面乳、化妝水、精華液、乳液／乳霜、"
                    "面膜、防曬乳或保濕棉片。"
                ),
                "quick_replies": [
                    {"label": "精華液", "value": "精華液"},
                    {"label": "乳液／乳霜", "value": "乳液"},
                    {"label": "面膜", "value": "面膜"},
                    {"label": "防曬乳", "value": "防曬乳"},
                ],
                "intent": {},
                "stage": "clarification_unsupported_product",
            }

        # ── ① Input Guard（最前面）──
        # 按鈕指令（cycle_/confirm_/skip）不用檢查
        # Normalize quick-reply values and persisted display labels before Guard/LLM.
        if not self.state.is_waiting_clarification:
            cycle_action = self._normalize_cycle_action(user_input)
            if cycle_action:
                return self._handle_cycle_action(cycle_action)

        if (
            not self.state.is_waiting_skin_tracking
            and not user_input.startswith(("__", "cycle_", "confirm_"))
            and user_input.strip() not in ["skip", "⏭️ 跳過", "跳過"]
        ):
            guard = services.guard_input(user_input)
            if not guard["allowed"]:
                self._log("GUARD", f"攔截：{guard['reason']}")
                return {
                    "reply": guard.get("reply", "請輸入與保養相關的問題喔！"),
                    "quick_replies": [],
                    "intent": {},
                    "stage": f"guarded_{guard['reason']}",
                }

        # ── ② Cycle 指令 ──
        if user_input.startswith("cycle_"):
            return self._handle_cycle_action(user_input)

        if (
            not user_input.startswith(("__", "cycle_", "confirm_"))
            and user_input.strip() not in {"skip", "⏭️ 跳過", "跳過"}
            and not self.state.is_waiting_skin_tracking
            and not self.state.is_waiting_experience_product
            and not self.state.is_waiting_experience_detail
            and navigation_route not in {"skin_record", "multi_intent"}
        ):
            return self._handle_new_input(
                user_input,
                routing_context=routing_context,
                allow_reasoning_fallback=False,
            )

        # Flow metadata selects consultation without altering the user's text.
        # Retain legacy quick replies, but navigation/actions above always win.
        legacy_consult = user_input.startswith("__knowledge_consult__:")
        if legacy_consult or (
            self.state.active_flow == "skin_consult"
            and navigation_route == "skin_consult"
        ):
            knowledge_query = (
                _clean_internal_user_message(user_input)
                if legacy_consult
                else user_input.strip()
            )
            self._clear_experience_state()
            self._clear_skin_tracking_state()
            self.state.is_waiting_clarification = False
            self.state.clarify_dimension = ""
            self.state.is_waiting_confirm = False
            self.state.is_waiting_rank_feedback = False
            self.state.active_flow = "skin_consult"
            try:
                knowledge_result = services._run_knowledge_agent(
                    user_query=knowledge_query,
                    user_skin_type="unknown",
                    session_id=f"{self.user_id}:{self.conversation_id}",
                    memory_context=self._memory_prompt(),
                    parsed_intent=_explicit_skin_consult_intent(knowledge_query),
                    on_delta=on_delta,
                )
                knowledge_reply = knowledge_result["reply"]
            except KnowledgeServiceUnavailable as error:
                self._log("WARNING", f"knowledge_consult 查詢失敗：{error.error_code}")
                raise
            return {
                "reply": knowledge_reply,
                "intent": {
                    "intent_type": IntentType.KNOWLEDGE_QUERY.value,
                },
                "stage": "dispatch",
                "route": "skin_consult",
            }

        # ── ③ 膚況紀錄多輪流程 ──
        # 進入 Skin Tracking 後，下一句必須優先交回 Skin Tracking Agent，
        # 不再送進一般 intent_parser，直到 Agent 回傳 done=True。
        if self.state.is_waiting_skin_tracking:
            return self._handle_skin_tracking_input(user_input)

        # ── ④ 商品購買／使用經驗（優先於 clarification）──
        # 等待商品品牌／感受期間，使用者可能直接換話題。
        # 例如「我想問 A 酸功用是什麼」應離開商品經驗狀態，
        # 再由 intent_parser 判斷並交給 Knowledge Agent。
        if (
            self.state.is_waiting_experience_product
            or self.state.is_waiting_experience_detail
        ) and self._is_experience_topic_switch(user_input):
            self._clear_experience_state()
            self.state.is_waiting_clarification = False
            self.state.clarify_dimension = ""
            self._log("EXPERIENCE", "偵測到新話題，退出商品經驗等待狀態")
            return self._handle_new_input(
                user_input,
                ignore_history=True,
            )

        is_experience_input = services.looks_like_experience(user_input)
        if (
            is_experience_input
            and self.state.is_waiting_clarification
            and self.state.clarify_dimension == "routing"
        ):
            self.state.is_waiting_clarification = False
            self.state.clarify_dimension = ""

        if (
            self.state.is_waiting_experience_product
            or self.state.is_waiting_experience_detail
            or is_experience_input
        ):
            experience_result = self._handle_experience_input(user_input)
            if experience_result is not None:
                return experience_result

        # ── ⑤ 等待排序回饋 ──
        if self.state.is_waiting_rank_feedback:
            return self._handle_rank_feedback_reply(user_input)

        # ── ⑥ 等待需求確認 ──
        if self.state.is_waiting_confirm:
            return self._handle_confirm_reply(user_input)

        # ── ⑦ 等待 clarification ──
        if self.state.is_waiting_clarification:
            normalized = self._normalize_clarification_answer(
                self.state.clarify_dimension,
                user_input,
            )
            if normalized is not None:
                return self._handle_clarification_reply(normalized)

            # 使用者插入了另一段話，不可硬當成上一題的答案。
            self.state.is_waiting_clarification = False
            self.state.clarify_dimension = ""
            self._log("CLARIFICATION", "偵測到插話，改按新輸入重新理解")

        product_turn = services.resolve_product_turn(
            user_input,
            conversation_flow=self.state.active_flow,
            current_step=routing_context["current_step"],
            structured_state=routing_context,
            action=explicit_action,
        )
        guarded_route = dialogue_route.get("route") if dialogue_route else None
        if not product_turn["requires_intent_parser"] and guarded_route not in {
            "small_talk",
            "skin_record",
            "multi_intent",
        }:
            return self._handle_resolved_product_turn(user_input, product_turn)

        if dialogue_route:
            route = dialogue_route["route"]
            self._log("ROUTE_GUARD", f"{route}：{dialogue_route['reason']}")

            if route in {
                "small_talk",
                "incomplete",
                "skin_record",
                "clarify",
                "multi_intent",
            }:
                return self._handle_navigation_route(route, user_input)

            if route == "product_search":
                return self._handle_new_input(
                    user_input,
                    routing_context=routing_context,
                    allow_reasoning_fallback=True,
                )

            if route == "skin_consult":
                self.state.intent = IntentParseResult(
                    intent_type=IntentType.KNOWLEDGE_QUERY,
                    raw_query=user_input,
                )
                self._refresh_intent_scores()
                return self._do_dispatch(self.state.intent)

        # ── ⑧ 新輸入 ──
        return self._handle_new_input(
            user_input,
            routing_context=routing_context,
        )
