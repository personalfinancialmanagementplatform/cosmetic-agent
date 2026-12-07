"use client";

import { useMemo } from "react";
import { format } from "date-fns";
import { buildReportScores, MIN_DAYS } from "@/lib/skin-report-scoring";
import { reportPeriodDays } from "@/lib/skin-report-period";
import { SEVERITY_LABELS, severityWords, severityDescriptions } from "@/lib/skin-severity";
import type { SkinWellnessReportProps } from "./SkinWellnessReport";
import styles from "./ScoredSkinReport.module.css";

const degree = (score: number) => Number((score / 20).toFixed(1));

export function SkinReportAnalysis(props: SkinWellnessReportProps) {
  const end = format(props.range.to ?? props.range.from!, "yyyy-MM-dd");
  const periodDays = reportPeriodDays(props.range);
  const report = useMemo(
    () => buildReportScores(props.records, end, periodDays),
    [props.records, end, periodDays],
  );
  const trends = report.zones.flatMap((zone) =>
    zone.trends.map((trend) => ({ ...trend, zone: zone.name })),
  );
  const comparable = trends.filter((trend) => trend.delta !== null);
  const improved = [...comparable]
    .filter((t) => t.delta! < 0)
    .sort((a, b) => a.delta! - b.delta!)[0];
  const increased = [...comparable]
    .filter((t) => t.delta! > 0)
    .sort((a, b) => b.delta! - a.delta!)[0];
  const focus = [...trends]
    .filter((t) => t.current.length >= MIN_DAYS)
    .sort((a, b) => b.currentMean! - a.currentMean!)[0];
  const descriptions = severityDescriptions(focus?.issue ?? "");

  const comparisons = [improved, increased].filter((item): item is NonNullable<typeof item> => Boolean(item));

  return (
    <div className={`${styles.report} ${styles.analysis}`} aria-label="圖表下方分析摘要">

      <div className={styles.analysisGrid}>
        <section className={styles.reportSection} aria-label="觀察重點">
          <div className={styles.sectionTitleRow}><h3><span>01</span>觀察重點</h3>
        <details className={styles.gradeHelp} onKeyDown={event => {
          if (event.key === "Escape") { event.currentTarget.open = false; event.currentTarget.querySelector("summary")?.focus(); }
        }}>
          <summary>分級說明 ⓘ</summary>
          <div className={styles.gradePopover}>
            <div className={styles.gradePopoverHeading}><strong>1～5 級{focus ? ` · ${focus.label}` : ""}</strong><button type="button" aria-label="關閉分級說明" onClick={event => {
              const details = event.currentTarget.closest("details");
              if (details) { details.open = false; details.querySelector("summary")?.focus(); }
            }}>×</button></div>
            <dl className={styles.severityRows}>{SEVERITY_LABELS.map((label,index)=><div key={label}>
              <dt>{index + 1} {label}</dt><dd>{descriptions[index]}</dd>
            </div>)}</dl>
            <p className={styles.sectionNote}>沿用填寫時的程度；越高表示該問題越明顯，並非健康分數。</p>
          </div>
        </details>
          </div>
          {focus ? <dl className={styles.factList}>
            <div><dt>部位／問題</dt><dd><strong>{focus.zone} · {focus.label}</strong></dd></div>
            <div><dt>本期平均</dt><dd><strong>{degree(focus.currentMean!)} 級</strong><span className={styles.inlineNote}>{severityWords(degree(focus.currentMean!))}</span></dd></div>
            <div><dt>有效紀錄</dt><dd>{focus.current.length} 天<span className={styles.inlineNote}>同部位、同問題</span></dd></div>
          </dl> : <p className={styles.sectionNote}>相同部位、相同問題至少記錄 3 天後，才列出觀察重點。</p>}
        </section>
        <section className={styles.reportSection} aria-label="變化比較">
          <h3><span>02</span>變化比較</h3>
          {comparisons.length ? <table className={styles.comparisonTable}>
            <caption>前後各 {periodDays} 天 · 僅比較同部位、同問題</caption>
            <thead><tr><th scope="col">觀察項目</th><th scope="col">前期</th><th scope="col">本期</th><th scope="col">變化</th></tr></thead>
            <tbody>{comparisons.map(item => <tr key={`${item.zone}-${item.issue}`}>
              <th scope="row">{item.zone}<span>{item.label}</span></th>
              <td><strong>{degree(item.previousMean!)} 級</strong><small>{item.previous.length} 天紀錄</small></td>
              <td><strong>{degree(item.currentMean!)} 級</strong><small>{item.current.length} 天紀錄</small></td>
              <td>{item.delta! < 0 ? "下降" : "上升"}<strong>{Math.abs(degree(item.delta!))} 級</strong></td>
            </tr>)}</tbody>
          </table> : <p className={styles.sectionNote}>尚無足夠的前後期紀錄可比較；每期至少需 3 天有效分級。</p>}
        </section>
      <section className={`${styles.reportSection} ${styles.careSection}`} aria-label="個人保養建議">
        <h3><span>03</span>保養建議</h3>
        {props.analysis?.care_advice?.rows.length ? <>
          <dl className={styles.careRows}>{props.analysis.care_advice.rows.map(row => <div key={row.label}>
            <dt>{row.label}</dt><dd><p>{row.action}</p><small>依據：{row.basis}</small></dd>
          </div>)}</dl>
          <p className={styles.sectionNote}>{props.analysis.care_advice.note}</p>
          <div className={styles.careSources}>參考：{props.analysis.care_advice.sources.map(source => <a key={source.url} href={source.url} target="_blank" rel="noreferrer">{source.title}</a>)}</div>
        </> : <p className={styles.sectionNote}>{props.analysisLoading ? "正在核對膚況與個人設定…" : props.analysis?.care_advice?.note || "個人資料尚未完成核對，暫不提供成分或飲食建議。"}</p>}
      </section>
      </div>
      <footer className={styles.footnote}>
        本報告僅供參考，AI 判斷可能有誤，不能取代專業醫療診斷。
      </footer>
    </div>
  );
}
