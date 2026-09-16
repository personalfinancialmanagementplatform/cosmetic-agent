import pytest

from tools.agent.dialogue_router import (
    classify_dialogue_route,
    conversation_recall_reply,
)


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ("我擦 A 酸後脫皮刺痛，怎麼辦？", "skin_consult"),
        ("最近皮膚怪怪的", "clarify"),
        ("幫我記錄今天臉很乾燥", "skin_record"),
        ("幫我記錄今天泛紅，順便推薦乳霜", "multi_intent"),
        ("嘴唇腫而且喘不過氣", "emergency"),
        ("我沒有呼吸困難，只有輕微乾燥", "skin_consult"),
        ("嗨", "small_talk"),
        ("你好！", "small_talk"),
        ("謝謝～", "small_talk"),
        ("hi", "small_talk"),
        ("我想……", "incomplete"),
        ("請問", "incomplete"),
        ("我的皮膚", "incomplete"),
        ("可以幫我", "incomplete"),
        ("最近皮膚很乾", "skin_consult"),
        ("嗨，我想找無香精防曬", None),
        ("預算 1000、無香精的防曬", None),
        ("cycle_skin_tracking", None),
        ("__knowledge_consult__:A 酸有什麼副作用", None),
        ("幫我寫 Python", None),
    ],
)
def test_classify_dialogue_route(message, expected):
    decision = classify_dialogue_route(message)
    assert (decision and decision["route"]) == expected


@pytest.mark.parametrize(
    "message",
    [
        "沒有呼吸困難，也沒有嘴唇腫，只是有點乾",
        "並無喘不過氣，只有輕微泛紅",
    ],
)
def test_negated_emergency_is_not_escalated(message):
    decision = classify_dialogue_route(message)
    assert not decision or decision["route"] != "emergency"


def test_conversation_recall_uses_only_matching_user_statement():
    context = "\n".join(
        [
            "使用者先前訊息：今天左臉泛紅，測試代號是藍盒。",
            "使用者先前訊息：我先前說的是左臉還是右臉？",
        ]
    )
    reply = conversation_recall_reply(
        "我先前在本對話說的是哪一邊臉泛紅？",
        context,
    )
    assert reply is not None
    assert "左臉泛紅" in reply


def test_conversation_recall_does_not_invent_from_prior_questions():
    context = "\n".join(
        [
            "使用者先前訊息：測試代號是什麼？",
            "使用者先前訊息：我先前在本對話說的是左臉還是右臉？",
        ]
    )
    reply = conversation_recall_reply(
        "我先前在本對話說的是哪一邊臉泛紅？",
        context,
    )
    assert reply == "本對話沒有提過。"


def test_normal_skin_question_is_not_intercepted_as_recall():
    assert conversation_recall_reply(
        "我之前用了 A 醇，現在泛紅怎麼辦？",
        "使用者先前訊息：今天左臉泛紅。",
    ) is None
