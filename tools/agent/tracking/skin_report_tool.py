"""
Skin Report Tool — 膚況數據統計與文字報表渲染工具（無分數版）
檔案路徑：tools/agent/tracking/report_tool.py
"""
from __future__ import annotations

from collections import Counter
from datetime import date as Date
from typing import List, Dict, Any, Optional

from schemas.tracking_schema import (
    ISSUE_LABELS,
    ZONE_LABELS,
    Issue,
    SkinReport,
    Zone,
    ZoneStats,
)

TREND_LABELS = {
    "improving": "改善中 ↓",
    "stable": "持平 →",
    "worsening": "惡化中 ↑",
}

SYSTEM_PROMPT = """你是一位專業的皮膚護理顧問。請根據以下使用者的膚況統計數據，生成一段簡短且具體的總結與保養建議。

【膚況統計數據】
{zones_summary}
最需要注意部位：{worst_label}

【輸出要求】
1. 必須使用台灣繁體中文。
2. 語氣溫和專業。
3. 輸出格式必須嚴格遵守：💡 AI 總結建議：[改善或重點部位建議]；[需要注意或惡化部位建議]。
4. 字數控制在 60 字以內，直接輸出總結內容，不要包含多餘的前言或解釋。
"""


def generate_taide_summary(llm_client: Any, report: SkinReport) -> str:
    """使用傳入的 TAIDE llm_client 根據分析結果生成簡短總結建議"""
    # 整理各區域的數據供 Prompt 使用
    zone_details = []
    for z in report.zones:
        if z.record_count > 0:
            z_label = ZONE_LABELS.get(z.zone, str(z.zone))
            i_label = ISSUE_LABELS.get(z.top_issue, "狀況") if z.top_issue else "狀況"
            t_label = TREND_LABELS.get(z.trend, "觀察中")
            products_str = "、".join(z.products) if z.products else "無"
            zone_details.append(
                f"- {z_label}：主要問題為{i_label}，趨勢為{t_label}，搭配保養品：{products_str}"
            )

    zones_summary = "\n".join(zone_details)
    worst_label = ZONE_LABELS.get(report.worst_zone, "無") if report.worst_zone else "無"

    prompt = SYSTEM_PROMPT.format(
        zones_summary=zones_summary,
        worst_label=worst_label,
    )

    try:
        # 透過 llm_client 呼叫 TAIDE
        raw_res = llm_client.chat([{"role": "user", "content": prompt}])
        return raw_res.strip()
    except Exception as e:
        # LLM 生成異常時的預設備援 (Fallback)
        return "💡 AI 總結建議：請持續觀察膚況變化，重點部位建議加強局部護理與基礎保濕。"


def build_report(
    user_id: str,
    records: List[Dict[str, Any]],
    date_from: Date,
    date_to: Date,
    consecutive_days: int,
    llm_client: Optional[Any] = None,
) -> SkinReport:
    """
    根據歷史紀錄列表計算各區域的統計指標與趨勢，並生成 SkinReport 物件。
    （此版本不再計算與呈現分數）
    """
    zones: List[ZoneStats] = []

    for zone in Zone:
        # 篩選屬於該區域的紀錄
        recs = [r for r in records if r.get("zone") == zone.value]

        if not recs:
            zones.append(ZoneStats(zone=zone))
            continue

        # 1. 嚴重度統計（僅保留最高嚴重度供邏輯判斷，報告文字不顯示）
        sevs = [r["severity"] for r in recs if r.get("severity") is not None]
        avg_sev = round(sum(sevs) / len(sevs), 2) if sevs else None
        max_sev = max(sevs) if sevs else None

        # 2. 主要問題統計 (出現最多次的 Issue)
        issues = [r["issue"] for r in recs if r.get("issue")]
        top_issue = Issue(Counter(issues).most_common(1)[0][0]) if issues else None

        # 3. 動態趨勢判斷
        trend = _calculate_trend(recs)

        # 4. 保養品彙整 (去重並排序)
        products = sorted({p for r in recs for p in r.get("products", []) if p})

        zones.append(
            ZoneStats(
                zone=zone,
                record_count=len(recs),
                top_issue=top_issue,
                avg_severity=avg_sev,
                max_severity=max_sev,
                trend=trend,
                products=products,
            )
        )

    # 計算最需要注意的區域 (依嚴重度較高者判斷)
    scored_zones = [z for z in zones if z.avg_severity is not None]
    worst_zone = max(scored_zones, key=lambda z: z.avg_severity).zone if scored_zones else None

    # 建立 SkinReport 物件
    report = SkinReport(
        user_id=user_id,
        date_from=date_from,
        date_to=date_to,
        consecutive_days=consecutive_days,
        zones=zones,
        worst_zone=worst_zone,
    )

    # 若傳入 llm_client 則呼叫 TAIDE 生成總結文字並賦值
    if llm_client is not None:
        report.summary_text = generate_taide_summary(llm_client, report)

    return report


def render_report_text(report: SkinReport) -> str:
    """
    將 SkinReport 結構化資料格式化為繁體中文報表（不顯示任何分數）。
    """
    lines = [
        f"📋 膚況分析表（{report.date_from} ~ {report.date_to}，連續 {report.consecutive_days} 天）",
        "",
    ]

    # 分區成果顯示
    for z in report.zones:
        label = ZONE_LABELS.get(z.zone, str(z.zone))
        if z.record_count == 0:
            lines.append(f"◻️ {label}：這段期間沒有紀錄")
            continue

        issue_str = ISSUE_LABELS.get(z.top_issue, "膚況問題") if z.top_issue else "問題"
        trend_str = TREND_LABELS.get(z.trend, "觀察中")

        # 僅顯示：主要問題與變動趨勢（不帶任何數字分數）
        lines.append(f"🔸 {label}：{issue_str}為主，{trend_str}")

        if z.products:
            lines.append(f"  搭配保養品：{'、'.join(z.products)}")

    # 最需注意區域與 LLM 總結
    if report.worst_zone:
        lines.append("")
        lines.append(f"⚠️ 最需要注意：{ZONE_LABELS.get(report.worst_zone, str(report.worst_zone))}")

    if report.summary_text:
        lines.append("")
        lines.append(report.summary_text)

    lines.append("")
    lines.append("（本分析僅為紀錄趨勢整理，非醫療診斷；狀況持續或惡化建議諮詢皮膚科醫師）")

    return "\n".join(lines)


def _calculate_trend(recs: List[Dict[str, Any]]) -> str:
    """計算特定區域首末日的嚴重度變動趨勢"""
    valid_recs = [r for r in recs if r.get("severity") is not None and r.get("date")]
    if not valid_recs:
        return "stable"

    by_date = sorted(valid_recs, key=lambda r: r["date"])
    first_date, last_date = by_date[0]["date"], by_date[-1]["date"]

    if first_date == last_date:
        return "stable"

    first_sevs = [r["severity"] for r in valid_recs if r["date"] == first_date]
    last_sevs = [r["severity"] for r in valid_recs if r["date"] == last_date]

    first_avg = sum(first_sevs) / len(first_sevs)
    last_avg = sum(last_sevs) / len(last_sevs)

    if last_avg < first_avg - 0.5:
        return "improving"
    elif last_avg > first_avg + 0.5:
        return "worsening"
    else:
        return "stable"