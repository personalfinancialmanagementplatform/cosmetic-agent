#!/usr/bin/env python3
"""Package the checked A-topic candidate for offline reading; no model or DB IO."""
from __future__ import annotations

import argparse
import hashlib
from html import escape
import json
from pathlib import Path
import signal
import zipfile

import build_topic_a_candidate as builder

OUTPUT = builder.ROOT.parent / "output/knowledge-graph-2026-12-01"
LICENSE_REVIEW = builder.AUDITS / "topic_a_license_records_2026-12-01.json"
REVIEW_PLAN = builder.AUDITS / "topic_a_review_plan_2026-12-01.json"


def license_html(report):
    rows = []
    for record in report["records"]:
        fields = record["fields"]
        values = [fields[key] for key in ("license_number", "name", "active_ingredient_text", "expiry_date", "record_updated_at")]
        rows.append('<tr>' + ''.join(f'<td>{escape(value)}</td>' for value in values) + '</tr>')
    return ('<section><h2>A5 · 官方藥證快照逐筆查核</h2>'
            f'<p>查核日：{escape(report["checked_at"])}。4 個完整字號在官方匯出檔中各唯一對應；'
            '這是匯出快照，不是即時有效或仍販售的保證。註銷欄空白不等於自動批准。</p>'
            '<div class="scroll"><table class="licenses"><thead><tr><th>許可證字號</th><th>品名</th>'
            '<th>原文主成分</th><th>原文有效日期</th><th>原文異動日期</th></tr></thead><tbody>'
            + ''.join(rows) + '</tbody></table></div>'
            f'<p><a href="{escape(report["source_url"], quote=True)}">TFDA 官方匯出來源（ZIP）</a> · '
            '差異與待審更新欄位見壓縮包的 topic_a_license_records_2026-12-01.json。</p></section>')


def batches_html(plan):
    rows = []
    for batch in plan["batches"]:
        values = [batch["work_package"], len(batch["new_node_ids"]), len(batch["edge_ids"]),
                  len(batch["existing_baseline_reference_ids"]) + len(batch["previous_batch_reference_ids"]),
                  len(batch["source_ids"])]
        rows.append('<tr>' + ''.join(f'<td>{escape(str(value))}</td>' for value in values) + '</tr>')
    return ('<section><h2>小批審查順序</h2><p>各批先審核來源及適用限制，再核對正式資料版本。'
            '既有節點與前批節點只引用，不重建。本表是待審計畫，未執行正式匯入。</p>'
            '<div class="scroll"><table><thead><tr><th>工作包</th><th>本批新節點</th><th>關聯</th>'
            '<th>引用節點</th><th>來源</th></tr></thead><tbody>' + ''.join(rows) + '</tbody></table></div></section>')


def review_html(candidate, normalized, ownership, license_review, review_plan):
    nodes = {n["id"]: n for n in normalized["nodes"]}
    sources = {s["id"]: s for s in candidate["sources"]}
    e = escape
    sections = []
    for package in ("A1", "A2", "A3", "A4", "A5"):
        rows = []
        for edge in candidate["proposed_edges"]:
            if edge["work_package"] != package:
                continue
            links = " · ".join(
                f'<a href="{e(sources[s]["url"], quote=True)}" rel="noopener noreferrer">{e(sources[s]["title"])}</a>'
                for s in edge["source_ids"])
            limits = "".join(f'<li>{e(limit)}</li>' for limit in edge["scope_limits"])
            rows.append(f'<tr data-edge-id="{e(edge["id"], quote=True)}">'
                        f'<th scope="row">{e(nodes[edge["source"]]["name"])}</th>'
                        f'<td>→ {e(edge["label"])} →</td><td>{e(nodes[edge["target"]]["name"])}</td>'
                        f'<td><details><summary>來源與適用限制</summary><p>{links}</p>'
                        f'<p>定位：{e(edge["source_locator"])}</p><p>{e(edge["evidence_reference"])}</p>'
                        f'<ul>{limits}</ul></details></td></tr>')
        content = ('<div class="scroll"><table><thead><tr><th>中心</th><th>關聯方向</th><th>相鄰節點</th><th>證據</th>'
                   '</tr></thead><tbody>' + ''.join(rows) + '</tbody></table></div>') if rows else (
                       '<p>此工作包尚無候選關聯。</p>')
        sections.append(f'<section id="{package}"><h2>{package} · {e(ownership["groups"][package]["title"])}'
                        f' <small>{len(rows)} 條關聯</small></h2>{content}</section>')
    pending = ''.join(f'<li><strong>{e(item.get("topic") or item.get("item") or "待補項目")}</strong>：'
                      f'{e(item.get("reason", "請見提案。"))}</li>' for item in candidate['deferred_items'])
    return '''<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>A 圖譜資料審查包</title><style>
*{box-sizing:border-box}body{margin:0;background:#f4f6f3;color:#20352f;font:16px/1.7 system-ui,sans-serif}
main{max-width:1180px;margin:auto;padding:32px 20px}h1{font-size:clamp(28px,5vw,42px);line-height:1.3}
section{background:white;border:1px solid #d7e1d9;border-radius:14px;padding:22px;margin:24px 0}
.badge{display:inline-block;padding:6px 12px;border-radius:8px;background:#fff0be;color:#614b00}
small{font-weight:400;font-size:16px}.scroll{overflow-x:auto}table{border-collapse:collapse;width:100%;min-width:760px}
td,th{text-align:left;vertical-align:top;padding:14px 10px;border-bottom:1px solid #dfe7e0}thead{background:#edf3ed}
td:nth-child(2){min-width:160px}td:last-child{width:38%}details p,details ul{font-size:14px;overflow-wrap:anywhere}
.licenses td{overflow-wrap:anywhere}.licenses td:last-child{width:auto}
summary{cursor:pointer;color:#16614a}a{color:#16614a}nav{display:flex;flex-wrap:wrap;gap:16px}
@media print{body{background:white}section{break-inside:auto}.scroll{overflow:visible}table{min-width:0}summary{display:none}details>*{display:block}}
</style></head><body><main><p class="badge">候選資料・尚未審核發布</p><h1>A 圖譜資料審查包</h1>
<p>先選主題，再沿「中心 → 關係 → 相鄰節點」閱讀；展開來源可查看適用限制。反向關係只表示相關，不是診斷。</p>
''' + f'<p><strong>{len(candidate["proposed_nodes"])} 個新增候選節點 · {len(candidate["proposed_edges"])} 條關聯</strong>' \
        '<br>資料核對日：2026-12-01。無 JavaScript、模型請求或背景下載；只有主動點來源連結時才開外部網站。</p>' \
        '<nav aria-label="主題">' + ''.join(f'<a href="#{p}">{p} {e(ownership["groups"][p]["title"])}</a>' for p in ('A1','A2','A3','A4','A5')) \
        + '</nav>' + ''.join(sections) + license_html(license_review) + batches_html(review_plan) + '<section><h2>尚待補件</h2><ul>' + pending \
        + '</ul></section><footer>來源查證不等於臨床審核。B 區與正式資料庫未修改；完整欄位規格與顯示值請見壓縮包內 KNOWLEDGE_GRAPH_SCHEMA.md 及 display_catalog.json。</footer></main></body></html>'


def package():
    candidate, normalized, report, markdown = builder.build()
    for path, expected in ((builder.CANDIDATE, candidate), (builder.NORMALIZED, normalized), (builder.REPORT, report)):
        if builder.read(path)[0] != expected:
            raise ValueError("stale generated artifact; rebuild A candidate before packaging")
    if builder.DOCUMENT.read_text() != markdown:
        raise ValueError("stale generated review document")
    validation, _ = builder.read(builder.AUDITS / "schema_validation_2026-12-01.json")
    entry = next((r for r in validation["normalized_graphs"] if r["path"] == str(builder.NORMALIZED.relative_to(builder.ROOT.parent))), {})
    if validation["status"] != "passed" or entry.get("sha256") != builder.read(builder.NORMALIZED)[1]:
        raise ValueError("schema validation is missing or stale for this candidate")
    ownership, _ = builder.read(builder.OWNERSHIP)
    license_review, _ = builder.read(LICENSE_REVIEW)
    review_plan, _ = builder.read(REVIEW_PLAN)
    if (license_review["baseline_sha256"] != candidate["baseline_sha256"]
            or license_review["review_status"] != "needs-review" or license_review["clinical_approval"]
            or len(license_review["records"]) != 4
            or review_plan["candidate_sha256"] != report["candidate_sha256"]
            or review_plan["baseline_sha256"] != candidate["baseline_sha256"]):
        raise ValueError("license snapshot or batch plan is stale or outside pending review scope")
    html = review_html(candidate, normalized, ownership, license_review, review_plan)
    paths = [builder.CANDIDATE, builder.NORMALIZED, builder.REPORT, builder.DOCUMENT, builder.OWNERSHIP, *builder.PROPOSALS,
             builder.AUDITS / "topic_a_drug_handoff_2026-12-01.json", LICENSE_REVIEW, REVIEW_PLAN,
             builder.AUDITS / "schema_validation_2026-12-01.json",
             builder.ROOT / "docs/architecture/KNOWLEDGE_GRAPH_SCHEMA.md",
             builder.ROOT / "docs/architecture/TOPIC_A_IMPORT_READINESS_2026-12-01.md",
             builder.ROOT / "data/knowledge_graph/schema/knowledge_graph.schema.json",
             builder.ROOT / "data/knowledge_graph/schema/display_catalog.json"]
    files = {str(p.relative_to(builder.ROOT.parent)): p.read_bytes() for p in paths}
    files["START_HERE.html"] = html.encode()
    if sum(map(len, files.values())) > 5 * 1024 * 1024:
        raise ValueError("review package exceeds 5 MiB budget")
    manifest = {"candidate_sha256": report["candidate_sha256"], "publication_status": "candidate-only",
                "files": {name: hashlib.sha256(data).hexdigest() for name, data in files.items()}}
    files["MANIFEST.json"] = (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode()
    OUTPUT.mkdir(parents=True, exist_ok=True)
    archive = OUTPUT / "BLINK_A圖譜審查包_2026-12-01.zip"
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as bundle:
        for name, data in files.items():
            info = zipfile.ZipInfo(name, date_time=(2026, 12, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            bundle.writestr(info, data)
    (OUTPUT / "A圖譜審查表.html").write_text(html, encoding="utf-8")
    return {"archive": str(archive), "entries": len(files), "bytes": archive.stat().st_size}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", required=True, help="Write the fixed local review HTML and ZIP")
    parser.parse_args()
    signal.signal(signal.SIGALRM, lambda *_: (_ for _ in ()).throw(TimeoutError("packaging exceeded 10 seconds")))
    signal.alarm(10)
    print(json.dumps(package(), ensure_ascii=False))
