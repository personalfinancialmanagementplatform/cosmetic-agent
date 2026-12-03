"""Read-only, explicit bridge from three reviewed ingredients to catalog products."""
from __future__ import annotations

from urllib.parse import urlsplit

from app.repositories.knowledge_graph_repository import KnowledgeGraphRepository


# Catalog identity was inspected in Aura on 2026-12-02. No fuzzy/substring match:
# glycerin is not ethylhexylglycerin; HA salts and individual ceramides are not
# silently treated as identical chemicals in this first release.
INGREDIENTS = {
    "ingredient_glycerin": ("甘油", ["glycerin", "甘油"]),
    "ingredient_hyaluronic_acid": ("玻尿酸", ["hyaluronic acid", "玻尿酸"]),
    "ingredient_ceramide": ("神經醯胺", ["ceramide", "神經醯胺"]),
}
CARE_NODES = {"concern_dry_flaky_skin", "need_hydration"}
SUPPORTED_NODES = frozenset(INGREDIENTS) | CARE_NODES
TOPICAL_TYPES = ["serum", "cream_gel", "lotion", "toner_mist", "cleanser",
                 "makeup_remover", "eye_care", "mask", "exfoliant", "sunscreen"]


class KnowledgeProductNotFound(ValueError):
    pass


def public_url(value):
    if not isinstance(value, str) or len(value) > 2048:
        return None
    try:
        parsed = urlsplit(value.strip())
        if (parsed.scheme in {"http", "https"} and parsed.hostname
                and not parsed.username and not parsed.password
                and not any(ord(c) < 32 for c in value)):
            return value.strip()
    except ValueError:
        pass
    return None


def serialize_product(row):
    url = public_url(row.get("source_url"))
    if not url or not row.get("sku") or not row.get("name"):
        return None
    return {
        "id": str(row["sku"])[:200], "name": str(row["name"])[:300],
        "brand": str(row.get("brand") or "")[:100],
        "category": str(row.get("category") or "")[:100],
        "source_url": url,
        "ingredient_source_url": public_url(row.get("ingredient_source_url")) or url,
        "matched_ingredient": str(row.get("matched_ingredient") or "")[:100],
        "evidence_kind": "ingredient_list" if row.get("inci_match") else "catalog_highlight",
    }


class KnowledgeProductRepository:
    def __init__(self, graph=None):
        self.graph = graph or KnowledgeGraphRepository.from_env()

    def products(self, node_id: str, *, offset: int = 0, limit: int = 6):
        if node_id not in SUPPORTED_NODES:
            raise KnowledgeProductNotFound("knowledge_products_not_supported")
        if not 0 <= offset <= 600 or not 1 <= limit <= 12:
            raise ValueError("invalid_page")
        with self.graph.session(default_access_mode="READ") as session:
            with session.begin_transaction(timeout=8) as tx:
                nodes = tx.run("""
                    MATCH (n:BlinkKGv1 {id:$id})
                    WHERE n.review_status IN ['verified','official-regulatory']
                      AND n.publication_status = 'published'
                    RETURN n.name AS name, n.entity_type AS type
                """, id=node_id).data()
                expected_type = "Ingredient" if node_id in INGREDIENTS else (
                    "CareNeed" if node_id == "need_hydration" else "SkinConcern")
                if len(nodes) != 1 or nodes[0]["type"] != expected_type:
                    raise KnowledgeProductNotFound("knowledge_products_node_unavailable")
                options = []
                if node_id in CARE_NODES:
                    linked = tx.run("""
                        MATCH (i:BlinkKGv1)-[r:SUPPORTS_NEED]->(need:BlinkKGv1 {id:'need_hydration'})
                        WHERE i.id IN $ids AND i.review_status = 'verified'
                          AND i.publication_status = 'published'
                          AND need.review_status = 'verified' AND need.publication_status = 'published'
                          AND r.evidence_status = 'verified' AND r.publication_status = 'published'
                          AND ($id = 'need_hydration' OR EXISTS {
                            MATCH (:BlinkKGv1 {id:$id})-[d:RELEVANT_TO_CARE]->(need)
                            WHERE d.evidence_status = 'verified' AND d.publication_status = 'published'
                          })
                        RETURN DISTINCT i.id AS id ORDER BY id
                    """, ids=list(INGREDIENTS), id=node_id).data()
                    options = [{"id": r["id"], "name": INGREDIENTS[r["id"]][0]} for r in linked]
                    rows = []
                else:
                    _, terms = INGREDIENTS[node_id]
                    rows = tx.run("""
                        MATCH (p:Product)-[:CONTAINS]->(i:Ingredient)
                        WHERE NOT i:BlinkKGv1
                          AND any(v IN [i.name, i.name_en, i.normalized_name, i.name_zh]
                                  WHERE toLower(trim(v)) IN $terms)
                          AND p.product_type IN $types
                          AND trim(coalesce(p.sku,'')) <> ''
                          AND trim(coalesce(p.name,'')) <> ''
                          AND (p.source_url STARTS WITH 'https://' OR p.source_url STARTS WITH 'http://')
                          AND any(v IN coalesce(p.ingredients_inci,[]) + coalesce(p.ingredients_list,[])
                                  WHERE toLower(trim(v)) IN $terms)
                        WITH DISTINCT p
                        WITH p, [v IN coalesce(p.ingredients_inci,[]) WHERE toLower(trim(v)) IN $terms] AS inci,
                                [v IN coalesce(p.ingredients_list,[]) WHERE toLower(trim(v)) IN $terms] AS highlights
                        RETURN p.sku AS sku, coalesce(p.name_zh,p.name) AS name, p.brand AS brand,
                               p.category AS category, p.source_url AS source_url,
                               coalesce(p.ingredients_source_url,p.ingredient_source_url) AS ingredient_source_url,
                               size(inci)>0 AS inci_match, coalesce(inci[0],highlights[0]) AS matched_ingredient
                        ORDER BY inci_match DESC, name, sku
                        SKIP $offset LIMIT $limit
                    """, terms=terms, types=TOPICAL_TYPES, offset=offset, limit=limit+1).data()
        items = [item for row in rows[:limit] if (item := serialize_product(row))]
        return {
            "ok": True, "node_id": node_id, "node_name": nodes[0]["name"],
            "ingredients": options, "products": items,
            "offset": offset, "has_more": len(rows) > limit and offset + limit <= 600,
            "notice": "依商品庫的成分紀錄列出，配方以商品頁及包裝為準；含此成分不代表適合每個人。",
        }
