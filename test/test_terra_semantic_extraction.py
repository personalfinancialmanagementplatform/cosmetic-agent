import hashlib
import inspect
import json
from pathlib import Path
from types import SimpleNamespace



from schemas.intent import IntentParseResult, IntentType, ProductCategory, SkinType
from tools.agent import experience_parser, input_guard, intent_parser
from tools.agent.response_composer import ResponseComposer
from agents.skin_tracking.composition import OpenAISkinReportModel, build_default_terra_report_model
from agents.skin_tracking.extraction import DEFAULT_EXTRACTION_MODEL
from agents.root import orchestrator as root_orchestrator
from agents.root.orchestrator import RootAgentOrchestrator


def _chat_response(content: str):
    return SimpleNamespace(
        choices=[
            SimpleNamespace(
                message=SimpleNamespace(content=content),
            )
        ]
    )


def test_intent_parser_ignores_legacy_model_and_uses_terra():
    calls = []
    original = intent_parser._call_openai

    def fake_call(messages):
        calls.append(messages)
        return json.dumps(
            {
                "intent_type": "knowledge_query",
                "raw_query": "ceramide function",
            }
        )

    intent_parser._call_openai = fake_call
    try:
        result = intent_parser.parse_intent(
            "ceramide function",
            model="openai/taide-12b",
            max_retries=1,
        )
    finally:
        intent_parser._call_openai = original

    assert calls
    assert result.intent_type == IntentType.KNOWLEDGE_QUERY
    assert intent_parser.OPENAI_MODEL == "gpt-5.6-terra"


def test_intent_parser_returns_unclear_without_taide_fallback():
    calls = []
    original = intent_parser._call_openai

    def failing_call(messages):
        calls.append(messages)
        raise RuntimeError("terra unavailable")

    intent_parser._call_openai = failing_call
    try:
        result = intent_parser.parse_intent(
            "ambiguous request",
            model="openai/taide-12b",
            max_retries=2,
        )
    finally:
        intent_parser._call_openai = original

    assert len(calls) == 2
    assert result.intent_type == IntentType.UNCLEAR
    assert not hasattr(intent_parser, "_call_taide")


def test_input_guard_uses_terra_for_uncertain_text():
    calls = []

    class FakeCompletions:
        def create(self, **kwargs):
            calls.append(kwargs)
            return _chat_response("IRRELEVANT")

    original = input_guard.client
    input_guard.client = SimpleNamespace(
        chat=SimpleNamespace(completions=FakeCompletions())
    )
    try:
        result = input_guard._terra_check("weather tomorrow")
    finally:
        input_guard.client = original

    assert calls[0]["model"] == "gpt-5.6-terra"
    assert calls[0]["reasoning_effort"] == "none"
    assert result["allowed"] is False
    assert result["reason"] == "terra_offtopic"


def test_experience_parser_ignores_legacy_model_and_uses_terra():
    calls = []
    payload = {
        "is_experience": True,
        "product_name": "B5 Cream",
        "sentiment": "positive",
        "attributes": ["hydrating"],
        "avoid_preferences": [],
        "preferred_features": ["hydrating"],
        "needs_product_name": False,
        "needs_experience_detail": False,
        "reply": "",
    }

    class FakeCompletions:
        def create(self, **kwargs):
            calls.append(kwargs)
            return _chat_response(json.dumps(payload))

    original = experience_parser.client
    experience_parser.client = SimpleNamespace(
        chat=SimpleNamespace(completions=FakeCompletions())
    )
    try:
        result = experience_parser.parse_product_experience(
            "B5 Cream is hydrating",
            model="openai/taide-12b",
        )
    finally:
        experience_parser.client = original

    assert calls[0]["model"] == "gpt-5.6-terra"
    assert result["is_experience"] is True
    assert result["product_name"] == "B5 Cream"


def test_root_pain_gain_extraction_uses_terra():
    calls = []
    payload = {
        "pain": "dryness",
        "gain": "hydration",
        "skin_summary": "dry",
        "key_concerns": ["hydration"],
        "budget_hint": None,
        "special_notes": None,
    }

    class FakeCompletions:
        def create(self, **kwargs):
            calls.append(kwargs)
            return _chat_response(json.dumps(payload))

    original = root_orchestrator.OPENAI_CLIENT
    root_orchestrator.OPENAI_CLIENT = SimpleNamespace(
        chat=SimpleNamespace(completions=FakeCompletions())
    )
    try:
        result = root_orchestrator._analyze_pain_gain("long description")
    finally:
        root_orchestrator.OPENAI_CLIENT = original

    assert calls[0]["model"] == "gpt-5.6-terra"
    assert calls[0]["reasoning_effort"] == "none"
    assert result["key_concerns"] == ["hydration"]
    source = inspect.getsource(root_orchestrator._analyze_pain_gain)
    assert "requests.post" not in source
    assert "TAIDE" not in source


def test_skin_tracking_extraction_uses_terra():
    assert DEFAULT_EXTRACTION_MODEL == "gpt-5.6-terra"


def test_skin_type_product_search_is_not_safety_override():
    root = RootAgentOrchestrator.__new__(RootAgentOrchestrator)
    root._log = lambda *args: None
    root._handle_find_product = lambda intent: "product"
    root._handle_safety_query = lambda intent: "safety"
    intent = IntentParseResult(
        intent_type=IntentType.FIND_PRODUCT,
        skin_type=SkinType.OILY,
        product_category=ProductCategory.SUNSCREEN,
        raw_query="\u6211\u60f3\u627e\u9069\u5408\u6cb9\u808c\u7684\u6e05\u723d\u9632\u66ec",
    )
    assert root._dispatch(intent) == "product"


def test_root_default_semantic_model_is_terra():
    source = Path("agents/root/orchestrator.py").read_text()
    assert 'model: str = "gpt-5.6-terra"' in source


def test_knowledge_final_generation_uses_response_client():
    source = Path("agents/knowledge/knowledge_sub_agent.py").read_text()

    assert "KnowledgeResponseClient" in source
    assert "self.response_client.generate(" in source
    assert "base_url=taide_api_base" not in source
    assert "max_tokens=800" not in source
    assert "max_completion_tokens=800" not in source


def test_response_composer_does_not_overwrite_taide_by_default(monkeypatch):
    monkeypatch.delenv("RESPONSE_COMPOSER_ENABLED", raising=False)

    composer = ResponseComposer()

    assert composer.enabled is False


def test_skin_report_and_extraction_use_terra(monkeypatch):
    monkeypatch.delenv("OPENAI_SKIN_REPORT_MODEL", raising=False)

    report_model = build_default_terra_report_model("test-key")

    assert DEFAULT_EXTRACTION_MODEL == "gpt-5.6-terra"
    assert report_model.model == "gpt-5.6-terra"


def test_terra_skin_report_model_caches_identical_reports():
    calls = []

    class FakeResponses:
        def create(self, **kwargs):
            calls.append(kwargs)
            return SimpleNamespace(output_text="整體判讀：測試｜趨勢與可能關聯：測試｜照護優先順序：測試｜後續追蹤：測試")

    model = OpenAISkinReportModel(
        api_key="test-key",
        client=SimpleNamespace(responses=FakeResponses()),
    )
    messages = [{"role": "user", "content": "same report evidence"}]

    assert model.chat(messages) == model.chat(messages)
    assert len(calls) == 1
    assert calls[0]["model"] == "gpt-5.6-terra"
    assert calls[0]["reasoning"] == {"effort": "none"}


def test_parser_prompts_are_unchanged():
    assert hashlib.sha256(intent_parser.SYSTEM_PROMPT.encode()).hexdigest() == (
        "ec39db5aeea8dee0962ae42216f1df4a521ef1ed5ac00fc6ce4b34cd68f9a30c"
    )
    assert hashlib.sha256(experience_parser.SYSTEM_PROMPT.encode()).hexdigest() == (
        "9441653f2df246afa9dd746fedd6bdb4a6417145bd65ba9b890eb2aec7b1a934"
    )
