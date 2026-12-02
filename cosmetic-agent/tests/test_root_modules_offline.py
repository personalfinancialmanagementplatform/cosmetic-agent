"""Root's extracted modules preserve turn state, constraints and displayed evidence."""

from types import SimpleNamespace

from agents.root import conversation_state
from agents.root.clarification import ClarificationMixin
from agents.root.conversation_prompts import (
    _is_confirmation,
    _is_bare_rejection,
    _merge_product_refinement_intent,
    _clean_internal_user_message,
)
from agents.root.product_presentation import format_ranked_products
from agents.root.profile_context import ProfileContextMixin
from schemas.intent import IntentParseResult, IntentType, ProductCategory, SkinType


def test_confirmation_does_not_accept_new_constraints_as_yes():
    assert _is_confirmation("好，謝謝")
    assert _is_confirmation("confirm_yes")
    assert not _is_confirmation("好，但預算改成三百元")
    assert _is_bare_rejection("不是")
    assert not _is_bare_rejection("不要香精")
    assert _clean_internal_user_message("__knowledge_consult__:保濕") == "保濕"


def test_refinement_preserves_hard_constraints_without_mutating_previous_intent():
    previous = IntentParseResult(
        raw_query="找保濕乳液",
        intent_type=IntentType.FIND_PRODUCT,
        skin_type=SkinType.DRY,
        product_category=ProductCategory.LOTION,
        concern=["保濕"],
        budget_range="500",
    )
    snapshot = previous.model_dump()
    current = IntentParseResult(
        intent_type=IntentType.FIND_PRODUCT, raw_query="再換一批"
    )
    merged = _merge_product_refinement_intent(previous, current, "再換一批")
    assert merged.skin_type == SkinType.DRY
    assert merged.product_category == ProductCategory.LOTION
    assert merged.concern == ["保濕"]
    assert merged.budget_range == "500"
    assert previous.model_dump() == snapshot
    assert current.budget_range is None


def test_conversation_history_is_bounded_and_isolated(monkeypatch):
    monkeypatch.setattr(conversation_state, "_MAX_SESSION_HISTORY_MESSAGES", 4)
    monkeypatch.setattr(conversation_state, "_MAX_SESSION_HISTORY_CHARS", 50)
    first = conversation_state.ConversationState()
    second = conversation_state.ConversationState()
    for i in range(5):
        first.add_turn("user", str(i) * 20)
    assert len(first.history) == 2
    assert first.turn_count == 5
    assert first.history[-1]["content"] == "4" * 20
    assert second.history == []
    first.reset()
    assert first.history == [] and first.turn_count == 0


def test_clarification_keeps_existing_flow_and_labels():
    agent = ClarificationMixin()
    agent.state = conversation_state.ConversationState()
    agent._log = lambda *args: None
    agent.state.intent = IntentParseResult(
        intent_type=IntentType.FIND_PRODUCT, raw_query="找產品"
    )
    assert agent._next_missing_dimension() == "skin_type"
    assert agent._normalize_clarification_answer("skin_type", "乾性肌") == "dry"
    result = agent._ask_clarification("skin_type")
    assert result["quick_replies"]
    assert agent.state.is_waiting_clarification
    assert agent.state.clarify_dimension == "skin_type"
    assert agent._normalize_cycle_action("調整推薦條件") == "cycle_change_condition"


def test_profile_failure_clears_stale_profile_and_uses_safe_reply():
    agent = ProfileContextMixin()
    agent.state = conversation_state.ConversationState()

    def unavailable(**kwargs):
        raise RuntimeError("private connection detail")

    agent.profile_bridge = SimpleNamespace(
        refresh=unavailable, answer_profile_question=lambda **k: "cached name"
    )
    agent.memory = {}
    agent.basic_profile = {"name": "old user"}
    agent._log = lambda *args: None
    agent._prepare_profile_context("我的膚質")
    assert agent.basic_profile == {}
    response = agent._handle_profile_interaction("我的膚質")
    assert "目前無法讀取" in response["reply"]
    assert "private" not in response["reply"]
    assert "old user" not in response["reply"]


def test_product_presenter_preserves_ranking_and_ignores_generated_intro():
    intent = IntentParseResult(
        intent_type=IntentType.FIND_PRODUCT, raw_query="保濕", concern=["保濕"]
    )
    products = [
        {
            "id": str(i),
            "name": "測試商品" + str(i),
            "brand": "Demo",
            "price": 300 + i,
            "ingredients": ["甘油"],
            "sources": [{"url": "https://example.test/" + str(i)}],
        }
        for i in range(4)
    ]
    result = {"products": products, "warnings": [], "terra_intro": "unused intro"}
    calls = []

    def clean(text, protected):
        calls.append(protected)
        return text

    text = format_ranked_products(result, {}, intent, clean_ingredient_display=clean)
    assert text.index("測試商品0") < text.index("測試商品1") < text.index("測試商品2")
    assert "測試商品3" not in text
    assert "unused intro" not in text
    assert "https://example.test/0" in text
    assert "測試商品0" in calls[0]
    assert len(products) == 4
