"""Read-only projection of approved Neo4j knowledge nodes for the explorer UI."""

from __future__ import annotations

import os
from typing import Any

from app.repositories.knowledge_graph_repository import KnowledgeGraphRepository


ALLOWED_LABELS = (
    "Ingredient",
    "SkinConcern",
    "RiskRule",
    "Regulation",
    "Product",
    "Category",
)

PUBLIC_RELATIONS = {
    "CONFLICTS_WITH",
    "CONTAINS",
    "REGULATES_CATEGORY",
}

REVIEW_REQUIRED_RELATIONS = {
    "APPLIES_TO_RULE",
    "WARNS_CONCERN",
    "SUITABLE_FOR_CONCERN",
}

RELATION_LABELS = {
    "CONFLICTS_WITH": "不建議同時使用",
    "CONTAINS": "含有成分",
    "REGULATES_CATEGORY": "規範品類",
    "APPLIES_TO_RULE": "適用風險規則",
    "WARNS_CONCERN": "可能影響",
    "SUITABLE_FOR_CONCERN": "可能適合",
}


def include_unreviewed_relations() -> bool:
    return os.getenv("KNOWLEDGE_GRAPH_INCLUDE_UNREVIEWED", "0").strip().lower() in {
        "1", "true", "yes", "on",
    }


def classify_edge_evidence(
    relation: str,
    relation_properties: dict[str, Any],
    source_properties: dict[str, Any],
) -> tuple[str, str]:
    """Return a public evidence tier and a short, non-secret source reference."""
    if relation == "CONFLICTS_WITH":
        source = str(relation_properties.get("source") or "").strip()
        documented = bool(
            source.startswith(("https://", "http://"))
            and (
                relation_properties.get("description_zh")
                or relation_properties.get("description_en")
            )
        )
        return ("documented" if documented else "needs-review", source[:300])
    if relation == "CONTAINS":
        reference = str(
            source_properties.get("source_url")
            or source_properties.get("source")
            or ""
        ).strip()
        return ("source-linked" if reference else "needs-review", reference[:500])
    if relation == "REGULATES_CATEGORY":
        reference = str(
            source_properties.get("law_name")
            or source_properties.get("text")
            or ""
        ).strip()
        return ("source-linked" if reference else "needs-review", reference[:500])
    return ("needs-review", "")

DISPLAY_KEYS = {
    "Ingredient": ("name_zh", "name_en", "normalized_name", "mongo_id"),
    "SkinConcern": ("name", "name_en", "normalized_name", "mongo_id"),
    "RiskRule": ("risk_label", "description", "mongo_id"),
    "Regulation": ("law_name", "article", "text", "mongo_id"),
    "Product": ("name", "sku"),
    "Category": ("name",),
}

DESCRIPTION_KEYS = {
    "Ingredient": ("benefits", "usage_notes", "risks", "contraindications"),
    "SkinConcern": ("description", "common_signs"),
    "RiskRule": ("description", "recommendation", "risk_outcomes"),
    "Regulation": ("text",),
    "Product": ("category", "brand"),
    "Category": (),
}

SAFE_PROPERTY_KEYS = {
    "Ingredient": {
        "aliases", "avoid_for", "benefits", "contraindications",
        "ingredient_type", "last_verified_at", "mongo_id", "name_en",
        "name_zh", "normalized_name", "risks", "source_types", "status",
        "suitable_for", "usage_notes",
    },
    "SkinConcern": {
        "category", "common_signs", "description", "last_verified_at",
        "mongo_id", "name", "name_en", "normalized_name",
        "related_concern_ids", "status",
    },
    "RiskRule": {
        "conditions", "description", "mongo_id", "priority",
        "recommendation", "risk_label", "risk_level", "risk_outcomes",
        "rule_category", "status",
    },
    "Regulation": {
        "article", "law_name", "law_type", "mongo_id", "text", "type",
    },
    "Product": {
        "brand", "category", "is_partner", "name", "price", "priority",
        "sku", "source", "source_type", "source_url",
    },
    "Category": {"name"},
}


def _safe_value(value: Any) -> Any:
    if value is None or isinstance(value, (bool, int, float)):
        return value
    if isinstance(value, str):
        return value[:2_000]
    if isinstance(value, (list, tuple)):
        return [_safe_value(item) for item in list(value)[:30]]
    if isinstance(value, dict):
        return {
            str(key)[:80]: _safe_value(item)
            for key, item in list(value.items())[:30]
        }
    return str(value)[:2_000]


def _primary_label(labels: list[str]) -> str:
    return next((label for label in ALLOWED_LABELS if label in labels), "Knowledge")


def _first_value(properties: dict[str, Any], keys: tuple[str, ...]) -> str:
    for key in keys:
        value = properties.get(key)
        if isinstance(value, list):
            value = "、".join(str(item) for item in value[:5])
        text = str(value or "").strip()
        if text:
            return text
    return ""


def serialize_node(node_id: str, labels: list[str], properties: dict[str, Any]) -> dict[str, Any]:
    node_type = _primary_label(list(labels or []))
    allowed = SAFE_PROPERTY_KEYS.get(node_type, set())
    safe_properties = {
        key: _safe_value(value)
        for key, value in dict(properties or {}).items()
        if key in allowed
    }
    name = _first_value(safe_properties, DISPLAY_KEYS.get(node_type, ()))
    if node_type == "Regulation":
        law_name = str(safe_properties.get("law_name") or "").strip()
        article = str(safe_properties.get("article") or "").strip()
        if law_name and article:
            name = law_name + " · " + article
    description = _first_value(
        safe_properties,
        DESCRIPTION_KEYS.get(node_type, ()),
    )
    if not name:
        name = node_type
    return {
        "id": str(node_id),
        "type": node_type,
        "name": name[:300],
        "description": description[:2_000],
        "properties": safe_properties,
    }


class KnowledgeExplorerRepository:
    """Small read-only repository; it never accepts raw Cypher from a caller."""

    def __init__(self, graph_repository: KnowledgeGraphRepository | None = None) -> None:
        self._graph = graph_repository or KnowledgeGraphRepository.from_env()

    def close(self) -> None:
        self._graph.close()

    def search(self, query: str, *, limit: int = 12) -> list[dict[str, Any]]:
        normalized = " ".join(str(query or "").split()).lower()[:80]
        if not normalized:
            return []
        safe_limit = max(1, min(int(limit), 30))
        cypher = """
        MATCH (n)
        WHERE any(label IN labels(n) WHERE label IN $allowed_labels)
        WITH n, labels(n) AS node_labels, properties(n) AS p
        WITH n, node_labels, p,
             coalesce(
               p.name_zh, p.name, p.name_en, p.normalized_name,
               p.risk_label, p.law_name, p.article, p.text, p.mongo_id, p.sku, ''
             ) AS primary_text,
             coalesce(p.aliases, []) AS aliases
        WHERE (p.status IS NULL OR p.status = 'active')
          AND (
            toLower(toString(primary_text)) CONTAINS $query
            OR any(alias IN aliases WHERE toLower(toString(alias)) CONTAINS $query)
          )
        RETURN elementId(n) AS id, node_labels AS labels, p AS properties,
               CASE
                 WHEN toLower(toString(primary_text)) = $query THEN 0
                 WHEN toLower(toString(primary_text)) STARTS WITH $query THEN 1
                 ELSE 2
               END AS rank
        ORDER BY rank ASC, toLower(toString(primary_text)) ASC
        LIMIT $limit
        """
        with self._graph.session() as session:
            rows = session.run(
                cypher,
                allowed_labels=list(ALLOWED_LABELS),
                query=normalized,
                limit=safe_limit,
            )
            return [
                serialize_node(row["id"], row["labels"], dict(row["properties"] or {}))
                for row in rows
            ]

    def neighborhood(self, node_id: str, *, limit: int = 18) -> dict[str, Any] | None:
        normalized_id = str(node_id or "").strip()[:220]
        if not normalized_id:
            return None
        safe_limit = max(1, min(int(limit), 30))
        node_query = """
        MATCH (n)
        WHERE elementId(n) = $node_id
          AND any(label IN labels(n) WHERE label IN $allowed_labels)
        RETURN elementId(n) AS id, labels(n) AS labels, properties(n) AS properties
        LIMIT 1
        """
        edge_query = """
        MATCH (n)-[r]-(m)
        WHERE elementId(n) = $node_id
          AND any(label IN labels(n) WHERE label IN $allowed_labels)
          AND any(label IN labels(m) WHERE label IN $allowed_labels)
        RETURN elementId(m) AS neighbor_id,
               labels(m) AS neighbor_labels,
               properties(m) AS neighbor_properties,
               elementId(startNode(r)) AS source_id,
               elementId(endNode(r)) AS target_id,
               type(r) AS relation,
               properties(r) AS relation_properties
        ORDER BY relation ASC
        LIMIT $limit
        """
        with self._graph.session() as session:
            row = session.run(
                node_query,
                node_id=normalized_id,
                allowed_labels=list(ALLOWED_LABELS),
            ).single()
            if row is None:
                return None
            center = serialize_node(row["id"], row["labels"], dict(row["properties"] or {}))
            nodes: dict[str, dict[str, Any]] = {center["id"]: center}
            edges: list[dict[str, Any]] = []
            for edge in session.run(
                edge_query,
                node_id=normalized_id,
                allowed_labels=list(ALLOWED_LABELS),
                limit=safe_limit,
            ):
                neighbor = serialize_node(
                    edge["neighbor_id"],
                    edge["neighbor_labels"],
                    dict(edge["neighbor_properties"] or {}),
                )
                relation = str(edge["relation"])
                source_id = str(edge["source_id"])
                target_id = str(edge["target_id"])
                relation_properties = dict(edge["relation_properties"] or {})
                source_node = center if center["id"] == source_id else neighbor
                evidence_status, evidence_reference = classify_edge_evidence(
                    relation,
                    relation_properties,
                    dict(source_node.get("properties") or {}),
                )
                if evidence_status == "needs-review" and not include_unreviewed_relations():
                    continue
                nodes[neighbor["id"]] = neighbor
                edges.append({
                    "id": source_id + ":" + relation + ":" + target_id,
                    "source": source_id,
                    "target": target_id,
                    "relation": relation,
                    "relation_label": RELATION_LABELS.get(relation, relation),
                    "evidence_status": evidence_status,
                    "evidence_reference": evidence_reference,
                    "properties": {
                        str(key)[:80]: _safe_value(value)
                        for key, value in relation_properties.items()
                        if str(key).lower() not in {"embedding", "vector"}
                    },
                })
        return {"center": center, "nodes": list(nodes.values()), "edges": edges}
