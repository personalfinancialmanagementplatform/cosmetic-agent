"use client";

import Link from "next/link";
import { CompactSkinReport } from "./CompactSkinReport";
import compactStyles from "./CompactSkinReport.module.css";
import { useId, useMemo, useState } from "react";
import { format, parseISO } from "date-fns";
import type { DateRange } from "react-day-picker";
import type { SkinRecommendationsResponse, SkinTrackingRecord } from "@/types/skin-tracking";
import { buildWellness, calendarDay, degree } from "@/lib/skin-wellness";
import "./SkinWellnessReport.css";

export interface WeeklyAnalysis {
  status: "ai" | "fallback" | "insufficient";
  generated_at: string;
  summary: { headline: string; detail: string };
  observations: Array<{ title: string; evidence: string; interpretation: string; limitation: string }>;
  actions: Array<{ title: string; basis: string; steps: string[]; timing: string; monitor: string }>;
  routine: { morning: string[]; evening: string[] };
  ingredients: Array<{ name: string; texture: string; area: string; reason: string }>;
  lifestyle: Array<{ title: string; basis: string; action: string; monitor: string }>;
  follow_up: { items: string[]; evaluation: string };
  preferences: string[];
  limitations: string[];
  sources: Array<{ title: string; url: string }>;
  selection_criteria?: string[];
  verified_products?: Array<{
    id: string;
    name: string;
    brand: string;
    category: string;
    price: number;
    ingredients: string[];
    full_ingredients?: string;
    reason: string;
    is_partner: boolean;
    source_url: string;
    verified_at: string;
    verification_note: string;
  }>;
}

type Props = {
  records: SkinTrackingRecord[];
  range: DateRange;
  onRangeChange: (range: DateRange) => void;
  recommendations: SkinRecommendationsResponse | null;
  recommendationsLoading: boolean;
  analysis?: WeeklyAnalysis | null;
  analysisLoading?: boolean;
  analysisError?: string;
  onRetryAnalysis?: () => void;
};

const short = (date: string) => date.slice(5).replace("-", "/");
const level = (value: number | null) => value === null ? "未分級" : `${Number(value.toFixed(1))} / 5`;
const trendLabel = (trend: string) => trend === "down" ? "程度下降" : trend === "up" ? "程度上升" : trend === "steady" ? "首末程度接近" : "單次觀察";
const safeUrl = (url: string) => /^https?:\/\//i.test(url);
const BODY_AREA_PATTERN = /(T\s*字部位|左臉頰|右臉頰|下巴[／\/]嘴周|下巴|嘴周)/g;
const BODY_AREA_ONLY = /^(T\s*字部位|左臉頰|右臉頰|下巴[／\/]嘴周|下巴|嘴周)$/;
function markBodyAreas(text: string) { return text.split(BODY_AREA_PATTERN).map((part, index) => BODY_AREA_ONLY.test(part) ? <span className="wr-body-area" key={index}>{part}</span> : part); }
function naturalObservation(text: string) { return text.replace(/([^，。；]+) · ([^：]+)：僅 (\d+) 天、(\d+) 筆紀錄；/g, "$1的$2已紀錄 $3 天，共 $4 筆；").replace(/自評 (\d+(?:\.\d+)?) 級/g, "自評為 $1 級").replace(/（同日多筆取平均）/g, ""); }
function naturalInterpretation(text: string) { return text.replace("這是單日觀察，尚不足以判斷持續、改善或惡化。", "目前只有單日紀錄，尚無法判斷狀況是否持續、改善或惡化。"); }
function naturalLimitation(text: string) { return text.replace("單日或缺少分級資料，需補上相同部位、相同問題的後續紀錄。", "目前紀錄天數或分級資料不足，需持續記錄相同部位與問題。"); }

function generatedTime(value: string | undefined) {
  if (!value) return "";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "" : date.toLocaleString("zh-TW", { timeZone: "Asia/Taipei", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", hour12: false });
}

export function SkinWellnessReport({ records, range, onRangeChange, recommendations, recommendationsLoading, analysis = null, analysisLoading = false, analysisError = "", onRetryAnalysis }: Props) {
  const from = format(range.from!, "yyyy-MM-dd");
  const to = format(range.to ?? range.from!, "yyyy-MM-dd");
  const model = useMemo(() => buildWellness(records, from, to), [records, from, to]);
  const [metricKey, setMetricKey] = useState("");
  const metric = model.series.find(item => item.key === metricKey) ?? model.focus;
  const dateOptions = [...new Set([...records.map(record => record.date), to])].sort().reverse();
  const activeAnalysis = analysisLoading ? null : analysis;
  const stateLabel = analysisLoading ? "分析生成中" : activeAnalysis?.status === "ai" ? "AI 分析" : activeAnalysis?.status === "insufficient" ? "資料不足" : "基礎整理";
  const generated = generatedTime(activeAnalysis?.generated_at);
  const sparseZones = model.zones.filter(zone => zone.count > 0 && zone.days < 2);
  const defaultHeadline = model.focus && model.focus.observedDays >= 2
    ? `${model.focus.label.replace(" · ", "")}${model.focus.trend === "down" ? "程度下降" : model.focus.trend === "up" ? "程度上升" : "首末程度接近"}`
    : model.scoped.length ? "目前以單次分區觀察為主" : "這段期間尚無膚況紀錄";
  const defaultDetail = model.focus && model.focus.observedDays >= 2
    ? `${short(model.focus.values.find(point => point.value !== null)!.date)} 至 ${short([...model.focus.values].reverse().find(point => point.value !== null)!.date)}，${model.focus.label}由 ${level(model.focus.first)} 變為 ${level(model.focus.last)}。程度來自本人回報，尚不能判定變化原因。`
    : "補上相同部位、相同問題的跨日紀錄後，才能比較變化。";
  const gradientId = useId().replaceAll(":", "");
  const points = metric?.values.map((point, index) => ({ ...point, x: 43 + index * 43, y: point.value === null ? null : 145 - (point.value - 1) * 28 })) ?? [];
  const segments: string[] = [];
  let path = "";
  points.forEach(point => {
    if (point.y === null) { if (path) segments.push(path); path = ""; }
    else path += `${path ? " L " : "M "}${point.x} ${point.y}`;
  });
  if (path) segments.push(path);
  const observedPoints = points.filter(point => point.y !== null);
  const lastPoint = observedPoints[observedPoints.length - 1];
  const sources = activeAnalysis?.sources.filter(source => safeUrl(source.url)) ?? [];
  const verifiedProducts = activeAnalysis?.verified_products?.filter(product => safeUrl(product.source_url)) ?? [];
  const productCount = verifiedProducts.length || recommendations?.products.length || 0;

  return <><CompactSkinReport model={model} from={from} to={to} dateOptions={dateOptions} onRangeChange={onRangeChange} analysis={activeAnalysis} />
  <article
    className={"skin-wellness-report wr " + compactStyles.fullReport}
    aria-label="個人七日膚況分析報告"
  >
    <header className="wr-header">
      <div><h1>膚況週報</h1></div>
      <label className="wr-period"><span>七日觀察期間</span><select aria-label="選擇週報截止日期" value={to} onChange={event => {
        const end = event.target.value;
        onRangeChange({ from: parseISO(calendarDay(end, -6)), to: parseISO(end) });
        setMetricKey("");
      }}>{dateOptions.map(date => <option key={date} value={date}>{short(calendarDay(date, -6))} — {short(date)}</option>)}</select></label>
    </header>

    <section className="wr-summary" aria-labelledby="wr-summary-title" aria-busy={analysisLoading}>
      <div className="wr-summary-meta"><span className="wr-kicker">本週結論</span><span className={`wr-analysis-state ${analysisLoading ? "loading" : activeAnalysis?.status === "ai" ? "ai" : "basic"}`} role="status"><i aria-hidden="true" />{stateLabel}</span></div>
      <h2 id="wr-summary-title">{activeAnalysis?.summary.headline || defaultHeadline}</h2>
      <p className="wr-summary-detail">{markBodyAreas(activeAnalysis?.summary.detail || defaultDetail)}</p>
      <div className="wr-stats" aria-label="本週資料完整度"><div><strong>{model.days.length}<small> / 7 天</small></strong><span>有紀錄</span></div><div><strong>{model.scoped.length}<small> 筆</small></strong><span>分區紀錄</span></div><div><strong>{model.zones.filter(zone => zone.count > 0).length}<small> 個部位</small></strong><span>已記錄</span></div></div>
      {sparseZones.length > 0 && <p className="wr-coverage-note"><strong>資料限制</strong>{sparseZones.map(zone => zone.name).join("、")}各只有一天紀錄，尚不能判定趨勢。</p>}
      {generated && <p className="wr-generated">更新於 {generated}</p>}
    </section>

    {!analysisLoading && !activeAnalysis && !analysisError && model.scoped.length > 0 && onRetryAnalysis && (
      <div className="wr-analysis-notice">
        <button type="button" onClick={onRetryAnalysis}>分析本週膚況</button>
      </div>
    )}
    {analysisError && <div className="wr-analysis-notice" role="alert"><p>{analysisError}</p>{onRetryAnalysis && <button type="button" onClick={onRetryAnalysis}>重新分析</button>}</div>}
    {!analysisLoading && activeAnalysis?.status === "fallback" && <div className="wr-analysis-notice"><p>目前顯示依紀錄整理的基礎建議；AI 分析尚未完成。</p>{onRetryAnalysis && <button type="button" onClick={onRetryAnalysis}>重新分析</button>}</div>}

    {model.scoped.length === 0 ? <section className="wr-empty"><h2>尚無可分析的紀錄</h2><p>選擇其他期間，或新增部位、問題與程度的紀錄。</p><Link href="/skin-record">新增膚況紀錄</Link></section> : <>
      {analysisLoading && <section className="wr-analysis-pending" aria-label="AI 分析生成中"><span className="wr-pending-line" /><span className="wr-pending-line short" /><p>正在比較分區變化、備註與個人偏好。紀錄圖表可先查看。</p></section>}

      {!!activeAnalysis?.actions.length && <section className="wr-care" aria-labelledby="wr-care-title">
        <div className="wr-section-heading"><div><span className="wr-section-no">01 / 行動方案</span><h2 id="wr-care-title">本週優先調整</h2></div></div>
        <div className="wr-actions">{activeAnalysis.actions.map((action, index) => <article className="wr-action" key={`${index}-${action.title}`}>
          <div className="wr-action-heading"><span>{String(index + 1).padStart(2, "0")}</span><h3>{action.title}</h3></div>
          <dl className="wr-action-content"><div className="wr-basis"><dt>依據</dt><dd>{markBodyAreas(action.basis)}</dd></div><div><dt>具體做法</dt><dd><ol>{action.steps.map((step, stepIndex) => <li key={stepIndex}>{markBodyAreas(step)}</li>)}</ol></dd></div><div><dt>部位／時機</dt><dd>{markBodyAreas(action.timing)}</dd></div><div className="wr-monitor"><dt>觀察指標</dt><dd>{action.monitor}</dd></div></dl>
        </article>)}</div>
      </section>}

      {!!activeAnalysis && (activeAnalysis.routine.morning.length > 0 || activeAnalysis.routine.evening.length > 0) && <section className="wr-routine-section" aria-labelledby="wr-routine-title">
        <div className="wr-section-heading"><div><h2 id="wr-routine-title">早晚保養順序</h2></div></div>
        <div className="wr-routines">{([{ key: "morning", title: "早晨", label: "", steps: activeAnalysis.routine.morning }, { key: "evening", title: "晚間", label: "", steps: activeAnalysis.routine.evening }]).map(routine => <article className={`wr-routine ${routine.key}`} key={routine.key}><div className="wr-routine-heading"><span>{routine.label}</span><h3>{routine.title}</h3></div><ol>{routine.steps.map((step, index) => <li key={index}><span className="wr-step-number" aria-hidden="true">{index + 1}</span><span>{markBodyAreas(step)}</span></li>)}</ol></article>)}</div>
      </section>}

      <div className="wr-report-grid">
        <section className="wr-trend wr-panel" aria-labelledby="wr-trend-title">
          <div className="wr-section-heading"><div><span className="wr-section-no">02 / 紀錄變化</span><h2 id="wr-trend-title">七日趨勢</h2></div>{metric && <span className={`wr-trend-badge ${metric.trend}`}>{trendLabel(metric.trend)}</span>}</div>
          {metric ? <>
            <div className="wr-chart-control"><label><span>觀察項目</span><select aria-label="選擇趨勢項目" value={metric.key} onChange={event => setMetricKey(event.target.value)}>{model.series.map(series => <option key={series.key} value={series.key}>{series.label}</option>)}</select></label><div className="wr-change">{metric.observedDays >= 2 ? <><span>{level(metric.first)}</span><b aria-hidden="true">→</b><strong>{level(metric.last)}</strong></> : <><span>單次分級</span><strong>{level(metric.last)}</strong></>}</div></div>
            <figure className="wr-chart"><svg className="wr-chart-svg" viewBox="0 0 340 182" role="img" aria-label={`${metric.label}七日趨勢；${metric.values.map(point => `${short(point.date)}：${point.value === null ? "未紀錄" : `${point.value}級`}`).join("；")}`}>
              <defs><linearGradient id={gradientId} x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#876b93" stopOpacity=".16" /><stop offset="100%" stopColor="#876b93" stopOpacity="0" /></linearGradient></defs>
              {[5, 3, 1].map(value => <g key={value}><line x1="35" x2="312" y1={145 - (value - 1) * 28} y2={145 - (value - 1) * 28} stroke="#e6e0e9" strokeDasharray="3 5" /><text x="12" y={149 - (value - 1) * 28} fill="#877b8d" fontSize="12">{value}</text></g>)}
              {segments.map((segment, index) => <g key={index}>{metric.observedDays === 7 && <path d={`${segment} L 301 155 L 43 155 Z`} fill={`url(#${gradientId})`} />}<path d={segment} fill="none" stroke="#876b93" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" /></g>)}
              {points.map(point => point.y !== null ? <g key={point.date}>{point.date === lastPoint?.date && <circle cx={point.x} cy={point.y} r="10" fill="#876b93" opacity=".12" />}<circle cx={point.x} cy={point.y} r={point.date === lastPoint?.date ? 5 : 3.5} fill={point.date === lastPoint?.date ? "#876b93" : "#fff"} stroke="#876b93" strokeWidth="2" /></g> : <circle key={point.date} cx={point.x} cy="156" r="2" fill="#d4ccd9" />)}
              {points.map(point => <text key={point.date} x={point.x} y="179" textAnchor="middle" fill="#877b8d" fontSize="10">{short(point.date)}</text>)}
            </svg><figcaption>{metric.observedDays < 2 ? `目前只有 ${metric.observedDays} 天分級紀錄，尚不能判定趨勢。` : metric.trend === "down" ? "最近一次程度低於起點；仍須觀察中間波動與後續變化。" : metric.trend === "up" ? "最近一次程度高於起點；接下來對照相同部位的產品與感受紀錄。" : "起點與最近一次程度接近，仍需檢視期間的波動。"}</figcaption></figure>
            <p className="wr-small-note">自評程度：1 輕微，5 較明顯；空白表示未紀錄。</p>
          </> : <p className="wr-no-series">目前沒有可比較的分級資料。</p>}
        </section>

        <section className="wr-zone-section" aria-labelledby="wr-zone-title">
          <div className="wr-section-heading"><div><span className="wr-section-no">03 / 分區紀錄</span><h2 id="wr-zone-title">各部位目前狀態</h2></div></div>
          <div className="wr-zone-grid">{model.zones.map(zone => <article key={zone.zone} className={`wr-zone wr-zone-${zone.zone}`}><div className="wr-zone-top"><h3>{zone.name}</h3><span>{zone.days > 0 ? `${zone.days} 天` : "未紀錄"}</span></div><div className="wr-zone-result"><strong>{zone.label}</strong>{zone.severity !== null && <span>{degree(zone.severity)} · {level(zone.severity)}</span>}</div><div className="wr-zone-foot"><span>{zone.latestDate ? short(zone.latestDate) : "—"}</span><span>{zone.days < 2 ? zone.count > 0 ? "單次觀察" : "尚無資料" : trendLabel(zone.trend)}</span></div></article>)}</div>

        </section>
      </div>

      {!!activeAnalysis?.observations.length && <details className="wr-disclosure wr-evidence"><summary><div><h2>分區判讀與分析依據</h2></div><span className="wr-disclosure-count">{activeAnalysis.observations.length} 項觀察<i aria-hidden="true" /></span></summary><div className="wr-disclosure-body wr-observations">{activeAnalysis.observations.map((observation, index) => <article key={index}><h3>{observation.title}</h3><dl><div><dt>已紀錄</dt><dd>{markBodyAreas(naturalObservation(observation.evidence))}</dd></div><div><dt>可能解釋</dt><dd>{markBodyAreas(naturalInterpretation(observation.interpretation))}</dd></div><div><dt>資料限制</dt><dd>{markBodyAreas(naturalLimitation(observation.limitation))}</dd></div></dl></article>)}</div></details>}

      {!!activeAnalysis?.ingredients.length && <details className="wr-disclosure"><summary><div><h2>成分與質地選擇</h2></div><span className="wr-disclosure-count">{activeAnalysis.ingredients.length} 項條件<i aria-hidden="true" /></span></summary><div className="wr-disclosure-body wr-ingredient-grid">{activeAnalysis.ingredients.map((ingredient, index) => <article key={index}><h3>{ingredient.name}</h3><p>{markBodyAreas(ingredient.reason)}</p><dl><div><dt>質地</dt><dd>{ingredient.texture}</dd></div><div><dt>使用部位</dt><dd>{markBodyAreas(ingredient.area)}</dd></div></dl></article>)}</div></details>}

      {!!activeAnalysis?.lifestyle.length && <section className="wr-lifestyle" aria-labelledby="wr-lifestyle-title"><div className="wr-section-heading"><div><span className="wr-section-no">04 / 日常調整</span><h2 id="wr-lifestyle-title">飲食與作息</h2></div></div><div className="wr-lifestyle-grid">{activeAnalysis.lifestyle.map((item, index) => <article className="wr-panel" key={index}><h3>{item.title}</h3><p className="wr-lifestyle-basis"><span>依據</span>{item.basis}</p><p>{item.action}</p><p className="wr-lifestyle-monitor"><span>觀察</span>{item.monitor}</p></article>)}</div></section>}

      <section className="wr-followup" aria-labelledby="wr-followup-title"><div className="wr-section-heading"><div><h2 id="wr-followup-title">下一週追蹤項目</h2></div><Link href="/skin-record">新增紀錄 <span aria-hidden="true">↗</span></Link></div>{activeAnalysis?.follow_up.items.length ? <ul>{activeAnalysis.follow_up.items.map((item, index) => <li key={index}>{markBodyAreas(item)}</li>)}</ul> : <ul><li>固定同一時段，記錄相同部位、問題與 1–5 級程度。</li><li>兩頰與下巴補上跨日紀錄，並記下當天產品、使用部位及備註。</li></ul>}<div className="wr-evaluation"><strong>如何評估</strong><p>{activeAnalysis?.follow_up.evaluation || "先累積相同部位至少兩天紀錄，再比較首末程度與波動；缺少紀錄的部位不判定改善或惡化。"}</p></div></section>

      <details className="wr-disclosure wr-products"><summary><div><h2>選購條件與商品候選</h2></div><span className="wr-disclosure-count">{recommendationsLoading && !verifiedProducts.length ? "整理中" : `${productCount} 項候選`}<i aria-hidden="true" /></span></summary><div className="wr-disclosure-body">
        {!!activeAnalysis?.preferences.length && <div className="wr-preferences" aria-label="個人保養偏好">{activeAnalysis.preferences.map((preference, index) => <span key={index}>{preference}</span>)}</div>}
        {!!recommendations?.excluded_ingredients.length && <p className="wr-product-note">設定的避用成分：{recommendations.excluded_ingredients.join("、")}。避用偏好不等同確診過敏。</p>}
        {!!activeAnalysis?.selection_criteria?.length && <ul className="wr-selection-criteria">{activeAnalysis.selection_criteria.map((criterion, index) => <li key={index}>{criterion}</li>)}</ul>}
        {verifiedProducts.length ? <><p className="wr-product-note">已依品牌官方頁面核對成分與售價。價格為查核時售價，購買前仍須確認實品標示；符合避用條件不代表保證不刺激。</p><div className="wr-product-grid">{verifiedProducts.map(product => <article key={product.id}><span className="wr-product-brand">{product.brand} · {product.category}</span><h3>{product.name}</h3><p>{product.reason}</p><p className="wr-product-price">查核時售價 <strong>NT$ {product.price.toLocaleString()}</strong></p><p className="wr-product-check">{product.verification_note}</p><div className="wr-product-source"><span>查核日期 {product.verified_at.slice(0, 10)}</span><a href={product.source_url} target="_blank" rel="noopener noreferrer">官方來源 ↗</a></div>{product.full_ingredients ? <details className="wr-inci"><summary>查看完整成分</summary><p>{product.full_ingredients}</p></details> : product.ingredients.length > 0 && <details className="wr-inci"><summary>查看主成分</summary><p>{product.ingredients.join(", ")}</p></details>}</article>)}</div></> : recommendationsLoading ? <p role="status">正在取得商品候選與個人設定。</p> : recommendations?.products.length ? <><p className="wr-product-note">下列為資料庫候選。購買前須核對台灣販售版本的完整成分與即時價格；目前不以候選名單保證符合避用條件。</p><div className="wr-product-grid">{recommendations.products.map(product => <article key={product.id}><span className="wr-product-brand">{product.brand}</span><h3>{product.name}</h3><p>{product.reason}</p>{product.price !== null && <p className="wr-product-price">資料庫價格 <strong>NT$ {product.price.toLocaleString()}</strong></p>}<span className="wr-unverified">配方與即時價格待核對</span></article>)}</div></> : <p className="wr-product-note">目前沒有完成配方與價格核對的商品。選擇單品 NT$800 以內的清爽乳液，可優先留意甘油、泛醇或神經醯胺；確認完整成分沒有 Parfum、Fragrance、Alcohol、Ethanol、Alcohol Denat.。脂肪醇與 Phenoxyethanol 不等同乙醇，仍須依個人耐受情況選擇。</p>}
      </div></details>

      {!!activeAnalysis?.limitations.length && <details className="wr-disclosure wr-limits"><summary><h2>判讀說明</h2><span className="wr-disclosure-count">查看<i aria-hidden="true" /></span></summary><ul className="wr-disclosure-body">{activeAnalysis.limitations.map((limitation, index) => <li key={index}>{limitation}</li>)}</ul></details>}
      {sources.length > 0 && <details className="wr-disclosure wr-sources"><summary><h2>參考資料</h2><span className="wr-disclosure-count">{sources.length} 項來源<i aria-hidden="true" /></span></summary><ul className="wr-disclosure-body">{sources.map((source, index) => <li key={index}><a href={source.url} target="_blank" rel="noopener noreferrer">{source.title}<span aria-hidden="true"> ↗</span></a></li>)}</ul></details>}
    </>}

    <footer className="wr-footer"><Link href={`/skin-report/history?date=${to}`}>查看完整紀錄 <span aria-hidden="true">↗</span></Link><p>依 {short(from)} — {short(to)} 的個人回報整理，內容不代表醫療診斷。<br />若不適持續或加劇，請諮詢皮膚科醫師。</p></footer>
  </article></>;
}
