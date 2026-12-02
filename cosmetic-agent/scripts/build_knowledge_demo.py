#!/usr/bin/env python3
"""Build a deterministic public demo bundle offline; no models, DB or .env.

Only checked-in snapshot records passing the existing public relation/evidence
filter and view profiles are included. Pending enrichment is rendered only in
the separate draft preview, never merged into the public demo graph.
"""
from __future__ import annotations

import hashlib
from html import escape
import json
from pathlib import Path

from audit_knowledge_neighborhood import seed, view, reviewed_graph
from knowledge_data_sources import public_url, reconciled_source_catalog

ROOT = Path(__file__).resolve().parents[1]
SNAPSHOT = ROOT / "data/knowledge_graph/v1/knowledge_map.json"
NORMALIZED = ROOT / "data/knowledge_graph/v2/knowledge_map.normalized.json"
OUTPUT = ROOT.parent / "frontend/public/knowledge-demo/bundle.json"
CANDIDATE = ROOT / "data/knowledge_audits/symptom_enrichment_candidate_2026-11-30.json"
CANDIDATE_REVIEW = ROOT / "data/knowledge_audits/symptom_enrichment_source_review_2026-12-01.json"
EVIDENCE_HOLDS = ROOT / "data/knowledge_audits/demo_evidence_holds_2026-12-01.json"
EVIDENCE_REVIEW = ROOT / "data/knowledge_audits/evidence_gap_review_2026-12-01.json"
CLEANSING_CANDIDATE = ROOT / "data/knowledge_audits/seborrheic_cleansing_candidate_2026-12-01.json"

SCENES = [
    {"query": "閉鎖性粉刺", "title": "從膚況理解照護", "steps": ["查看外觀與形成因素", "沿溫和清潔或疏通毛孔展開", "查看避免擠壓的注意事項"]},
    {"query": "水楊酸", "title": "把作用與風險一起看", "steps": ["查看主要作用", "查看乾燥刺激與破損皮膚提醒", "沿功能節點看其他關聯，不推定成分可以互換"]},
    {"query": "乾燥脫皮", "title": "從照護需求串起成分", "steps": ["查看保濕與溫和清潔", "以保濕為中心展開", "比較相關功能與成分，不當作個人用藥建議"]},
]


def validate_evidence_holds(snapshot, holds, snapshot_hash, review_hash):
    if holds.get("baseline_sha256") != snapshot_hash or holds.get("review_sha256") != review_hash:
        raise ValueError("demo evidence holds belong to changed baseline/review inputs")
    edge_ids = {edge["id"] for edge in snapshot["edges"]}
    node_ids = {node["id"] for node in snapshot["nodes"]}
    blocked = {item["edge_id"] for item in holds["withheld_edges"]}
    descriptions = set(holds["withheld_node_descriptions"])
    if not blocked <= edge_ids or not descriptions <= node_ids:
        raise ValueError("demo evidence hold refers to an unknown record")
    if any(not item.get("reason_zh", "").strip() for item in holds["withheld_edges"]):
        raise ValueError("demo evidence hold requires an auditable reason")
    return blocked, descriptions


def build():
    raw = SNAPSHOT.read_bytes()
    snapshot = json.loads(raw)
    holds = json.loads(EVIDENCE_HOLDS.read_text())
    blocked_edges, blocked_descriptions = validate_evidence_holds(
        snapshot, holds, hashlib.sha256(raw).hexdigest(), hashlib.sha256(EVIDENCE_REVIEW.read_bytes()).hexdigest())
    normalized_raw = NORMALIZED.read_bytes()
    normalized = json.loads(normalized_raw)
    if normalized.get("metadata", {}).get("source_sha256") != hashlib.sha256(raw).hexdigest():
        raise ValueError("normalized data is stale; normalize the pinned snapshot first")
    repository = seed.KnowledgeSeedRepository(NORMALIZED)
    catalog, regulatory = reconciled_source_catalog(snapshot, hashlib.sha256(raw).hexdigest())
    graphs, entities = {}, []
    for record in repository.nodes.values():
        original = repository.neighborhood(record["id"], depth=1, limit=120)
        original["edges"] = [edge for edge in original["edges"] if edge["id"] not in blocked_edges]
        graph = view.apply_graph_view(reviewed_graph(original), expandable_edge_limit=30)
        safe_nodes = []
        for node in graph["nodes"]:
            properties = node.get("properties") or {}
            safe_nodes.append({"id": node["id"], "name": node["name"], "type": node["type"],
                               "description": "" if node["id"] in blocked_descriptions else node.get("description", ""),
                               "properties": {key: properties[key] for key in ("aliases", "source_ids", "review_status", "publication_status") if key in properties}})
        nodes_by_id = {node["id"]: node for node in safe_nodes}
        safe_edges = [{key: edge[key] for key in (
            "id", "source", "target", "relation", "relation_label", "display_label_zh",
            "inverse_label_zh", "direction_from_center", "display_group", "evidence_status",
            "source_ids", "source_locator", "reviewed_at", "evidence_reference",
        ) if key in edge} for edge in graph["edges"]]
        graphs[record["id"]] = {
            "center": nodes_by_id[record["id"]], "nodes": safe_nodes, "edges": safe_edges,
            "data_source": {"backend": "bundled-json", "scope": "demo", "live_database": False, "llm_used": False},
            "expansion": {"empty_reason": None if safe_edges else "no_reviewed_relations"},
        }
        aliases = [record.get("name"), record.get("name_en"), *(record.get("aliases") or [])]
        entities.append({"id": record["id"], "name": record["name"], "type": record["type"],
                         "aliases": list(dict.fromkeys(value for value in aliases if isinstance(value, str) and value.strip()))})
    used_sources = {identifier for graph in graphs.values() for edge in graph["edges"] for identifier in edge.get("source_ids", [])}
    return {
        "version": "blink-demo-public-v2", "sourceDate": snapshot.get("metadata", {}).get("exported_at", ""),
        "sourceHash": hashlib.sha256(raw).hexdigest(), "snapshotVersion": snapshot.get("metadata", {}).get("version"),
        "dataFormat": "2.0", "normalizedHash": hashlib.sha256(normalized_raw).hexdigest(),
        "scope": "Explicit offline demo; source flags retained, no clinical approval newly asserted",
        "scenes": SCENES, "entities": entities, "graphs": graphs, "sources": catalog,
        "unresolvedSourceIds": sorted(used_sources - catalog.keys()),
        "evidenceHolds": {"edgeCount": len(blocked_edges), "edgeIds": sorted(blocked_edges),
                          "reason": "來源支持範圍待釐清，暫不展示；未修改原始快照或正式資料庫。"},
        "regulatoryVerification": {"datasetIdentityConfirmed": True, "individualRecordsVerified": False,
                                   "unverifiedNodeIds": [item["node_id"] for item in regulatory["individual_license_reviews"]]},
        "notIncluded": "Pending symptom enrichment and unsupported public relations are not silently promoted",
    }


def validate_candidate_preview(candidate, review, snapshot_hash, candidate_hash):
    """A checked-source badge applies only to the exact reviewed draft bytes."""
    integrity = review.get("input_integrity") or {}
    if (candidate.get("baseline_sha256") != snapshot_hash
            or integrity.get("baseline_sha256") != snapshot_hash
            or integrity.get("candidate_sha256") != candidate_hash
            or review.get("candidate_id") != candidate.get("candidate_id")):
        raise ValueError("candidate source review is stale; review the changed inputs first")
    if (candidate.get("review_status") != "needs-review" or candidate.get("reviewer") is not None
            or review.get("review_status") != "automated_source_review_passed"
            or review.get("publication_status") != "candidate_only_not_published"):
        raise ValueError("this preview requires an explicitly pending, source-checked draft")
    expected_pairs = {(source, target) for source in (
        "concern_dry_flaky_skin", "concern_seborrheic_dermatitis") for target in (
        "symptom_visible_flaking", "symptom_skin_itching")}
    edges = candidate.get("proposed_edges", [])
    if (len(edges) != 4 or {(e["source"], e["target"]) for e in edges} != expected_pairs
            or any(e.get("relation") != "HAS_SYMPTOM" or e.get("evidence_status") != "needs-review" for e in edges)):
        raise ValueError("candidate diagram endpoints/directions must match the reviewed symptom batch")
    approved = {edge["edge_id"]: edge for edge in review.get("edge_reviews", [])}
    for edge in edges:
        check = approved.get(edge["id"], {})
        if (check.get("verdict") != "supported"
                or any(check.get(field) != edge[field] for field in ("source", "target", "relation"))):
            raise ValueError("candidate edge lacks a matching supported source review")


def candidate_preview():
    """Separate draft preview; never change public bundle or approval fields."""
    raw = CANDIDATE.read_bytes()
    candidate = json.loads(raw)
    validate_candidate_preview(candidate, json.loads(CANDIDATE_REVIEW.read_text()),
                               hashlib.sha256(SNAPSHOT.read_bytes()).hexdigest(),
                               hashlib.sha256(raw).hexdigest())
    if {node["id"] for node in candidate["proposed_nodes"]} != {"symptom_visible_flaking", "symptom_skin_itching"} or len(candidate["proposed_edges"]) != 4:
        raise ValueError("candidate diagram must be updated for the changed candidate batch")
    snapshot = json.loads(SNAPSHOT.read_text())
    names = {node["id"]: node["name"] for node in snapshot["nodes"] + candidate["proposed_nodes"]}
    sources = {source["id"]: source for source in candidate["sources"]}
    cleansing_raw = CLEANSING_CANDIDATE.read_bytes()
    cleansing = json.loads(cleansing_raw)
    holds = json.loads(EVIDENCE_HOLDS.read_text())
    if (hashlib.sha256(cleansing_raw).hexdigest() != holds.get("cleansing_candidate_sha256")
            or cleansing.get("baseline_sha256") != candidate["baseline_sha256"]
            or cleansing.get("source_review", {}).get("sha256") != hashlib.sha256(EVIDENCE_REVIEW.read_bytes()).hexdigest()
            or cleansing.get("review_status") != "needs-review" or cleansing.get("reviewer") is not None):
        raise ValueError("cleansing candidate/source review changed; review before previewing")
    care_edge, = cleansing["proposed_edges"]
    care_links = " ".join('<a href="' + escape(public_url(source["url"]) or "#", quote=True)
                          + '" target="_blank" rel="noopener noreferrer">' + escape(source["title"]) + '</a>'
                          for source in cleansing["sources"])
    care_section = ('<section class="card"><h2>新增照護候選・1 條關係</h2><p><strong>'
                    + escape(names[care_edge["source"]]) + ' → 照護方向 → ' + escape(names[care_edge["target"]])
                    + '</strong></p><p>' + escape(care_edge["claim"]) + '</p><p class="note">'
                    + escape(cleansing["population_scope"]) + ' ' + escape(cleansing["directionality"]["reverse"])
                    + '</p><details><summary>查看照護來源與適用範圍</summary>' + care_links + '<p>'
                    + escape(care_edge["source_locator"]) + '</p></details><p>此候選不會批准原有泛稱舒緩關係；尚非正式發布，不取代個別診斷及治療。</p></section>')
    rows = []
    for edge in candidate["proposed_edges"]:
        references = " ".join(
            '<a href="' + escape(public_url(sources[identifier]["url"]) or "#", quote=True) + '" target="_blank" rel="noopener noreferrer">' + escape(sources[identifier]["title"]) + '</a>'
            for identifier in edge["source_ids"]
        )
        rows.append('<tr><td>' + escape(names[edge["source"]]) + '</td><td>可能表現</td><td>' + escape(names[edge["target"]]) + '</td><td><details><summary>查看原始來源</summary>' + references + '<p>' + escape(edge["source_locator"]) + '</p></details></td></tr>')
    title = "共同症狀，保留不同可能"
    return '''<!doctype html><html lang="zh-Hant"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>知識圖譜補充候選預覽</title><style>
*{box-sizing:border-box}body{margin:0;background:#f6f5f1;color:#21342f;font:16px/1.7 system-ui,sans-serif}main{max-width:980px;margin:auto;padding:36px 20px}a{color:#166151}h1{font-size:clamp(28px,5vw,44px);line-height:1.25;margin:16px 0}h2{font-size:22px}.badge{display:inline-block;background:#fff1c9;color:#665015;padding:6px 12px;border-radius:8px;font-weight:700}.intro{max-width:760px}.card{background:white;border:1px solid #dce2dc;border-radius:18px;padding:24px;margin:24px 0}.scroll{overflow:auto}svg{width:100%;min-width:500px;height:auto}svg text{font-family:system-ui,sans-serif;font-size:18px;fill:#21342f}.edge{stroke:#739c8d;stroke-width:2.5;stroke-dasharray:7 5;fill:none}.concern{fill:#e8e5f8;stroke:#9e94c4}.symptom{fill:#e2f1e9;stroke:#75a992}table{border-collapse:collapse;width:100%;min-width:600px}th,td{text-align:left;padding:14px 10px;border-bottom:1px solid #e4e8e4}summary{cursor:pointer;color:#166151}footer{font-size:14px;color:#55665e}.note{border-left:4px solid #b89542;padding-left:16px}details p{font-size:13px;max-width:370px;overflow-wrap:anywhere}
</style><main><a href="/knowledge-map?demo=1">← 返回固定資料示範</a><p class="badge">來源已核對（自動複核）｜候選預覽・尚未正式發布</p><h1>''' + title + '''</h1><p class="intro">這批補充把「膚況」和「症狀」分開：同一個症狀可以連到多個相關膚況，讓讀者看見關係，也看見不能直接下結論的地方。</p>
<section class="card" aria-labelledby="graph-title"><h2 id="graph-title">2 個新增症狀・4 條候選關係</h2><div class="scroll"><svg viewBox="0 0 800 300" role="img" aria-label="乾燥脫皮及脂漏性皮膚炎各自以可能表現連到可見脫屑及皮膚搔癢；不代表診斷">
<defs><marker id="arrow" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto"><path d="M0,0 L8,4 L0,8" fill="#739c8d"/></marker></defs>
<path class="edge" marker-end="url(#arrow)" d="M205 85 L205 215"/><path class="edge" marker-end="url(#arrow)" d="M230 85 C330 130 480 165 570 215"/>
<path class="edge" marker-end="url(#arrow)" d="M595 85 L595 215"/><path class="edge" marker-end="url(#arrow)" d="M570 85 C470 130 320 165 230 215"/>
<rect class="concern" x="80" y="25" width="250" height="60" rx="18"/><text x="205" y="63" text-anchor="middle">乾燥脫皮</text>
<rect class="concern" x="470" y="25" width="250" height="60" rx="18"/><text x="595" y="63" text-anchor="middle">脂漏性皮膚炎</text>
<rect class="symptom" x="80" y="215" width="250" height="60" rx="18"/><text x="205" y="253" text-anchor="middle">可見脫屑</text>
<rect class="symptom" x="470" y="215" width="250" height="60" rx="18"/><text x="595" y="253" text-anchor="middle">皮膚搔癢</text>
<rect x="320" y="130" width="160" height="38" rx="15" fill="#fff"/><text x="400" y="156" text-anchor="middle">可能表現</text></svg></div>
<p class="note">正向閱讀：這個膚況可能伴隨這個症狀。反向閱讀：這個症狀可能與多個膚況相關，不能據此確診，也不是完整病因清單。</p></section>
<section class="card"><h2>每條關係都有可回查的來源</h2><div class="scroll"><table><thead><tr><th>膚況</th><th>關係</th><th>症狀</th><th>證據</th></tr></thead><tbody>''' + "".join(rows) + '''</tbody></table></div></section>
''' + care_section + '''<footer><p>此頁使用本機候選資料與 AAD 原始來源定位，未呼叫語言模型、未寫入正式圖譜。自動來源複核不等於醫療專業簽核；正式審核尚未完成。</p><p>待辦：確認正式資料版本、處理既有「脫屑」別名歧義、完成審核，再執行小批匯入與回復驗證。</p></footer></main></html>'''


if __name__ == "__main__":
    bundle = build()
    preview = candidate_preview()  # Validate both artifacts before changing either file.
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(bundle, ensure_ascii=False, indent=2) + "\n")
    OUTPUT.with_name("candidate-preview.html").write_text(preview, encoding="utf-8")
    print(json.dumps({"output": str(OUTPUT), "centers": len(bundle["graphs"]),
                      "sources": len(bundle["sources"]), "unresolved_source_ids": bundle["unresolvedSourceIds"]}))
