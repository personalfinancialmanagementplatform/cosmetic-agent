"""Consume the existing parser's validated turn contract; no I/O or keyword router."""

from schemas.intent import IntentType
from agents.root.product_constraints import (
    PRODUCT_TYPES,
    apply_product_update,
    constraint_summary,
    constraint_quick_replies,
    missing_constraints_reply,
)


class SemanticTurnMixin:
    def _semantic_reply(self, text, stage, quick_replies=None):
        self.state.add_turn("assistant", text)
        return {
            "reply": text,
            "stage": stage,
            "quick_replies": quick_replies or [],
            "intent": self.state.intent.model_dump() if self.state.intent else {},
        }

    def _handle_semantic_intent(self, parsed):
        turn = parsed.product_turn
        previous = self.state.product_intent
        if (
            previous is None
            and self.state.intent
            and self.state.intent.intent_type in PRODUCT_TYPES
        ):
            previous = self.state.intent
        if turn is None:
            return self._semantic_reply(
                "這次的意思我還沒確認清楚，原有條件先保留。請告訴我想調整的內容。",
                "semantic_clarification",
            )
        if turn.mode in {"new_search", "refine"}:
            try:
                candidate = apply_product_update(previous, parsed)
                # The profile was already read once for this turn. Fill only a
                # genuinely unspecified skin type; never override edits/clears.
                profile = getattr(self, "basic_profile", {}) or {}
                skin = profile.get("skinType")
                if (
                    candidate.skin_type.value == "unknown"
                    and "skin_type" not in candidate.specified_product_fields
                    and skin in {"oily", "dry", "combination", "sensitive", "normal"}
                ):
                    data = candidate.model_dump()
                    data["skin_type"] = skin
                    data["pending_product_fields"] = [
                        f for f in data["pending_product_fields"] if f != "skin_type"
                    ]
                    candidate = type(candidate)(**data)
            except ValueError:
                return self._semantic_reply(
                    missing_constraints_reply([]), "semantic_clarification"
                )
            self.state.intent = candidate
            self.state.product_intent = candidate.model_copy(deep=True)
            self.state.active_flow = "product_search"
            self.state.is_waiting_confirm = False
            self.state.is_waiting_rank_feedback = False
            self.state.is_waiting_clarification = bool(candidate.pending_product_fields)
            self.state.clarify_dimension = (
                "product_constraints" if candidate.pending_product_fields else ""
            )
            self._refresh_intent_scores()
            if candidate.pending_product_fields:
                return self._semantic_reply(
                    constraint_summary(candidate)
                    + "\n\n"
                    + missing_constraints_reply(candidate.pending_product_fields),
                    "product_constraints_clarification",
                    constraint_quick_replies(candidate.pending_product_fields),
                )
            return self._do_dispatch(candidate)
        # A non-product turn cannot smuggle updates through a different route.
        if turn.edits and turn.mode != "question":
            return self._semantic_reply(
                missing_constraints_reply([]), "semantic_clarification"
            )
        if turn.mode == "social":
            return self._semantic_reply(
                "嗨！你想聊什麼，或需要我幫你找什麼保養品？", "small_talk"
            )
        if turn.mode == "correction":
            # Stop recycling a rejected topic; retain independent shopping constraints.
            self.state.context_reset_turn = self.state.turn_count
            self.state.history = [{"role": "user", "content": parsed.raw_query}]
            self.state.active_flow = "auto"
            self.state.is_waiting_confirm = False
            return self._semantic_reply(
                "抱歉，剛才理解錯了。我會以你現在的說明為準，不再沿用剛才的前提。你想了解或調整什麼？",
                "context_correction",
            )
        if (
            turn.mode == "question"
            and turn.resolved_query
            and turn.resolved_query.strip()
        ):
            current = parsed
            if turn.edits:
                # A question can also update several preferences without shopping.
                edit_turn = turn.model_copy(
                    update={"mode": "refine" if previous else "new_search"}
                )
                update = parsed.model_copy(
                    update={
                        "intent_type": IntentType.FIND_PRODUCT,
                        "product_turn": edit_turn,
                    }
                )
                try:
                    candidate = apply_product_update(previous, update)
                except ValueError:
                    return self._semantic_reply(
                        missing_constraints_reply([]), "semantic_clarification"
                    )
                self.state.product_intent = candidate.model_copy(deep=True)
                current = candidate.model_copy(
                    update={"product_turn": turn, "managed_product_constraints": False}
                )
            self.state.intent = current.model_copy(
                update={
                    "intent_type": IntentType.KNOWLEDGE_QUERY,
                    "raw_query": turn.resolved_query.strip(),
                }
            )
            self._refresh_intent_scores()
            return self._do_dispatch(self.state.intent)
        return self._semantic_reply(
            "你想了解哪個問題，或調整哪些條件？我會保留已確認的需求。",
            "semantic_clarification",
        )
