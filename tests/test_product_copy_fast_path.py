from agents.product import product_agent
import requests


def test_product_copy_uses_evidence_fast_path_by_default(monkeypatch):
    monkeypatch.delenv("PRODUCT_COPY_USE_LLM", raising=False)

    def unexpected_request(*args, **kwargs):
        raise AssertionError("product copy fast path must not call TAIDE")

    monkeypatch.setattr(requests, "post", unexpected_request)
    products = [
        {
            "name": "測試保濕精華",
            "ingredients": ["玻尿酸", "神經醯胺"],
            "concern_hits": 2,
            "matched_claim_terms": ["無香料"],
            "price": 880,
            "over_budget": False,
            "is_partner": False,
        }
    ]

    result = product_agent._batch_generate_rank_content(
        products,
        skin_type="sensitive",
        concerns=["保濕", "舒緩"],
        warnings=[],
        memory_context="",
    )

    assert result is products
    assert "玻尿酸" in result[0]["copy"]
    assert "商品資料列出的成分包含" in result[0]["copy"]
    assert "配方資料已可核對" not in result[0]["copy"]
    assert "需求有直接匹配" in result[0]["recommendation_reason"]


def test_product_copy_explains_incomplete_ingredients_in_plain_language(monkeypatch):
    monkeypatch.delenv("PRODUCT_COPY_USE_LLM", raising=False)
    products = [
        {
            "name": "測試乳霜",
            "ingredients": [],
            "concern_hits": 1,
            "matched_claim_terms": ["舒敏"],
            "price": 299,
            "over_budget": False,
            "is_partner": True,
        }
    ]

    result = product_agent._batch_generate_rank_content(
        products,
        skin_type="dry",
        concerns=["舒敏"],
        warnings=[],
        memory_context="",
    )

    assert result[0]["copy"] == (
        "此商品符合目前的保養商品與舒敏篩選條件；"
        "可從商品頁核對容量、用法與適用部位。"
    )


def test_recommendation_reason_is_chinese_first_and_specific():
    reason = product_agent._ingredient_support_reason("vitamin c", "美白")
    assert reason == "維他命 C（Vitamin C）提供抗氧化與提亮支持"


def test_incomplete_legacy_product_is_rejected():
    product = {"name": "杜鵑花酸激光淨白超導液30ml", "brand": "CICIBELLA", "category": "精華液", "price": 890}
    assert not product_agent._is_display_ready_product(product)


def test_marketing_copy_is_not_ingredient_evidence():
    product = {
        "name": "Curel類神經醯胺極護水精華",
        "brand": "Curel",
        "ingredients_list": ["類神經醯胺極護水精華有效緩解因乾燥引起的刺癢、反覆泛紅"],
        "source_url": "https://example.com/product",
        "source_type": "migrated",
    }
    assert not product_agent._is_display_ready_product(product)


def test_discrete_chinese_ingredient_names_are_verified_evidence():
    product = {
        "name": "水亮撫紋精華液",
        "brand": "FORMULIER",
        "key_ingredients": ["神經醯胺NP", "小分子玻尿酸"],
        "source_url": "https://shop.cosmed.com.tw/SalePage/Index/11139863",
        "source_type": "scraped",
    }
    assert product_agent._is_display_ready_product(product)


def test_official_highlights_require_traceable_ingredient_source():
    product = {
        "name": "官方重點成分精華",
        "brand": "測試品牌",
        "key_ingredients": ["亞麻籽萃取物48%"],
        "ingredient_evidence_level": "official_highlights",
        "source_url": "https://example.com/product",
        "source_type": "scraped",
    }
    assert not product_agent._is_display_ready_product(product)

    product["ingredient_source_url"] = product["source_url"]
    assert product_agent._is_display_ready_product(product)


def test_reviewed_description_can_supply_content_evidence():
    product = {
        "name": "已審核精華",
        "brand": "測試品牌",
        "description": "已人工核對商品用途、使用方式及完整來源，可供推薦前進一步比較。",
        "source_url": "https://example.com/product",
        "source_type": "admin_approved",
    }
    assert product_agent._is_display_ready_product(product)


def test_display_ingredients_are_deduped_after_localization():
    values = ["niacinamide", "菸鹼醯胺（Niacinamide）", "niacinamide"]
    assert [value.strip() for value in product_agent._dedupe_display_ingredients(values)] == [
        "菸鹼醯胺（Niacinamide）"
    ]


def test_basic_catalog_product_remains_usable():
    product = {
        "id": "basic-1",
        "name": "亮白精華液 30ml",
        "brand": "示例品牌",
        "category": "精華液",
        "price": 499,
        "source_url": "https://example.com/basic-1",
    }
    assert product_agent._product_data_quality(product) == "basic"
    assert product_agent._is_usable_product(product)
    assert not product_agent._is_display_ready_product(product)


def test_catalog_product_without_source_link_stays_blocked():
    product = {
        "id": "blocked-1",
        "name": "保濕精華液",
        "brand": "示例品牌",
        "category": "精華液",
        "price": 399,
    }
    assert product_agent._product_data_quality(product) == "blocked"
    assert not product_agent._is_usable_product(product)


def test_verified_product_ranks_before_basic_product():
    verified = {
        "id": "verified-1",
        "name": "完整精華液",
        "brand": "示例品牌",
        "price": 500,
        "source_url": "https://example.com/verified-1",
        "ingredients_list": ["niacinamide"],
    }
    basic = {
        "id": "basic-1",
        "name": "基本精華液",
        "brand": "示例品牌",
        "price": 500,
        "source_url": "https://example.com/basic-1",
    }
    verified_key = product_agent._product_rank_key(verified, set(), None)
    basic_key = product_agent._product_rank_key(basic, set(), None)
    assert verified_key < basic_key
