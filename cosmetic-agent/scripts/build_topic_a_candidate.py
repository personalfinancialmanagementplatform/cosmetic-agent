#!/usr/bin/env python3
"""Assemble the assigned A-topic proposals offline, without publishing a graph.

Ownership and source-review checks run before writing fixed output paths.
The existing normalizer remains the only canonical graph serializer.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import signal

from knowledge_data_sources import public_url, reconciled_source_catalog
from normalize_knowledge_data import normalize_candidate, normalize_lookup

ROOT = Path(__file__).resolve().parents[1]
AUDITS = ROOT / "data/knowledge_audits"
BASELINE = ROOT / "data/knowledge_graph/v1/knowledge_map.json"
OWNERSHIP = AUDITS / "topic_ownership_2026-12-01.json"
PROPOSALS = (
    AUDITS / "topic_a_acne_source_proposals_2026-12-01.json",
    AUDITS / "topic_a_pigment_source_proposals_2026-12-01.json",
    AUDITS / "topic_a_acne_extension_source_proposals_2026-12-01.json",
    AUDITS / "topic_a_sun_aging_source_proposals_2026-12-01.json",
    AUDITS / "topic_a_active_source_proposals_2026-12-01.json",
    AUDITS / "topic_a_pores_source_proposals_2026-12-01.json",
    AUDITS / "topic_a_melasma_source_proposals_2026-12-01.json",
    AUDITS / "topic_a_drug_safety_source_proposals_2026-12-01.json",
    AUDITS / "topic_a_remaining_concerns_source_proposals_2026-12-01.json",
)
CANDIDATE = AUDITS / "topic_a_enrichment_candidate_2026-12-01.json"
NORMALIZED = ROOT / "data/knowledge_graph/v2/candidates/kg-topic-a-enrichment-20261201.json"
REPORT = AUDITS / "topic_a_integration_2026-12-01.json"
DOCUMENT = ROOT / "docs/architecture/TOPIC_A_PROGRESS_2026-12-01.md"


def read(path):
    raw = path.read_bytes()
    if len(raw) > 2 * 1024 * 1024:
        raise ValueError("topic input exceeds 2 MiB budget")
    return json.loads(raw), hashlib.sha256(raw).hexdigest()


def assemble(baseline, baseline_hash, ownership, proposals):
    """Validate the split, evidence coverage, and new-only delta before merge."""
    if ownership["baseline_sha256"] != baseline_hash:
        raise ValueError("ownership baseline changed")
    base_nodes = {n["id"]: n for n in baseline["nodes"]}
    owners = ownership["node_owners"]
    assigned_ids = [i for g in ownership["groups"].values() for i in g["node_ids"]]
    topics = [i for g in ownership["groups"].values() for i in g["topic_numbers"]]
    if len(assigned_ids) != len(set(assigned_ids)) or set(assigned_ids) != set(base_nodes) or sorted(topics) != list(range(1, 31)):
        raise ValueError("ownership has duplicate or missing assignments")
    if owners != {i: group[0] for group, details in ownership["groups"].items() for i in details["node_ids"]}:
        raise ValueError("owner index differs from work packages")
    reserved = ownership["reserved_candidate_nodes"]
    if {n["id"] for n in reserved} != set(ownership["b_candidate_node_ids"]) or any(n["owner"] != "B" for n in reserved):
        raise ValueError("reserved B candidates differ from assignment")
    registered_owners = dict(owners)
    sources, nodes, edges, reviews, deferred = {}, {}, {}, [], []
    used_ids = set(base_nodes) | set(ownership["b_candidate_node_ids"])
    triples = {(e["source"], e["relation"], e["target"]) for e in baseline["edges"]}
    existing_edges = {e["id"] for e in baseline["edges"]}
    names = {normalize_lookup(v) for n in [*baseline["nodes"], *reserved] for v in [n["name"], *n.get("aliases", [])]}
    for proposal in proposals:
        if proposal.get("baseline_sha256") != baseline_hash:
            raise ValueError("proposal baseline changed")
        if proposal.get("review_status") != "needs-review" or proposal.get("reviewer") is not None:
            raise ValueError("proposal cannot promote approval")
        for source in proposal["sources"]:
            if not public_url(source["url"]) or not source.get("title", "").strip():
                raise ValueError("source URL/title is invalid")
            if source["id"] in sources and sources[source["id"]] != source:
                raise ValueError("source identity conflict")
            sources[source["id"]] = deepcopy(source)
        for node in proposal["proposed_nodes"]:
            if node["id"] in used_ids or node["id"] in nodes:
                raise ValueError("node collides with baseline or another owner")
            packages = sorted({e["work_package"] for e in proposal["proposed_edges"] if node["id"] in (e["source"], e["target"])})
            if node.get("owner", "A") != "A" or not packages or not set(packages) <= {"A1", "A2", "A3", "A4", "A5"}:
                raise ValueError("new node owner/work package is not registered to A")
            if node.get("work_package", packages[0]) not in packages:
                raise ValueError("new node work package differs from its relationships")
            spellings = {normalize_lookup(v) for v in [node["name"], *node.get("aliases", [])]}
            if spellings & names:
                raise ValueError("new node name/alias needs reconciliation")
            names |= spellings
            nodes[node["id"]] = {**deepcopy(node), "owner": "A", "work_package": node.get("work_package", packages[0]), "related_work_packages": packages}
            registered_owners[node["id"]] = "A"
        for edge in proposal["proposed_edges"]:
            triple = (edge["source"], edge["relation"], edge["target"])
            if edge["id"] in edges or edge["id"] in existing_edges or triple in triples:
                raise ValueError("edge duplicates an existing identity or relationship")
            if edge.get("evidence_status") != "needs-review" or edge.get("reviewed_at"):
                raise ValueError("edge cannot invent approval/date")
            if edge.get("work_package") not in {"A1", "A2", "A3", "A4", "A5"}:
                raise ValueError("edge requires an A work package")
            if edge["source"] not in registered_owners:
                raise ValueError("source owner is not registered")
            if registered_owners[edge["source"]] != "A":
                raise ValueError("A proposal cannot write a B-owned source relationship")
            if not edge.get("source_ids") or not edge.get("source_locator") or not edge.get("evidence_reference"):
                raise ValueError("edge needs traceable evidence")
            checks = [r for r in proposal["edge_reviews"] if r["edge_id"] == edge["id"]]
            if not set(edge["source_ids"]) <= {r["source_id"] for r in checks if r.get("locator") and r.get("finding_zh")}:
                raise ValueError("edge lacks per-source review")
            item = deepcopy(edge)
            item["scope_limits"] = list(dict.fromkeys(limit for r in checks for limit in r.get("limitations", [])))
            if not item["scope_limits"]:
                raise ValueError("candidate needs explicit evidence limits")
            edges[edge["id"]] = item
            triples.add(triple)
        reviews.extend(deepcopy(proposal["edge_reviews"]))
        deferred.extend(deepcopy(proposal.get("deferred_items", [])))
    endpoints = {e[k] for e in edges.values() for k in ("source", "target")}
    if endpoints - (set(base_nodes) | set(nodes)):
        raise ValueError("candidate has missing endpoints")
    if set(nodes) - endpoints:
        raise ValueError("candidate contains isolated new nodes")
    for record in [*nodes.values(), *edges.values()]:
        if set(record["source_ids"]) - set(sources):
            raise ValueError("candidate source is missing from review inputs")
    return {
        "candidate_id": "kg-topic-a-enrichment-20261201", "review_status": "needs-review", "reviewer": None,
        "baseline_sha256": baseline_hash, "baseline_scope": "Pinned Git snapshot; reconcile live export before any import",
        "purpose": "A1–A5 source-backed candidate graphs; product-license snapshots remain a separate pending review",
        "not_importable_reason": "Source checking is not clinical approval; no approved writer patch or DB changes",
        "sources": sorted(sources.values(), key=lambda n: n["id"]),
        "existing_node_ids": sorted(endpoints & set(base_nodes)),
        "proposed_nodes": sorted(nodes.values(), key=lambda n: n["id"]),
        "proposed_edges": sorted(edges.values(), key=lambda n: n["id"]),
        "edge_reviews": reviews, "deferred_items": deferred,
        "ownership": {"owner": "A", "cross_owner_targets": sorted(i for i in endpoints if owners.get(i) == "B"),
                      "existing_node_edits": [], "b_candidate_edits": []},
    }


def document(candidate, baseline, ownership, report):
    nodes = {n["id"]: n for n in [*baseline["nodes"], *candidate["proposed_nodes"]]}
    lines = ["# A 圖資料補齊與分工進度", "",
        "本批為待審核資料，不是正式圖譜匯入或 AI 品質驗收。A 區五個工作包已分配，這次先補直接有原文支持的關係。", "",
        f"本批新增 **{len(candidate['proposed_nodes'])} 個節點、{len(candidate['proposed_edges'])} 條候選關係**；引用 {len(candidate['sources'])} 個來源 ID，對應 {report['distinct_source_pages']} 個不同頁面。",
        "原始主資料與 B 區節點不修改；共用節點透過 ID 引用。來源限制隨 scope_limits 保存到候選邊 attributes，不只寫在說明文件。", "",
        "## 工作包", "", "| 工作包 | 本批候選關係 | 狀態與剩餘工作 |", "|---|---:|---|"]
    remaining = {
        "A1": "已補痘痘表現、出油與毛孔外觀照護；毛孔改善療效及嚴重度分級仍留缺口。",
        "A2": "已補痘印、凹凸痘疤、肝斑外觀與光防護；其他色斑分類及治療證據仍待補。",
        "A3": "已補曬傷與老化外觀照護，另有直接成因段落支持過量日曬 UV 與曬傷；不把一般老化等同光老化。",
        "A4": "已補視黃醇適用性／孕期提醒與外用水楊酸接觸／使用範圍限制；更新功效疑義仍保留。",
        "A5": "已補外用 Tretinoin／Adapalene 個別使用注意；4 筆藥證已取得官方匯出快照，逐欄差異與更新提案另存，未批准正式匯入。",
    }
    for key in ("A1", "A2", "A3", "A4", "A5"):
        lines.append(f"| {key} {ownership['groups'][key]['title']} | {report['candidate_edges_by_package'][key]} | {remaining[key]} |")
    lines += ["", "## 分主題候選關係圖", "", "各圖只畫候選關係；所有線都待審核。共用節點以同一 ID 引用，仍由原負責人維護。"]
    for package in ("A1", "A2", "A3", "A4", "A5"):
        package_edges = [e for e in candidate["proposed_edges"] if e["work_package"] == package]
        ids = sorted({e[k] for e in package_edges for k in ("source", "target")})
        aliases = {node_id: f"n{i}" for i, node_id in enumerate(ids)}
        lines += ["", f"### {package} {ownership['groups'][package]['title']}", "", "```mermaid", "flowchart LR"]
        for node_id in ids:
            name = nodes[node_id]["name"].replace('"', "＂")
            lines.append(f'  {aliases[node_id]}["{name}"]')
        for edge in package_edges:
            lines.append(f'  {aliases[edge["source"]]} -->|"{edge["label"]}"| {aliases[edge["target"]]}')
        lines.append("```")
    lines += ["", "## 新增關係與證據", "", "| 工作包 | 起點 | 關係 | 終點 | 來源 ID |", "|---|---|---|---|---|"]
    for edge in candidate["proposed_edges"]:
        lines.append(f'| {edge["work_package"]} | {nodes[edge["source"]]["name"]} | `{edge["relation"]}` | {nodes[edge["target"]]["name"]} | {", ".join(edge["source_ids"])} |')
    lines += ["", "## 來源與範圍", ""]
    for source in candidate["sources"]:
        lines.append(f'- `{source["id"]}`：[來源頁面]({source["url"]})，{source["title"]}。')
    lines += ["", "痘後色素防曬來源以中至較深膚色為主，並談到可見光；不把 UV 節點當成完整光防護，也未把防曬證據改造成日曬致病因果。痘印與凹凸痘疤保持區別。", "",
        "新增外觀節點不作自動診斷；老化保濕不代表逆齡；retinoids／tretinoin 的作用不能直接套給 retinol。每條關係的適用限制均保存在 scope_limits。", "",
        "## 尚待補件", ""]
    for item in candidate["deferred_items"]:
        title = item.get("topic") or item.get("item") or "待補項目"
        lines.append(f"- **{title}**：{item.get('reason', '請見原始提案限制。')}")
    lines += ["",
        "## 交付與後續", "",
        "- 分工契約：`data/knowledge_audits/topic_ownership_2026-12-01.json`，30 主題各分配一次，65 個既有節點各有一個維護者。",
        "- 可審查候選：`data/knowledge_audits/topic_a_enrichment_candidate_2026-12-01.json`。",
        "- Canonical JSON：`data/knowledge_graph/v2/candidates/kg-topic-a-enrichment-20261201.json`，nodes／edges／sources 與現有 schema 相容。",
        "- A5 補件：`data/knowledge_audits/topic_a_drug_handoff_2026-12-01.json`。",
        "- A5 官方快照逐筆查核：`data/knowledge_audits/topic_a_license_records_2026-12-01.json`；舊交接表保留歷史狀態，以新報告核對本次資料。",
        "- 整合檢查：`data/knowledge_audits/topic_a_integration_2026-12-01.json`。",
        "- 重建入口：`python3 cosmetic-agent/scripts/build_topic_a_candidate.py --write`；只在來源或分工輸入變動時執行。",
        "", "下一批依上方補件清單核實其他色斑、藥品許可與成分證據；B 區維持已交付的分工。未通過來源核實或審核的項目保留缺口，不直接併入主資料。GPU／模型請求及正式 DB 寫入均為 0。", ""]
    return "\n".join(lines)


def build():
    baseline, baseline_hash = read(BASELINE)
    ownership, ownership_hash = read(OWNERSHIP)
    for reserved in ownership["reserved_candidate_nodes"]:
        path = (ROOT / reserved["source_path"]).resolve()
        if not path.is_relative_to(AUDITS.resolve()):
            raise ValueError("reserved candidate path is outside audits")
        other, digest = read(path)
        record = next((n for n in other["proposed_nodes"] if n["id"] == reserved["id"]), None)
        if digest != reserved["source_sha256"] or record is None or any(record.get(k, []) != reserved[k] for k in ("name", "aliases")):
            raise ValueError("reserved B candidate changed; reconcile assignments first")
    inputs = [read(p) for p in PROPOSALS]
    candidate = assemble(baseline, baseline_hash, ownership, [d for d, _ in inputs])
    candidate["input_provenance"] = {"ownership_sha256": ownership_hash,
        "proposals": [{"path": str(p.relative_to(ROOT)), "sha256": h} for p, (_, h) in zip(PROPOSALS, inputs)]}
    encoded = json.dumps(candidate, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    candidate_hash = hashlib.sha256(encoded.encode()).hexdigest()
    catalog, _ = reconciled_source_catalog(baseline, baseline_hash)
    normalized = normalize_candidate(candidate, candidate_hash, str(CANDIDATE.relative_to(ROOT)), baseline, baseline_hash, catalog)
    report = {"status": "passed", "scope": "ownership-and-source-coverage-not-clinical-approval", "baseline_sha256": baseline_hash,
        "candidate_sha256": candidate_hash, "new_nodes": len(candidate["proposed_nodes"]), "new_edges": len(candidate["proposed_edges"]),
        "context_nodes": len(candidate["existing_node_ids"]), "source_ids": len(candidate["sources"]),
        "distinct_source_pages": len({s["url"].rstrip("/") for s in candidate["sources"]}),
        "candidate_edges_by_package": {key: sum(e["work_package"] == key for e in candidate["proposed_edges"]) for key in ("A1", "A2", "A3", "A4", "A5")},
        "cross_owner_targets": candidate["ownership"]["cross_owner_targets"], "existing_node_edits": 0,
        "node_id_collisions": 0, "duplicate_relationships": 0, "missing_source_reviews": 0,
        "model_requests": 0, "database_writes": 0, "clinical_approval": False}
    return candidate, normalized, report, document(candidate, baseline, ownership, report)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    signal.signal(signal.SIGALRM, lambda *_: (_ for _ in ()).throw(TimeoutError("topic build exceeded 10 seconds")))
    signal.alarm(10)
    candidate, normalized, report, markdown = build()
    if args.write:
        for path, value in ((CANDIDATE, candidate), (NORMALIZED, normalized), (REPORT, report)):
            path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
        DOCUMENT.write_text(markdown, encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False))


if __name__ == "__main__":
    main()
