from agents.product.product_agent import (
    filter_unseen_products,
    product_stable_key,
)


def test_production_candidates_exclude_seen_ids_and_return_next_batch():
    candidates = [
        {"id": product_id, "name": f"商品 {product_id}"}
        for product_id in "ABCDEFGHIJ"
    ]
    unseen = filter_unseen_products(candidates, set("ABCDE"))
    assert [product_stable_key(product) for product in unseen[:5]] == list("FGHIJ")


def test_product_stable_key_supports_brand_search_shape_and_name_fallback():
    assert product_stable_key({"id": "brand-A", "name": "品牌商品"}) == "brand-A"
    assert product_stable_key({"_id": "mongo-A", "name": "商品"}) == "mongo-A"
    assert product_stable_key({"name": "  Hydrating   Serum  "}) == "name:hydrating serum"
