"""intent_parser 單元測試"""
import pytest
from tools.intent_parser import parse_intent
from schemas.intent import IntentType, SkinType


def test_clear_symptom_query():
    """明確症狀查詢應該被正確分類"""
    result = parse_intent("我油性肌膚一直長痘痘怎麼辦")
    assert result.intent_type == IntentType.SYMPTOM_SOLVING
    assert result.skin_type == SkinType.OILY
    assert "痘痘" in str(result.symptom) or len(result.query_expansion) > 0
    assert result.ambiguity_score < 0.5


def test_vague_query_triggers_high_ambiguity():
    """模糊查詢應該有高 ambiguity_score"""
    result = parse_intent("推薦東西給我")
    assert result.ambiguity_score > 0.7


def test_raw_query_preserved():
    """raw_query 必須保留原始輸入"""
    query = "找便宜的洗面乳"
    result = parse_intent(query)
    assert result.raw_query == query