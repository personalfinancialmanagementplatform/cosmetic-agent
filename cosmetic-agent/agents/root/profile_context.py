"""Profile/memory integration on the orchestrator-owned state and injected bridges."""

from typing import Optional
from schemas.intent import IntentParseResult, calculate_ambiguity_score


class ProfileContextMixin:
    def _memory_prompt(self) -> str:
        from agents.root.product_constraints import constraint_summary

        intent = self.state.intent
        parts = [self._profile_summary_for_prompt()]
        if intent and intent.managed_product_constraints:
            parts.append(constraint_summary(intent))
        # Include user statements, never old assistant guesses, even on semantic turns.
        recent = [
            str(t.get("content") or "")[:1200]
            for t in self.state.history
            if t.get("role") == "user"
        ][-8:]
        if recent:
            parts.append("【本對話使用者陳述，後者較新】\n" + "\n".join(recent))
        if not self.state.context_reset_turn and self._turn_memory:
            parts.append(self._turn_memory.prompt)
        parts.append(
            "以最新明確陳述為準，舊資料只補充相關背景；本輪多個需求一起討論，不自行延伸舊前提。"
        )
        return "\n\n".join(part for part in parts if part)

    def _intent_memory_context(self) -> str:
        parts = [self._profile_summary_for_prompt()]
        if self._turn_memory and not self.state.context_reset_turn:
            parts.append(self._turn_memory.zep_context)
        return "\n\n".join(part for part in parts if part)

    def refresh_profile_context(self) -> dict:
        """Reload the canonical member profile and mirror safe fields to Zep."""
        self.basic_profile = self.profile_bridge.refresh(
            memory=self.memory,
        )
        self._profile_load_error = ""
        return self.basic_profile

    def _profile_summary_for_prompt(self) -> str:
        parts = []
        verified_profile = self.profile_bridge.build_prompt_context(
            self.basic_profile,
        )
        consumer_profile = self.user_analysis_bridge.build_prompt_context(
            self.user_analysis_context,
        )
        zep_summary = self.memory.to_summary() or ""

        if verified_profile:
            parts.append(verified_profile)
        if consumer_profile:
            parts.append(consumer_profile)
        if zep_summary:
            parts.append("【長期對話偏好】\n" + zep_summary)

        return "\n\n".join(parts)

    def _prepare_profile_context(
        self,
        user_input: str,
    ) -> None:
        """
        每輪重新載入正式基本資料。

        聊天內容只作為本輪推理參考，
        不直接修改使用者正式基本資料。
        正式資料只能從基本資料頁儲存。
        """

        # 明確清除舊的聊天同步結果，
        # 避免上一輪的更新狀態被重複使用。
        self._pending_profile_sync = None

        try:
            self.refresh_profile_context()
        except Exception as error:
            self.basic_profile = {}
            self._profile_load_error = str(error)
            self._log(
                "PROFILE",
                f"載入基本資料失敗：{error}",
            )

    def _handle_profile_interaction(
        self,
        user_input: str,
    ) -> Optional[dict]:
        """
        回答使用者對自己基本資料的查詢。

        此函式只讀取資料，不進行任何資料庫寫入。
        """

        profile_reply = self.profile_bridge.answer_profile_question(
            message=user_input,
            profile=self.basic_profile,
        )

        if not profile_reply:
            return None

        if self._profile_load_error:
            profile_reply = "目前無法讀取您的基本資料，請稍後再試。"

        self.state.add_turn(
            "assistant",
            profile_reply,
        )

        return {
            "reply": profile_reply,
            "quick_replies": [],
            "intent": {},
            "stage": "profile_query",
        }

    def _product_personalization_context(
        self,
        intent: IntentParseResult,
        *,
        disliked_ingredients: list[str],
    ) -> dict:
        """Return only the recommendation signals actually applied this turn."""
        if intent.managed_product_constraints:
            from agents.root.product_constraints import constraint_summary

            applied = [constraint_summary(intent)]
            if disliked_ingredients:
                applied.append(
                    "避開：" + "、".join(dict.fromkeys(disliked_ingredients))
                )
            return {"applied": applied}
        applied: list[str] = []
        skin_value = str(getattr(intent.skin_type, "value", intent.skin_type) or "")
        if skin_value and skin_value != "unknown":
            applied.append(f"膚質：{self._skin_label(skin_value)}")

        avoid = list(
            dict.fromkeys(
                str(item).strip() for item in disliked_ingredients if str(item).strip()
            )
        )
        if avoid:
            applied.append("避開：" + "、".join(avoid[:3]))

        history_concerns = [
            str(item).strip()
            for item in self.user_analysis_context.get("skin_history_concerns", [])
            if str(item).strip()
        ]
        if history_concerns:
            applied.append("近期膚況：" + "、".join(history_concerns[:3]))

        textures = [
            str(item).strip()
            for item in self.user_analysis_context.get("preferred_textures", [])
            if str(item).strip()
        ]
        if textures:
            applied.append("質地偏好：" + "、".join(textures[:2]))

        budget = getattr(
            intent, "budget_range", None
        ) or self.user_analysis_context.get("budget_max")
        if budget:
            budget_text = str(budget).strip()
            if budget_text.replace(".", "", 1).isdigit():
                budget_text = f"NT${budget_text} 以內"
            applied.append("預算：" + budget_text)

        return {"applied": applied}

    def _apply_skin_product_context(self, skin_context: dict | None) -> None:
        """Merge deterministic history signals without overwriting saved preferences."""
        if not skin_context:
            return
        self.user_analysis_context["skin_history_concerns"] = list(
            skin_context.get("concern_hints") or []
        )
        self.user_analysis_context["skin_history_risk_flags"] = list(
            skin_context.get("risk_flags") or []
        )
        if not self.user_analysis_context.get(
            "preferred_textures"
        ) and skin_context.get("preference_hints"):
            self.user_analysis_context["preferred_textures"] = list(
                skin_context["preference_hints"]
            )
        if not self.user_analysis_context.get("budget_max") and skin_context.get(
            "budget_max_hint"
        ):
            self.user_analysis_context["budget_max"] = skin_context["budget_max_hint"]

    def _enrich_intent_from_memory(
        self, intent: IntentParseResult
    ) -> IntentParseResult:
        if intent is None:
            return intent
        current = intent.model_dump()
        changed = False
        if current["skin_type"] == "unknown" and self.memory.get("skin_type"):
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
                memory_skin.lower(),
                skin_type_map.get(memory_skin),
            )

            if normalized_skin:
                current["skin_type"] = normalized_skin
                self._log(
                    "MEMORY",
                    f"補入膚質：{memory_skin} -> {normalized_skin}",
                )
                changed = True
        if not current["concern"] and self.memory.get("concerns"):
            current["concern"] = self.memory.get("concerns")[-2:]
            self._log("MEMORY", f"補入訴求：{current['concern']}")
            changed = True
        if not current["concern"] and self.user_analysis_context.get(
            "preferred_effects"
        ):
            current["concern"] = self.user_analysis_context.get("preferred_effects")[:2]
            self._log("偏好", f"補入長期功效偏好：{current['concern']}")
            changed = True
        raw_query = str(current.get("raw_query") or "")
        no_budget_markers = (
            "\u50f9\u683c\u4e0d\u9650",
            "\u50f9\u9322\u4e0d\u9650",
            "\u9810\u7b97\u4e0d\u9650",
            "\u4e0d\u9650\u9810\u7b97",
            "\u6c92\u6709\u9810\u7b97\u9650\u5236",
            "\u4e0d\u8a2d\u9810\u7b97",
        )
        explicitly_unlimited_budget = any(
            marker in raw_query for marker in no_budget_markers
        )
        if (
            not explicitly_unlimited_budget
            and not current.get("budget_range")
            and self.memory.get("budget_range")
        ):
            current["budget_range"] = self.memory.get("budget_range")
            self._log("MEMORY", f"補入預算：{current['budget_range']}")
            changed = True
        if (
            not explicitly_unlimited_budget
            and not current.get("budget_range")
            and self.user_analysis_context.get("budget_max")
        ):
            current["budget_range"] = (
                f"{self.user_analysis_context['budget_max']}元以內"
            )
            self._log("偏好", f"補入常用預算：{current['budget_range']}")
            changed = True
        if str(current.get("texture_preference") or "") in {
            "",
            "不明",
        } and self.user_analysis_context.get("preferred_textures"):
            known_textures = {"清爽", "滋潤", "凝膠", "乳霜", "油類"}
            preferred_texture = next(
                (
                    str(value).strip()
                    for value in self.user_analysis_context["preferred_textures"]
                    if str(value).strip() in known_textures
                ),
                "",
            )
            if preferred_texture:
                current["texture_preference"] = preferred_texture
                self._log("偏好", f"補入質地偏好：{preferred_texture}")
                changed = True
        if changed:
            try:
                if current.get("intent_type") == "unclear":
                    if current.get("product_category", "不明") != "不明":
                        current["intent_type"] = "find_product"
                    elif current.get("concern"):
                        current["intent_type"] = "symptom_solving"
                    else:
                        current["intent_type"] = "recommendation"
                    self._log("MEMORY", f"修正 intent_type：{current['intent_type']}")
                new_intent = IntentParseResult(**current)
                new_intent.ambiguity_score = calculate_ambiguity_score(new_intent)
                self._log(
                    "MEMORY", f"補齊後 ambiguity_score：{new_intent.ambiguity_score}"
                )
                return new_intent
            except Exception as e:
                self._log("ERROR", f"補齊 intent 失敗：{e}")
                return intent
        return intent
