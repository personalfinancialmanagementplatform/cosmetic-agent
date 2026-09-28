from core.knowledge_response_config import KnowledgeResponseConfig


def test_terra_defaults_match_existing_knowledge_agent() -> None:
    config = KnowledgeResponseConfig.from_env({})

    assert config.provider == "terra"
    assert config.model == "gpt-5.6-terra"
    assert config.max_output_tokens == 384
    assert config.timeout_seconds == 45.0
    assert config.max_retries == 1
    assert config.reasoning_effort == "none"


def test_terra_reasoning_effort_is_preserved() -> None:
    config = KnowledgeResponseConfig.from_env(
        {"TERRA_RESPONSE_REASONING_EFFORT": "low"}
    )

    assert config.reasoning_effort == "low"


def test_taide_defaults_match_existing_knowledge_agent() -> None:
    config = KnowledgeResponseConfig.from_env(
        {"KNOWLEDGE_RESPONSE_PROVIDER": "taide"}
    )

    assert config.provider == "taide"
    assert config.model == "taide-12b"
    assert config.max_output_tokens == 384
    assert config.timeout_seconds == 60.0
    assert config.max_retries == 0
    assert config.reasoning_effort == "none"
    assert config.taide_api_base == "http://localhost:8000/v1"
    assert config.taide_api_key == "EMPTY"


def test_explicit_settings_preserve_legacy_normalization() -> None:
    config = KnowledgeResponseConfig.from_env(
        {
            "KNOWLEDGE_RESPONSE_PROVIDER": " TAIDE ",
            "KNOWLEDGE_RESPONSE_MODEL": " custom-model ",
            "KNOWLEDGE_RESPONSE_MAX_OUTPUT_TOKENS": "512",
            "TAIDE_RESPONSE_TIMEOUT_SECONDS": "17.5",
            "TAIDE_BASE_URL": "/http://model.internal/v1/",
            "TAIDE_API_KEY": "local-key",
        }
    )

    assert config.provider == "taide"
    assert config.model == "custom-model"
    assert config.max_output_tokens == 512
    assert config.timeout_seconds == 17.5
    assert config.taide_api_base == "http://model.internal/v1"
    assert config.taide_api_key == "local-key"


def test_blank_model_uses_provider_default() -> None:
    terra = KnowledgeResponseConfig.from_env(
        {"KNOWLEDGE_RESPONSE_MODEL": "   "}
    )
    taide = KnowledgeResponseConfig.from_env(
        {
            "KNOWLEDGE_RESPONSE_PROVIDER": "other",
            "KNOWLEDGE_RESPONSE_MODEL": "   ",
        }
    )

    assert terra.model == "gpt-5.6-terra"
    assert taide.model == "taide-12b"
