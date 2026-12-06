from types import SimpleNamespace

import agents.root.orchestrator as root_orchestrator
from agents.root.orchestrator import RootAgentOrchestrator, _explicit_skin_consult_intent
from schemas.intent import (
    IntentParseResult,
    IntentType,
    ProductCategory,
    calculate_routing_confidence,
    calculate_task_completeness,
)
from tools.agent.intent_parser import _apply_obvious_product_route_guard


def _result(
    intent_type: IntentType,
    *,
    concern: list[str] | None = None,
    product_category: ProductCategory = ProductCategory.UNKNOWN,
) -> IntentParseResult:
    return IntentParseResult(
        intent_type=intent_type,
        concern=concern or [],
        product_category=product_category,
        raw_query="測試問題",
    )


def test_explicit_skin_consult_reuses_known_intent_without_model_parse():
    parsed = _explicit_skin_consult_intent("臉頰乾燥泛紅怎麼辦？")

    assert parsed.intent_type == IntentType.SYMPTOM_SOLVING
    assert parsed.raw_query == "臉頰乾燥泛紅怎麼辦？"
    assert parsed.routing_confidence == 1.0
    assert parsed.task_completeness == 1.0
    assert parsed.ambiguity_score == 0.0


def test_explicit_skin_consult_keeps_raw_text_across_turns(monkeypatch):
    calls = []

    def fake_knowledge_agent_run(**kwargs):
        calls.append(kwargs)
        return {"reply": f"回答：{kwargs['user_query']}"}

    monkeypatch.setattr(
        root_orchestrator,
        "knowledge_agent_run",
        fake_knowledge_agent_run,
    )
    root = RootAgentOrchestrator.__new__(RootAgentOrchestrator)
    root.user_id = "user-1"
    root.conversation_id = "conversation-1"
    root._memory_prompt = lambda: "既有對話"
    root._log = lambda *args: None

    first = root._handle_explicit_skin_consult("臉頰乾燥泛紅怎麼辦？")
    second = root._handle_explicit_skin_consult("那白天也要加強保濕嗎？")

    assert [call["user_query"] for call in calls] == [
        "臉頰乾燥泛紅怎麼辦？",
        "那白天也要加強保濕嗎？",
    ]
    assert all(call["session_id"] == "user-1:conversation-1" for call in calls)
    assert all("__knowledge_consult__" not in call["user_query"] for call in calls)
    assert first["route"] == "skin_consult"
    assert second["route"] == "skin_consult"


def _offline_multiturn_root(monkeypatch):
    """Real turn routing with only external services replaced by fakes."""
    root = RootAgentOrchestrator.__new__(RootAgentOrchestrator)
    root.state = root_orchestrator.ConversationState()
    root.user_id = "offline-user"
    root.conversation_id = "offline-conversation"
    root._turn_memory = None
    root._abandoned_skin_draft = False
    root._log = lambda *args: None
    root._memory_prompt = lambda: "offline conversation"
    root._handle_profile_interaction = lambda _text: None
    monkeypatch.setenv("TEMPORAL_FRESHNESS_GUARD_ENABLED", "0")
    monkeypatch.setattr(root_orchestrator, "guard_input", lambda _text: {"allowed": True})
    return root


def test_two_consult_turns_keep_user_messages_and_session(monkeypatch):
    root = _offline_multiturn_root(monkeypatch)
    calls = []
    def knowledge(**kwargs):
        calls.append(kwargs)
        return {"reply": "模擬知識回覆"}
    monkeypatch.setattr(root_orchestrator, "knowledge_agent_run", knowledge)
    first = root._process_current_turn("臉頰乾燥泛紅怎麼辦？", conversation_flow="skin_consult")
    second = root._process_current_turn("那白天也要加強保濕嗎？", conversation_flow="skin_consult")
    assert [first["route"], second["route"]] == ["skin_consult", "skin_consult"]
    assert [item["user_query"] for item in calls] == ["臉頰乾燥泛紅怎麼辦？", "那白天也要加強保濕嗎？"]
    assert all(item["session_id"] == "offline-user:offline-conversation" for item in calls)
    assert root.state.turn_count == 2


def test_emergency_interrupts_an_existing_consult_before_knowledge_call(monkeypatch):
    root = _offline_multiturn_root(monkeypatch)
    calls = []
    monkeypatch.setattr(root_orchestrator, "knowledge_agent_run", lambda **kw: calls.append(kw) or {"reply": "模擬回覆"})
    root._process_current_turn("臉頰乾燥怎麼辦？", conversation_flow="skin_consult")
    result = root._process_current_turn("嘴唇腫而且喘不過氣", conversation_flow="skin_consult")
    assert result["route"] == "emergency"
    assert len(calls) == 1


def test_followup_comparison_keeps_existing_products(monkeypatch):
    root = _offline_multiturn_root(monkeypatch)
    root.state.active_flow = "product_search"
    root.state.last_products = [
        {"id": "one", "name": "乳霜甲", "brand": "品牌甲", "price": 300, "ingredients": ["甘油"]},
        {"id": "two", "name": "乳霜乙", "brand": "品牌乙", "price": 400, "ingredients": ["神經醯胺"]},
    ]
    original = list(root.state.last_products)
    result = root._process_current_turn("比較剛剛這兩款哪個保濕？", conversation_flow="product_search")
    assert result["stage"] == "product_comparison"
    assert "乳霜甲" in result["reply"] and "乳霜乙" in result["reply"]
    assert root.state.last_products == original


def test_record_draft_actions_stay_in_order_until_confirmation(monkeypatch):
    root = _offline_multiturn_root(monkeypatch)
    root.state.active_flow = "skin_record"
    root.state.is_waiting_skin_tracking = True
    root.state.skin_session = {"phase": "collect", "session_id": "offline-draft"}
    calls = []
    def handle(action, message):
        calls.append((action, message, root.state.skin_session["session_id"]))
        return {"route": "skin_record", "action": action, "reply": "模擬紀錄流程"}
    root._handle_structured_action = handle
    turns = [("left_cheek", "record_location"), ("4", "record_severity"),
             ("確認儲存", "record_confirm")]
    for message, action in turns:
        result = root._process_current_turn(message, conversation_flow="skin_record", explicit_action=action)
        assert result["action"] == action
    assert calls == [(action, message, "offline-draft") for message, action in turns]
    assert root.state.turn_count == 3


def test_routing_confidence_is_separate_from_task_completeness():
    vague_product = _result(IntentType.FIND_PRODUCT)

    assert calculate_routing_confidence(vague_product) == 1.0
    assert calculate_task_completeness(vague_product) == 0.4


def test_product_agent_can_start_with_a_concern_or_category():
    with_concern = _result(IntentType.FIND_PRODUCT, concern=["乾燥"])
    with_category = _result(
        IntentType.RECOMMENDATION,
        product_category=ProductCategory.SERUM,
    )

    assert calculate_task_completeness(with_concern) == 1.0
    assert calculate_task_completeness(with_category) == 1.0


def test_knowledge_and_comparison_queries_do_not_require_product_profile():
    knowledge = _result(IntentType.KNOWLEDGE_QUERY)
    comparison = _result(IntentType.PRICE_COMPARISON)

    assert calculate_task_completeness(knowledge) == 1.0
    assert calculate_task_completeness(comparison) == 1.0


def test_unclear_query_has_no_routing_confidence():
    unclear = _result(IntentType.UNCLEAR)

    assert calculate_routing_confidence(unclear) == 0.0
    assert calculate_task_completeness(unclear) == 0.0


def test_obvious_product_search_is_not_treated_as_unclear():
    parsed = {"intent_type": "unclear"}
    guarded = _apply_obvious_product_route_guard(parsed, "我想找保養品")

    assert guarded["intent_type"] == "find_product"


def test_unrelated_find_request_stays_unclear():
    guarded = _apply_obvious_product_route_guard(
        {"intent_type": "unclear"}, "幫我找資料"
    )


def test_unclear_route_asks_function_before_skin_type():
    turns = []
    root = RootAgentOrchestrator.__new__(RootAgentOrchestrator)
    root._log = lambda *args: None
    root.state = SimpleNamespace(
        is_waiting_clarification=False,
        clarify_dimension="",
        intent=_result(IntentType.UNCLEAR),
        add_turn=lambda role, content: turns.append((role, content)),
    )

    result = root._ask_clarification("routing")

    assert result["stage"] == "clarification_routing"
    assert "膚質" not in result["reply"]
    assert len(result["quick_replies"]) == 5
    assert any("使用心得" in item["label"] for item in result["quick_replies"])


def test_product_concern_answer_dispatches_without_fixed_followups():
    root = RootAgentOrchestrator.__new__(RootAgentOrchestrator)
    root._log = lambda *args: None
    root.state = SimpleNamespace(
        is_waiting_clarification=True,
        clarify_dimension="concern",
        skin_type_skipped=False,
        intent=_result(IntentType.FIND_PRODUCT),
    )
    root._do_dispatch = lambda intent: {
        "stage": "dispatch",
        "intent": intent.model_dump(),
    }

    result = root._handle_clarification_reply("乾燥脫皮")

    assert result["stage"] == "dispatch"
    assert result["intent"]["concern"] == ["乾燥脫皮"]
    assert result["intent"]["task_completeness"] == 1.0


def _clarification_root():
    return RootAgentOrchestrator.__new__(RootAgentOrchestrator)


def test_natural_concern_sentence_is_kept_as_the_answer():
    root = _clarification_root()
    answer = "最近乾燥脫皮，希望不要太黏"

    assert root._normalize_clarification_answer("concern", answer) == answer


def test_explicit_topic_switch_is_not_consumed_as_a_concern_answer():
    root = _clarification_root()

    assert root._normalize_clarification_answer("concern", "另外想問 A 酸是什麼？") is None


def test_natural_skin_type_sentence_is_understood():
    root = _clarification_root()

    assert root._normalize_clarification_answer("skin_type", "我是乾性肌，而且最近會脫皮") == "dry"


def test_confirm_yes_dispatches_the_pending_product_intent():
    root = RootAgentOrchestrator.__new__(RootAgentOrchestrator)
    root._log = lambda *args: None
    pending_intent = _result(
        IntentType.FIND_PRODUCT,
        product_category=ProductCategory.CREAM,
    )
    root.state = SimpleNamespace(
        is_waiting_confirm=True,
        intent=pending_intent,
    )
    root._do_dispatch = lambda intent: {
        "stage": "dispatch",
        "intent": intent,
    }

    result = root._handle_confirm_reply("confirm_yes")

    assert root.state.is_waiting_confirm is False
    assert result["stage"] == "dispatch"
    assert result["intent"] is pending_intent
