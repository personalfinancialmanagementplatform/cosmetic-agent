from types import SimpleNamespace

from tools.search.product_web_search import (
    _clean_product_title,
    _fallback_product_from_text,
    _extract_sources,
    should_search_named_product,
    search_named_product,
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


class _FakeResponse:
    output_text = """{"products":[
        {"name":"A 保濕霜","brand":"測試牌","category":"乳液","price":10,"currency":"USD","summary":"依官方資訊，這款產品著重日常保濕，適合想加強乾燥照護的需求。","source_url":"https://brand.example/a"},
        {"name":"B 精華","brand":"測試牌","category":"精華液","price":null,"currency":"TWD","summary":"官方頁面說明其清爽質地，可作為偏好輕盈保養時的參考。","source_url":"https://brand.example/b"},
        {"name":"C 化妝水","brand":"測試牌","category":"化妝水","price":null,"currency":"TWD","summary":"官方商品資訊以補水保養為主，符合希望簡化日常步驟的需求。","source_url":"https://brand.example/c"}
    ]}"""

    def model_dump(self):
        return {"output": [{"action": {"sources": [
            {"title": "A", "url": "https://brand.example/a"},
            {"title": "B", "url": "https://brand.example/b"},
            {"title": "C", "url": "https://brand.example/c"},
        ]}}]}


class _FakeResponses:
    @staticmethod
    def create(**_kwargs):
        return _FakeResponse()


class _FakeClient:
    responses = _FakeResponses()


def test_external_search_returns_three_products_with_one_reference_each(monkeypatch):
    monkeypatch.setenv("PRODUCT_USD_TWD_RATE", "32")
    result = search_named_product(
        "測試牌保濕產品",
        concerns=["保濕"],
        brand_hint="測試牌",
        max_results=3,
        client=_FakeClient(),
    )

    assert len(result["products"]) == 3
    assert result["products"][0]["price"] == 320
    assert all(product["currency"] == "TWD" for product in result["products"])
    assert all(len(product["sources"]) == 1 for product in result["products"])
    assert all("|" not in product["copy"] for product in result["products"])
