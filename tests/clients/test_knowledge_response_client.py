from types import SimpleNamespace

import app.clients.knowledge_response_client as client_module
from app.clients.knowledge_response_client import KnowledgeResponseClient
from core.knowledge_response_config import KnowledgeResponseConfig


class Recorder:
    def __init__(self, result):
        self.result = result
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        return self.result


def make_sdk(*, responses_result=None, chat_result=None):
    responses = Recorder(responses_result)
    completions = Recorder(chat_result)
    sdk = SimpleNamespace(
        responses=responses,
        chat=SimpleNamespace(completions=completions),
    )
    return sdk, responses, completions


def make_client(provider, sdk):
    return KnowledgeResponseClient(
        provider=provider,
        model="test-model",
        max_output_tokens=384,
        reasoning_effort="low",
        sdk_client=sdk,
    )


def test_terra_non_stream_preserves_responses_payload() -> None:
    sdk, responses, _ = make_sdk(
        responses_result=SimpleNamespace(output_text="  完成  ")
    )
    client = make_client("terra", sdk)
    messages = [
        {"role": "system", "content": "system"},
        {"role": "user", "content": "question"},
    ]

    result = client.generate(
        system_prompt="system",
        messages=messages,
    )

    assert result == "完成"
    assert responses.calls == [
        {
            "model": "test-model",
            "instructions": "system",
            "input": [messages[-1]],
            "reasoning": {"effort": "low"},
            "text": {"verbosity": "low"},
            "max_output_tokens": 384,
            "store": False,
        }
    ]


def test_terra_stream_filters_events_and_forwards_deltas() -> None:
    events = [
        SimpleNamespace(type="response.created", delta="ignored"),
        SimpleNamespace(type="response.output_text.delta", delta="甲"),
        SimpleNamespace(type="response.output_text.delta", delta=""),
        SimpleNamespace(type="response.output_text.delta", delta="乙"),
    ]
    sdk, responses, _ = make_sdk(responses_result=events)
    client = make_client("terra", sdk)
    deltas = []

    result = client.generate(
        system_prompt="system",
        messages=[{"role": "user", "content": "question"}],
        on_delta=deltas.append,
    )

    assert result == "甲乙"
    assert deltas == ["甲", "乙"]
    assert responses.calls[0]["stream"] is True


def test_taide_non_stream_preserves_chat_payload() -> None:
    response = SimpleNamespace(
        choices=[
            SimpleNamespace(
                message=SimpleNamespace(content="  回覆  ")
            )
        ]
    )
    sdk, _, completions = make_sdk(chat_result=response)
    client = make_client("taide", sdk)
    messages = [{"role": "user", "content": "question"}]

    result = client.generate(system_prompt="unused", messages=messages)

    assert result == "回覆"
    assert completions.calls == [
        {
            "model": "test-model",
            "messages": messages,
            "max_tokens": 384,
        }
    ]


def test_taide_stream_skips_empty_chunks_and_forwards_deltas() -> None:
    chunks = [
        SimpleNamespace(choices=[]),
        SimpleNamespace(
            choices=[SimpleNamespace(delta=SimpleNamespace(content="甲"))]
        ),
        SimpleNamespace(
            choices=[SimpleNamespace(delta=SimpleNamespace(content=""))]
        ),
        SimpleNamespace(
            choices=[SimpleNamespace(delta=SimpleNamespace(content="乙"))]
        ),
    ]
    sdk, _, completions = make_sdk(chat_result=chunks)
    client = make_client("taide", sdk)
    deltas = []

    result = client.generate(
        system_prompt="unused",
        messages=[{"role": "user", "content": "question"}],
        on_delta=deltas.append,
    )

    assert result == "甲乙"
    assert deltas == ["甲", "乙"]
    assert completions.calls[0]["stream"] is True


def test_factory_preserves_provider_specific_sdk_settings(monkeypatch) -> None:
    created = []

    def fake_openai(**kwargs):
        sdk = SimpleNamespace(kwargs=kwargs)
        created.append(sdk)
        return sdk

    monkeypatch.setattr(client_module, "OpenAI", fake_openai)
    terra = KnowledgeResponseConfig.from_env({})
    taide = KnowledgeResponseConfig.from_env(
        {"KNOWLEDGE_RESPONSE_PROVIDER": "taide"}
    )

    terra_client = KnowledgeResponseClient.from_config(
        config=terra,
        openai_api_key="openai-key",
    )
    taide_client = KnowledgeResponseClient.from_config(
        config=taide,
        openai_api_key="ignored",
    )

    assert terra_client.sdk_client is created[0]
    assert created[0].kwargs == {
        "api_key": "openai-key",
        "timeout": 45.0,
        "max_retries": 1,
    }
    assert taide_client.sdk_client is created[1]
    assert created[1].kwargs == {
        "api_key": "EMPTY",
        "base_url": "http://localhost:8000/v1",
        "timeout": 60.0,
        "max_retries": 0,
    }
