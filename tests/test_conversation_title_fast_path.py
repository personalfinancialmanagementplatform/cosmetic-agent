from tools.getzep.conversation_title_service import ConversationTitleService


class _UnexpectedClient:
    @property
    def responses(self):
        raise AssertionError("title fast path must not call the language model")


def test_title_uses_local_fast_path_by_default(monkeypatch):
    monkeypatch.delenv("CONVERSATION_TITLE_USE_LLM", raising=False)
    service = ConversationTitleService(api_key="test-key")
    service.client = _UnexpectedClient()

    title = service.generate_title(
        "幫我找適合敏感肌、無香料、預算 1,000 元以內的保濕精華。"
    )

    assert title
    assert len(title) <= service.max_title_chars
    assert "保濕" in title or "敏感肌" in title


def test_skin_record_entry_command_is_not_a_real_title_message():
    assert not ConversationTitleService.is_real_user_message("我要紀錄今天的膚況")


def test_skin_record_answer_uses_existing_prefixed_format():
    service = ConversationTitleService()
    assert service._with_flow_prefix("乾燥", "skin_record", "乾燥") == "膚況紀錄｜乾燥"
