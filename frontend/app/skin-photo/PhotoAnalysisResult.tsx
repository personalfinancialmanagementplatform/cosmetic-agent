"use client";

import { photoSubregion } from "@/lib/photo-regions";
import Link from "next/link";
import { useState, type MutableRefObject, type ReactNode } from "react";
import { useRouter } from "next/navigation";
import { getCurrentAuthIdentity } from "@/lib/auth-client";
import { encodePhotoDraft, photoDraftKey, photoRecordRows } from "@/lib/skin-photo-draft";
import { groupFindings, uniqueStatements } from "./reportSummary";
import styles from "./PhotoAnalysisResult.module.css";
import type { Twin } from "@/components/skin-photo/msl/types";

export type Report = {
  status: string;
  input_source?: string;
  inference_seconds?: number;
  twin?: Twin;
  observation?: {
    image_scope: string;
    observations: Array<{ tag: string; region: string; subregion?: string; evidence: string }>;
    limitations: string[];
    follow_up_question: string;
  };
  detector?: {
    release: string;
    threshold: number;
    candidate_count: number;
    candidates: Array<{ box_percent: [number, number, number, number]; confidence: number }>;
    requires_user_confirmation: boolean;
    label: string;
  };
  ai_summary?: {
    provider: string;
    model: string;
    headline: string;
    summary: string;
    highlights: string[];
    next_step: string;
    disclaimer: string;
  };
};

type Props = {
  report: Report;
  preview: string;
  isExample: boolean;
  recordAction: ReactNode;
  onRetake: () => void;
  onReselect: () => void;
};

const tags: Record<string, string> = {
  acne_like_bumps: "痘痘樣突起", redness: "泛紅", dark_marks: "深色痕跡", flaking: "脫屑",
};
const regions: Record<string, string> = {
  forehead: "額頭", cheek: "臉頰", nose: "鼻子", chin: "下巴", eye_area: "眼周", unknown: "部位待確認",
};

/** Shorten summary copy; full observation evidence is listed by region below. */
function excerpt(value: string | undefined, length = 100): string {
  const text = (value || "").trim();
  if (text.length <= length) return text;
  const sentence = text.slice(0, length).match(/^.*[。！？；]/)?.[0];
  return sentence && sentence.length >= Math.floor(length / 2) ? sentence : `${text.slice(0, length)}…`;
}

function firstSentence(value: string): string {
  const end = value.search(/[。！？]/);
  return end < 0 ? value : value.slice(0, end + 1);
}

type DetectorCandidate = NonNullable<Report["detector"]>["candidates"][number];
type PositionCandidate = { sequence: number; box: [number, number, number, number] };

/** Discard unusable geometry; presentation never invents or expands a candidate. */
function candidatePositions(candidates: DetectorCandidate[]): PositionCandidate[] {
  return candidates.slice(0, 20).flatMap((candidate, index) => {
    const box = candidate?.box_percent;
    if (!Array.isArray(box) || box.length !== 4 || !box.every(value => typeof value === "number" && Number.isFinite(value))) return [];
    const [x1, y1, x2, y2] = box.map(value => Math.max(0, Math.min(100, value)));
    if (x2 <= x1 || y2 <= y1) return [];
    return [{ sequence: index + 1, box: [x1, y1, x2, y2] as [number, number, number, number] }];
  });
}

export function PhotoRecordLink({ report, isExample, transferring }: Pick<Props, "report" | "isExample"> & { transferring: MutableRefObject<boolean> }) {
  const router = useRouter();
  const [transferError, setTransferError] = useState("");
  const canTransfer = !isExample && photoRecordRows(report).length > 0;
  async function openRecord() {
    if (transferring.current) return;
    transferring.current = true;
    setTransferError("");
    try {
      const identity = await getCurrentAuthIdentity();
      if (!identity?.userId) throw Error("請先登入，再帶入照片結果。");
      const id = window.crypto.randomUUID();
      window.sessionStorage.setItem(photoDraftKey(id), encodePhotoDraft(report, identity.userId, Date.now()));
      router.push(`/skin-record?photo_draft=${id}`);
    } catch { setTransferError("無法帶入結果，請確認已登入且允許分頁儲存後重試。"); }
    finally { transferring.current = false; }
  }
  return <>
    {canTransfer ? <button type="button" className={styles.diary} onClick={() => void openRecord()}>填寫膚況紀錄 <span aria-hidden="true">→</span></button>
      : <Link className={styles.diary} href="/skin-record">填寫膚況紀錄 <span aria-hidden="true">→</span></Link>}
    {transferError && <p role="alert">{transferError}</p>}
  </>;
}

export function PhotoAnalysisResult({ report, preview, isExample, recordAction, onRetake, onReselect }: Props) {
  const invalid = report.status === "invalid_model_output";
  const nonSkin = report.observation?.image_scope === "non_skin";
  const groups = groupFindings(report.observation?.observations || []);
  const limitations = uniqueStatements(report.observation?.limitations || []);
  const positions = candidatePositions(report.detector?.candidates || []);
  const hasPositions = !invalid && !nonSkin && report.observation?.image_scope !== "uncertain" && positions.length > 0;
  const hasFindings = !invalid && !nonSkin && groups.length > 0;
  const summary = hasFindings ? report.ai_summary : undefined;
  const headline = invalid ? "這次分析未完成"
    : nonSkin ? "請改用清楚的膚況照片"
      : !hasFindings ? hasPositions ? "定位結果待你確認" : "尚無可確認的特徵"
        : summary?.headline || "照片觀察摘要";
  const nextStep = summary?.next_step?.trim();
  const evidenceRegions = [...new Set(groups.flatMap(group => group.regions))];
  const hasEvidence = hasFindings || limitations.length > 0 || Boolean(summary);

  return <div className={styles.result} aria-label="本次照片觀察結果">
    <div className={styles.intro}>
      <div className={styles.portrait}><img src={preview} alt={isExample ? "本次分析的範例照片" : "本次分析照片"} /></div>
      <div className={styles.introText}>
        <span className={styles.source}>{isExample ? "範例照片" : "本次照片"}</span>
        <h3>{excerpt(headline, 56)}</h3>
        {hasFindings && <p>本次照片有 {groups.length} 類觀察特徵</p>}
        {invalid && <p>回傳內容未通過檢查，這次結果不予採用。</p>}
        {nonSkin && <p>照片中沒有可供觀察的皮膚區域。</p>}
        {!invalid && !nonSkin && !hasFindings && <p>{hasPositions ? "文字觀察尚無可確認的特徵，定位標記仍需逐處確認。" : "目前沒有可確認的候選特徵，尚不能判定皮膚狀態。"}</p>}
      </div>
    </div>

    {summary?.summary && <p className={styles.lead}>{excerpt(summary.summary, 92)}</p>}

    {hasFindings && <section className={styles.findings} aria-label="觀察特徵與部位">
      <div className={styles.sectionLabel}><h4>觀察特徵</h4><span>涉及部位</span></div>
      <dl>{groups.map(group => <div key={group.tag}>
        <dt>{tags[group.tag] || "其他觀察特徵"}</dt>
        <dd>{group.regions.map(region => {
          const labels = Array.from(new Set(group.findings.filter(finding => finding.region === region)
            .map(finding => photoSubregion(region, finding.subregion)?.label || regions[region] || "未定位")));
          return labels.map(label => <span key={`${region}:${label}`} className={styles.regionTag}>{label}</span>);
        })}</dd>
      </div>)}</dl>
    </section>}

    {hasPositions && <details className={styles.positions}>
      <summary><span>定位輔助：{positions.length} 處待確認</span><span className={styles.positionToggle}>查看標記位置</span></summary>
      <div className={styles.positionContent}>
        <p>標記為模型候選位置，需逐處人工確認，不代表痘痘數量或診斷。</p>
        <div className={styles.positionPhoto} aria-label="完整照片與候選位置標記">
          <img src={preview} alt={isExample ? "範例照片，圖上序號為待確認候選位置" : "本次完整照片，圖上序號為待確認候選位置"} />
          {positions.map(({ sequence, box: [x1, y1, x2, y2] }) => <span key={sequence} className={styles.positionBox}
            style={{ left: `${x1}%`, top: `${y1}%`, width: `${x2 - x1}%`, height: `${y2 - y1}%` }}
            aria-label={`候選位置 ${sequence}，待人工確認`}>
            <b style={{ ...(y1 < 4 ? { top: 0, transform: "none" } : {}), ...(x1 > 95 ? { left: "auto", right: -1.5 } : {}) }}>{sequence}</b>
          </span>)}
        </div>
      </div>
    </details>}

    {nextStep && <section className={styles.nextStep} aria-label="建議下一步">
      <h4>建議下一步</h4><p>{firstSentence(nextStep)}</p>
    </section>}
    {hasEvidence && <section className={styles.evidence} aria-label="分區觀察依據">
      <h4 className={styles.evidenceTitle}>分區觀察依據</h4>
      <div className={styles.evidenceBody}>
        {hasFindings && evidenceRegions.map(region => <section className={styles.regionEvidence} key={region}>
          <h4>{regions[region] || "未定位"}</h4>
          <ul>{groups.flatMap(group => group.findings.filter(finding => finding.region === region).map((finding, index) => {
            const subregion = photoSubregion(region, finding.subregion)?.label;
            return <li key={`${group.tag}:${index}`}>
              <strong>{tags[group.tag] || "其他觀察特徵"}{subregion && subregion !== regions[region] ? ` · ${subregion}` : ""}</strong>
              <p>{finding.evidence}</p>
            </li>;
          }))}</ul>
        </section>)}
        {limitations.length > 0 && <section className={styles.regionEvidence}>
          <h4>判讀限制</h4><ul>{limitations.map((item, index) => <li key={index}>{item}</li>)}</ul>
        </section>}
        {summary && <details className={styles.summaryOriginal}>
          <summary>摘要原文</summary>
          <p>{summary.headline}</p><p>{summary.summary}</p>
          {summary.highlights.length > 0 && <ul>{summary.highlights.map((item, index) => <li key={index}>{item}</li>)}</ul>}
          {summary.next_step && <p>{summary.next_step}</p>}
          {summary.disclaimer && <p>{summary.disclaimer}</p>}
        </details>}
      </div>
    </section>}

    <p className={styles.disclaimer}>影像觀察不代表醫療診斷</p>
    <div className={styles.actions}>
      <button type="button" onClick={onRetake}>重新拍攝</button>
      <button type="button" onClick={onReselect}>更換照片</button>
    </div>
    {recordAction}
  </div>;
}
