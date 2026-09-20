from types import SimpleNamespace

from tools.search.product_web_search import (
    _clean_product_title,
    _fallback_product_from_text,
    _extract_sources,
    should_search_named_product,
)


def test_named_brand_detail_uses_web_search():
    intent = SimpleNamespace(
        raw_query="理膚寶水 B5 修復霜好用嗎",
        brand_preference=["理膚寶水"],
    )
    assert should_search_named_product(intent) is True


def test_generic_ingredient_question_does_not_use_product_web_search():
    intent = SimpleNamespace(
        raw_query="玻尿酸是什麼",
        brand_preference=[],
    )
    assert should_search_named_product(intent) is False


def test_source_extraction_deduplicates_urls():
    payload = {
        "output": [
            {"action": {"sources": [
                {"title": "Official", "url": "https://example.com/p"},
                {"title": "Official duplicate", "url": "https://example.com/p"},
                {"title": "Retail", "url": "https://shop.example.com/p"},
            ]}}
        ]
    }
    assert _extract_sources(payload) == [
        {"title": "Official", "url": "https://example.com/p"},
        {"title": "Retail", "url": "https://shop.example.com/p"},
    ]


def test_prose_search_result_recovers_one_product():
    item = _fallback_product_from_text(
        "商品名稱：**多容安舒緩保濕面霜 40ml**\n官方來源：品牌官網",
        brand_hint="理膚寶水",
        category="乳液",
    )
    assert item["name"] == "多容安舒緩保濕面霜 40ml"
    assert item["brand"] == "理膚寶水"
    assert item["price"] is None


def test_official_page_title_is_reduced_to_product_name():
    title = (
        "敏感肌保濕化妝水推薦：多容安舒緩保濕化妝水 200ml(安心露) "
        "- 理膚寶水"
    )
    assert _clean_product_title(title, "理膚寶水") == (
        "多容安舒緩保濕化妝水 200ml(安心露)"
    )
