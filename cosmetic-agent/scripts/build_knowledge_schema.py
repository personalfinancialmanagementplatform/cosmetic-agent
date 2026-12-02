#!/usr/bin/env python3
"""Build schema/display documentation from source AST, CSS and the v1 snapshot.

Pure stdlib; no application imports, environment, network or model access.
Use --write to regenerate the two checked-in artifacts; default checks drift.
"""
from __future__ import annotations
import argparse
import ast
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = Path("data/knowledge_graph/schema")
DISPLAY = {
    "metadata": "版本與來源資訊", "nodes": "節點", "edges": "關係", "sources": "證據來源",
    "id": "穩定識別碼", "type": "節點型別", "name": "名稱", "aliases": "別名", "source_ids": "來源識別碼",
    "attributes": "完整保留的其他屬性", "description": "說明", "review_status": "審核狀態",
    "publication_status": "發布狀態", "reviewed_at": "審核日期", "source": "起點識別碼", "target": "終點識別碼",
    "relation": "關係型別", "evidence_status": "證據狀態", "evidence_reference": "證據描述", "source_locator": "來源定位",
    "references": "來源連結", "url": "網址", "title": "來源顯示名稱", "observed_in": "觀察位置",
    "verification_scope": "查核範圍", "resolution_status": "來源連結狀態", "properties": "原始巢狀屬性",
    "kg_id": "原圖譜識別碼", "kg_edge_id": "原關係識別碼", "entity_type": "原實體型別",
    "display_name": "原顯示名稱", "normalized_name": "正規化名稱", "name_en": "英文名稱", "short_label": "短標籤",
    "evidence_urls": "證據網址", "evidence_titles": "證據標題", "knowledge_patch_id": "知識修訂批次",
    "direction": "方向", "relation_label": "關係標籤", "label_zh": "中文標籤", "status": "原始狀態",
    "active_ingredient_text": "有效成分原文", "approved_indication_text": "核准適應症原文",
    "license_number": "許可證號", "license_holder": "許可證持有者", "manufacturer": "製造商",
    "manufacturer_country": "製造國別", "dosage_form": "劑型", "drug_category": "藥品分類",
    "cancellation_status": "註銷狀態", "caveat_zh_tw": "中文注意事項", "ambiguity": "名稱歧義",
    "benefits": "原收錄作用", "risks": "原收錄風險", "ingredient_type": "成分類型", "last_verified_at": "最後查核日期",
    "snapshot_status": "原快照狀態", "source_types": "來源類型", "suitable_for": "原收錄適用項", "usage_notes": "使用備註",
    "schema_version": "資料契約版本", "source_sha256": "原始資料 SHA256", "source_path": "原始資料路徑",
    "node_count": "節點數量", "edge_count": "關係數量", "source_count": "來源數量", "normalization_scope": "正規化範圍",
    "origin_metadata": "保留的原始版本資訊", "source_reported_counts": "原始資料宣告數量",
}
PROMOTED_DISPLAY = {
    "ambiguity_required": "需呈現名稱歧義", "display_group": "畫面關係群組", "display_priority": "畫面顯示優先順序",
    "inverse_label_zh_tw": "反向關係繁體中文標籤", "label_zh_tw": "關係繁體中文標籤", "user_visible": "原始使用者可見標記",
}


def literal_constant(path, name):
    for statement in ast.parse(path.read_text()).body:
        if isinstance(statement, ast.AnnAssign) and isinstance(statement.target, ast.Name) and statement.target.id == name:
            value = statement.value
        elif isinstance(statement, ast.Assign) and any(isinstance(target, ast.Name) and target.id == name for target in statement.targets):
            value = statement.value
        else:
            continue
        if isinstance(value, ast.Call) and isinstance(value.func, ast.Name) and value.func.id in {"frozenset", "set", "tuple", "list"}:
            value = value.args[0]
        return ast.literal_eval(value)
    raise ValueError(f"missing literal contract {name}")


def ts_map(text, name):
    block = re.search(r"const " + re.escape(name) + r"[^=]*=\s*\{(.*?)^\};", text, re.S | re.M)
    if not block:
        raise ValueError(f"missing frontend map {name}")
    pairs = re.findall(r'^\s*(\w+):\s*("(?:[^"\\]|\\.)*")\s*,?\s*$', block[1], re.M)
    return {key: json.loads(value) for key, value in pairs}


def annotation(key, schema):
    return {"x-display-name": DISPLAY.get(key, "原始欄位：" + key), **schema}


def observed_schema(values):
    groups = defaultdict(list)
    for value in values:
        kind = ("null" if value is None else "boolean" if isinstance(value, bool) else
                "integer" if isinstance(value, int) else "number" if isinstance(value, float) else
                "string" if isinstance(value, str) else "array" if isinstance(value, list) else "object")
        groups[kind].append(value)
    variants = []
    for kind, grouped in sorted(groups.items()):
        schema = {"type": kind}
        if kind == "array":
            children = [item for array in grouped for item in array]
            schema["items"] = observed_schema(children) if children else {}
        elif kind == "object":
            fields = sorted({key for value in grouped for key in value})
            schema.update(properties={key: annotation(key, observed_schema([value[key] for value in grouped if key in value])) for key in fields}, additionalProperties=True)
        variants.append(schema)
    return variants[0] if len(variants) == 1 else {"anyOf": variants} if variants else {}


def field_inventory(records):
    return {key: annotation(key, observed_schema([row[key] for row in records if key in row]))
            for key in sorted({key for row in records for key in row})}


def palette(css, node_type):
    blocks = [(selector.strip(), body) for selector, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css)]
    background = lambda body: re.search(r"(?:^|;)\s*background:\s*([^;]+)", body)[1].strip()
    base = next(background(body) for selector, body in blocks if selector == ".node")
    center = next(background(body) for selector, body in blocks if selector == ".centerNode")
    legend = next(background(body) for selector, body in blocks if selector == ".graphLegend i")
    matched = []
    for selector, body in blocks:
        kinds = re.findall(r'\.node\[data-kind\*="([^"]+)"\]', selector)
        if any(kind in node_type.lower() for kind in kinds):
            base = center = background(body)  # Attribute specificity exceeds .centerNode.
            matched.append(selector)
        kinds = re.findall(r'\.graphLegend i\[data-kind\*="([^"]+)"\]', selector)
        if any(kind in node_type.lower() for kind in kinds):
            legend = background(body)
    return {"data_kind": node_type.lower(), "outer_background": base, "center_background": center,
            "outer_colors": re.findall(r"#[0-9a-fA-F]{6}", base), "legend_color": legend,
            "matched_selectors_in_cascade_order": matched}


def build(root=ROOT):
    snapshot_path = root / "data/knowledge_graph/v1/knowledge_map.json"
    snapshot = json.loads(snapshot_path.read_text())
    view = root / "app/services/knowledge_graph_view.py"
    categories = literal_constant(view, "ENTITY_CATEGORIES")
    presentations = literal_constant(view, "RELATION_PRESENTATIONS")
    profiles = literal_constant(view, "VIEW_PROFILES")
    cloud = literal_constant(root / "app/repositories/reviewed_cloud_repository.py", "PUBLIC_RELATIONS")
    pipeline = literal_constant(root / "app/services/knowledge_query_pipeline.py", "ALLOWED_KNOWLEDGE_RELATIONS")
    patch_path = root / "scripts/apply_reviewed_knowledge_patch.py"
    patch_relations, patch_types = literal_constant(patch_path, "ALLOWED_RELATIONS"), literal_constant(patch_path, "ALLOWED_TYPES")
    storage = literal_constant(root / "scripts/migrate_knowledge_seed_v1.py", "TYPE_TO_LABEL")
    frontend = root.parent / "frontend/app/knowledge-map"
    page, css = (frontend / "page.tsx").read_text(), (frontend / "KnowledgeMap.module.css").read_text()
    node_labels, relation_labels = ts_map(page, "NODE_TYPE_LABELS"), ts_map(page, "RELATION_LABELS")
    types = sorted(set(categories) | {row["type"] for row in snapshot["nodes"]})
    relations = sorted(set(presentations) | {row["relation"] for row in snapshot["edges"]} | {"MAY_CAUSE", "SUPPORT_WITH"})
    text = {"type": "string"}
    nonempty = {"type": "string", "minLength": 1}
    strings = {"type": "array", "items": nonempty}
    unique_strings = {**strings, "uniqueItems": True}
    node_required = ["id", "type", "name", "aliases", "source_ids", "attributes"]
    edge_required = ["id", "source", "target", "relation", "source_ids", "attributes"]
    node_fields = {"id": nonempty, "type": {**nonempty, "enum": types}, "name": nonempty, "aliases": unique_strings,
                   "source_ids": unique_strings, "attributes": {"$ref": "#/$defs/nodeAttributes"},
                   **{key: text for key in ("description", "review_status", "publication_status", "reviewed_at")}}
    edge_fields = {"id": nonempty, "source": nonempty, "target": nonempty, "relation": {**nonempty, "enum": relations},
                   "source_ids": unique_strings, "attributes": {"$ref": "#/$defs/edgeAttributes"},
                   **{key: text for key in ("evidence_status", "evidence_reference", "source_locator", "reviewed_at")}}
    for fields in (node_fields, edge_fields):
        fields["reviewed_at"] = {**text, "format": "date"}
    inventory = {kind: field_inventory(snapshot[kind]) for kind in ("nodes", "edges")}
    definitions = {}
    for kind, fields, required, canonical in (("node", node_fields, node_required, "nodes"), ("edge", edge_fields, edge_required, "edges")):
        # Mirror the normalizer's properties-only promotion without changing the
        # original v1 field inventory. Conflicting existing top-level values are
        # not overwritten; their nested representation remains documented too.
        promoted_records = []
        for row in snapshot[canonical]:
            promoted = dict(row)
            if isinstance(row.get("properties"), dict):
                for key, value in row["properties"].items():
                    if key not in promoted:
                        promoted[key] = value
            promoted_records.append(promoted)
        attribute_fields = {key: value for key, value in field_inventory(promoted_records).items() if key not in fields}
        for key, label in PROMOTED_DISPLAY.items():
            if key in attribute_fields:
                attribute_fields[key] = {**attribute_fields[key], "x-display-name": label}
        definitions[kind] = {"type": "object", "required": required, "additionalProperties": False,
                             "properties": {key: annotation(key, value) for key, value in fields.items()}}
        definitions[kind + "Attributes"] = {"type": "object", "additionalProperties": True,
            "properties": attribute_fields,
            "x-preservation-policy": "Keep every nonempty extra/unknown field, including original labels and nested properties; remove only verified exact mirrors/duplicates; Conflicting IDs/edge identities fail normalization; different nested values stay in attributes.properties for review, never silently overwrite canonical fields."}
    reference_fields = {"url": {**nonempty, "format": "uri", "pattern": r"^https://[^/\s?#@]+(?:[/?#][^\s]*)?$"}, "title": nonempty,
                        "observed_in": {"oneOf": [text, strings]}, "verification_scope": {"oneOf": [text, strings]}}
    definitions["sourceReference"] = {"type": "object", "required": ["url", "title"], "additionalProperties": False,
                                      "properties": {key: annotation(key, value) for key, value in reference_fields.items()}}
    definitions["source"] = {"type": "object", "required": ["id", "references", "resolution_status"], "additionalProperties": False,
        "properties": {"id": annotation("id", nonempty), "references": annotation("references", {"type": "array", "items": {"$ref": "#/$defs/sourceReference"}}),
                       "resolution_status": annotation("resolution_status", {"type": "string", "enum": ["linked", "unresolved"]})},
        "allOf": [
            {"if": {"properties": {"resolution_status": {"const": "linked"}}}, "then": {"properties": {"references": {"minItems": 1}}}},
            {"if": {"properties": {"resolution_status": {"const": "unresolved"}}}, "then": {"properties": {"references": {"maxItems": 0}}}},
        ]}
    count = {"type": "integer", "minimum": 0}
    metadata_fields = {
        "schema_version": {"type": "string", "const": "2.0"},
        "source_sha256": {"type": "string", "pattern": "^[0-9a-fA-F]{64}$"}, "source_path": nonempty,
        "node_count": count, "edge_count": count, "source_count": count, "normalization_scope": nonempty,
        "origin_metadata": {"type": "object", "additionalProperties": True},
        "source_reported_counts": {"type": "object", "additionalProperties": True,
            "properties": {key: annotation(key, count) for key in ("node_count", "edge_count", "source_count")}},
    }
    aliases = {"node.id": ["id", "kg_id"], "node.type": ["type", "entity_type"], "node.name": ["name", "display_name"],
               "edge.id": ["id", "kg_edge_id", "properties.kg_edge_id"],
               "edge.source": ["source", "source_id", "from"], "edge.target": ["target", "target_id", "to"],
               "edge.relation": ["relation", "type"], "storage_labels": storage}
    schema = {"$schema": "https://json-schema.org/draft/2020-12/schema", "$id": "urn:blink:knowledge-graph:2.0",
        "title": "BLINK canonical knowledge graph 2.0", "x-display-name": "BLINK 知識圖譜資料契約",
        "type": "object", "required": ["metadata", "nodes", "edges", "sources"], "additionalProperties": False,
        "properties": {"metadata": annotation("metadata", {"type": "object", "required": ["schema_version"], "additionalProperties": True,
            "properties": {key: annotation(key, value) for key, value in metadata_fields.items()}}),
            **{plural: annotation(plural, {"type": "array", "items": {"$ref": "#/$defs/" + singular}})
               for plural, singular in (("nodes", "node"), ("edges", "edge"), ("sources", "source"))}},
        "$defs": definitions, "x-observed-v1-fields": inventory, "x-alias-field-mappings": aliases,
        "x-semantic-validation": ["IDs unique per collection", "Every edge endpoint exists", "source_ids resolve to sources",
                                  "Schema acceptance does not approve a claim or widen runtime/import allowlists"],
        "x-source-v1-sha256": hashlib.sha256(snapshot_path.read_bytes()).hexdigest()}
    by_id = {row["id"]: row for row in snapshot["nodes"]}
    observed_pairs = defaultdict(set)
    for edge in snapshot["edges"]:
        observed_pairs[edge["relation"]].add((by_id[edge["source"]]["type"], by_id[edge["target"]]["type"]))
    node_catalog = {kind: {"display_name_zh": categories.get(kind, ("unknown", node_labels.get(kind, kind)))[1],
        "category": categories.get(kind, ("unknown", "其他"))[0], "profile": list(profiles.get(kind, ())),
        "frontend_label": node_labels.get(kind), "frontend_label_fallback": {"center": "搜尋主題", "outer": "關聯節點"},
        "frontend_colors": palette(css, kind), "patch_import_allowed": kind in patch_types,
        "observed_v1_count": sum(row["type"] == kind for row in snapshot["nodes"])} for kind in types}
    relation_catalog = {relation: {**presentations.get(relation, {"label": relation.replace("_", " "), "inverse": None, "group": "legacy-observed-unpresented"}),
        "frontend_label_map_value": relation_labels.get(relation), "frontend_raw_relation_fallback": relation_labels.get(relation, relation.replace("_", " ")),
        "observed_endpoint_pairs": [{"source_type": a, "target_type": b} for a, b in sorted(observed_pairs[relation])],
        "endpoint_pairs_are_validation_whitelist": False, "runtime_presentation_exists": relation in presentations,
        "cloud_allowed": relation in cloud, "pipeline_allowed": relation in pipeline, "patch_import_allowed": relation in patch_relations,
        "dynamic_labels": {"label_uses": "target.type", "inverse_uses": "source.type", "mapping": {"SkinConcern": "相關膚況", "Ingredient": "相關成分"}, "fallback": "相關資料"} if relation == "RELATED_CONCERN" else None}
        for relation in relations}
    status_labels = {"approved": "已核准", "verified": "已查核", "official-regulatory": "官方監管來源", "needs-review": "待審核",
        "reviewed": "已審閱", "documented": "已有文件", "source-linked": "已有來源連結", "derived": "衍生資料",
        "ontology-review": "本體待審", "derived-review": "衍生資料待審", "unknown": "未知", "published": "已發布",
        "draft": "草稿", "linked": "已有來源連結", "unresolved": "來源尚未解析"}
    observed_statuses = {key: sorted({row[key] for kind in ("nodes", "edges") for row in snapshot[kind] if isinstance(row.get(key), str)})
                         for key in ("review_status", "publication_status", "evidence_status", "status", "snapshot_status", "cancellation_status")}
    for values in observed_statuses.values():
        for value in values:
            status_labels.setdefault(value, value)
    catalog = {"schema_version": "2.0", "scope": "Descriptive catalog, not a schema/clinical/import whitelist expansion",
        "node_types": node_catalog, "relations": relation_catalog,
        "frontend_additional_type_labels": {key: value for key, value in node_labels.items() if key not in types},
        "frontend_relation_label_map": relation_labels,
        "frontend_label_rules": {"node": "properties.short_label, else name with parenthesized text removed; existing readable shortcuts; truncate center to 7 and outer to 5 UTF-16 code units with ellipsis",
            "edge": "relation_label ?? label ?? relation ?? type; map via frontend RELATION_LABELS, else replace underscores with spaces",
            "unknown_node_type": {"center": "搜尋主題", "outer": "關聯節點"}},
        "allowlists": {"cloud_relations": sorted(cloud), "pipeline_relations": sorted(pipeline), "patch_relations": sorted(patch_relations),
                       "patch_node_types": sorted(patch_types), "cloud_approved_evidence": sorted(literal_constant(root / "app/repositories/reviewed_cloud_repository.py", "APPROVED_STATUSES"))},
        "status_display_values": status_labels, "status_display_scope": "Catalog labels for documentation; existing frontend does not promise these status badges",
        "observed_status_values": observed_statuses, "observed_endpoint_pairs_scope": "v1 observations only; absent pairs are not prohibited and present pairs do not approve medical claims",
        "source_v1_sha256": schema["x-source-v1-sha256"]}
    return schema, catalog


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    for name, value in zip(("knowledge_graph.schema.json", "display_catalog.json"), build()):
        path = ROOT / OUTPUT / name
        content = json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
        if args.write:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content)
        elif not path.is_file() or path.read_text() != content:
            raise SystemExit("schema/catalog drift: regenerate with --write")
    print("knowledge schema and display catalog: " + ("generated" if args.write else "consistent"))


if __name__ == "__main__":
    main()
