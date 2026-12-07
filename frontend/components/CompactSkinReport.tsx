"use client";

import type { ReactNode } from "react";
import { REPORT_PERIODS, reportRange, rangeLength } from "@/lib/skin-report-period";
import Link from "next/link";
import type { DateRange } from "react-day-picker";
import { buildWellness } from "@/lib/skin-wellness";
import type { WeeklyAnalysis } from "./SkinWellnessReport";
import styles from "./CompactSkinReport.module.css";
import { buildRadarMetrics, movingAverage } from "./compact-report-metrics";

type WellnessModel = ReturnType<typeof buildWellness>;
type Zone = WellnessModel["zones"][number];
type Series = WellnessModel["series"][number];

type Props = {
  model: WellnessModel;
  from: string;
  to: string;
  onRangeChange: (range: DateRange) => void;
  analysis: WeeklyAnalysis | null;
  analysisContent?: ReactNode;
};

const dateLabel = (value: string) => value.slice(5).replace("-", "/");
const numberLabel = (value: number | null) => value === null ? "—" : String(Number(value.toFixed(1)));
const shortZone: Record<string, string> = {
  t_zone: "T 字部位",
  left_cheek: "左臉頰",
  right_cheek: "右臉頰",
  chin: "下巴",
};
const shortIssue: Record<string, string> = {
  oiliness: "出油",
  dryness: "乾燥",
  acne: "痘痘",
  redness: "泛紅",
  itching: "搔癢",
  pigmentation: "斑點",
  acne_scar: "痘印",
  dark_spot: "斑點",
  other: "膚況",
};

function seriesForZone(model: WellnessModel, zone: Zone) {
  return model.series.find(series => series.zone === zone.zone && series.issue === zone.issue);
}

function Radar({ model }: { model: WellnessModel }) {
  const axes = buildRadarMetrics(model);
  const center = { x: 100, y: 87 };
  const radius = 49;
  const position = (index: number, value: number) => {
    const angle = -Math.PI / 2 + index * Math.PI / 3;
    return { x: center.x + Math.cos(angle) * radius * value / 100, y: center.y + Math.sin(angle) * radius * value / 100 };
  };
  const ring = (value: number) => axes.map((_, index) => { const p = position(index, value); return `${p.x},${p.y}`; }).join(" ");
  const points = axes.map((axis, index) => axis.value === null ? null : position(index, axis.value));
  const labels = [{ x:100,y:14 },{ x:174,y:48 },{ x:174,y:119 },{ x:100,y:164 },{ x:26,y:119 },{ x:26,y:48 }];
  const complete = points.every(point => point !== null);
  return <svg className={styles.radar} viewBox="0 0 200 174" role="img" aria-label={`六向紀錄表現，0 至 100 分，高分表示較佳。${axes.map(axis => `${axis.label}：${axis.value === null ? "資料不足" : `${axis.value} 分`}`).join("；")}`}>
    {[100,75,50,25].map(value => <polygon key={value} points={ring(value)} fill={value === 100 ? "#faf7fb" : "none"} stroke="#ded4e3" strokeWidth=".65" />)}
    {axes.map((axis,index) => {const end=position(index,100);return <line key={axis.key} x1={center.x} y1={center.y} x2={end.x} y2={end.y} stroke="#e4dae9" strokeWidth=".55" />;})}
    {complete && <polygon points={points.map(point=>`${point!.x},${point!.y}`).join(" ")} fill="#876b93" fillOpacity=".18" stroke="#876b93" strokeWidth="1.35" />}
    {!complete && points.map((point,index)=>{const next=points[(index+1)%points.length];return point && next ? <line key={index} x1={point.x} y1={point.y} x2={next.x} y2={next.y} stroke="#876b93" strokeWidth="1.35" /> : null;})}
    {points.map((point,index)=>point ? <circle key={axes[index].key} cx={point.x} cy={point.y} r="2.1" fill="#876b93"><title>{axes[index].label}：{axes[index].value}分。{axes[index].description}</title></circle> : null)}
    {axes.map((axis,index)=><text key={axis.key} x={labels[index].x} y={labels[index].y} textAnchor="middle" fill="#665370" fontSize="10"><title>{axis.description}</title>{axis.label.length>3 ? <><tspan x={labels[index].x}>{axis.label.slice(0,2)}</tspan><tspan x={labels[index].x} dy="1.15em">{axis.label.slice(2)}{axis.value === null ? " —" : ""}</tspan></> : `${axis.label}${axis.value === null ? " —" : ""}`}</text>)}
  </svg>;
}

function Trend({ series }: { series: Series | undefined }) {
  if (!series) return <div className={styles.chartEmpty}>尚無分級紀錄</div>;
  const average = movingAverage(series.values,3);
  const count = Math.max(series.values.length-1,1);
  // Keep every daily point; only thin the printed calendar labels.
  const tickCount = Math.min(7, series.values.length);
  const tickIndices = new Set(Array.from({ length: tickCount }, (_, tick) =>
    Math.round(tick * count / Math.max(1, tickCount - 1))));
  const x = (index:number) => 23+index/count*276;
  const y = (value:number) => 123-(value-1)/4*103;
  const paths = (values: Array<{date:string;value:number|null}>) => {
    const segments:string[]=[];let path="";
    values.forEach((point,index)=>{if(point.value===null){if(path)segments.push(path);path="";}else path+=`${path ? " L " : "M "}${x(index)} ${y(point.value)}`;});
    if(path)segments.push(path);return segments;
  };
  return <div>
    <svg className={styles.trend} viewBox="0 0 320 174" role="img" aria-label={`${series.label}，每日分級與三日移動平均比較。${series.values.map((point,index)=>`${dateLabel(point.date)}：每日${point.value === null ? "未紀錄" : numberLabel(point.value)}；三日平均${average[index]?.value == null ? "未足三日" : numberLabel(average[index].value)}`).join("；")}`}>
      {Array.from({length:9},(_,index)=>1+index*.5).map(value=><g key={value}><line x1="23" x2="299" y1={y(value)} y2={y(value)} stroke={Number.isInteger(value) ? "#dfd5e5" : "#eee7f1"} strokeWidth={Number.isInteger(value) ? ".65" : ".4"} strokeDasharray={Number.isInteger(value) ? "2 3" : "1 4"} />{Number.isInteger(value) && <text x="6" y={y(value)+4} fill="#94849e" fontSize="13">{value}</text>}</g>)}
      {series.values.map((point,index)=><line key={point.date} x1={x(index)} x2={x(index)} y1="20" y2="123" stroke="#f0eaf3" strokeWidth=".45" />)}
      {paths(average).map((path,index)=><path key={`average-${index}`} d={path} fill="none" stroke="#a77b9d" strokeWidth="1.25" strokeDasharray="4 3" strokeLinecap="round" strokeLinejoin="round" />)}
      {paths(series.values).map((path,index)=><path key={`daily-${index}`} d={path} fill="none" stroke="#876b93" strokeWidth="1.45" strokeLinecap="round" strokeLinejoin="round" />)}
      {average.map((point,index)=>point.value === null ? null : <circle key={`average-${point.date}`} cx={x(index)} cy={y(point.value)} r="1.8" fill="#a77b9d"><title>{dateLabel(point.date)} 三日平均 {numberLabel(point.value)}級</title></circle>)}
      {series.values.map((point,index)=>point.value === null ? null : <circle key={point.date} cx={x(index)} cy={y(point.value)} r="2.1" fill="#876b93"><title>{dateLabel(point.date)} 每日分級 {numberLabel(point.value)}級</title></circle>)}
      {series.values.map((point,index)=>tickIndices.has(index) ? <text key={point.date} x={x(index)} y="145" textAnchor="middle" fill="#8a7b92" fontSize="12.5">{dateLabel(point.date)}</text> : null)}
    </svg>
    <div className={styles.comparisonLegend}><span><i className={styles.dailyKey} />每日分級</span><span><i className={styles.averageKey} />3日平均</span></div>
  </div>;
}

export function CompactSkinReport({ model, from, to, onRangeChange, analysis, analysisContent }: Props) {
  const focus = model.focus;
  const focusLabel = focus ? `${shortZone[focus.zone] || ""}${shortIssue[focus.issue] || "膚況"}` : "膚況";
  const headline = model.scoped.length === 0 ? "這段期間尚無紀錄"
    : focus && focus.observedDays >= 2 ? `${focusLabel}${focus.trend === "down" ? "有所減輕，繼續維持保養" : focus.trend === "up" ? "較明顯，留意近期變化" : "需持續保養"}`
      : "目前以單次分區觀察為主";
  const hasAcne = model.concerns.some(issue => issue === "acne" || issue.includes("痘"));
  const hasRedness = model.concerns.some(issue => issue === "redness" || issue.includes("泛紅"));
  const care = [
    model.oil ? { title: "T 字", text: "溫和清潔，保濕薄擦。" } : { title: "清潔", text: "維持溫和清潔，避免反覆搓洗。" },
    model.dry ? { title: "乾燥部位", text: "清潔後補擦清爽保濕乳。" } : { title: "保濕", text: "依各部位感受調整用量。" },
    hasAcne ? { title: "痘痘部位", text: "減少碰觸與擠壓。" }
      : hasRedness ? { title: "泛紅部位", text: "減少摩擦，留意產品使用後感受。" }
        : { title: "追蹤", text: "固定時段記錄相同部位。" },
  ];
  const periodDays = rangeLength(from, to);

  return <article className={styles.sheet} aria-label="膚況報告摘要">
    <header className={styles.header}>
      <div className={styles.headingGroup}><Link href="/skin-report" className={styles.back} aria-label="返回總覽">‹</Link><h1 className={styles.title}>膚況報告</h1></div>
      <label className={styles.period}><span>截至今天 · {dateLabel(from)}–{dateLabel(to)}</span><select aria-label="選擇從今天往前的報告天數" value={periodDays} onChange={event => {
        onRangeChange(reportRange(Number(event.target.value)));
      }}>{REPORT_PERIODS.map(days => <option key={days} value={days}>近 {days} 天</option>)}</select></label>
    </header>

    <div className={styles.summaryRow}>
      <section className={styles.summary} aria-label="期間摘要"><h2>重點問題：{headline}</h2></section>
      <div className={styles.stats} aria-label={`${dateLabel(from)}至${dateLabel(to)}紀錄統計`}>
        <div><strong aria-label={`${periodDays} 天中有 ${model.days.length} 天紀錄`}>{model.days.length}<small>/{periodDays}</small></strong><span>紀錄天數</span></div>
        <div><strong>{model.scoped.length}</strong><span>紀錄筆數</span></div>
        <div><strong>{model.zones.filter(zone => zone.count > 0).length}</strong><span>紀錄部位</span></div>
      </div>
    </div>

    <div className={styles.charts}>
      <section className={styles.panel} aria-label="六向紀錄表現"><div className={styles.chartHeading}><h2>紀錄表現</h2></div><Radar model={model} /></section>
      <section className={styles.panel} aria-label="期間趨勢"><div className={styles.chartHeading}><h2>期間趨勢</h2>{focus && <span>{focusLabel}</span>}</div><Trend series={focus} /></section>
    </div>

    <section className={styles.zones} aria-label="四個部位紀錄">{model.zones.map(zone => {
      const series = seriesForZone(model, zone);
      const value = series?.last ?? null;
      return <div className={styles.zone} key={zone.zone}><span className={styles.zoneIcon} data-zone={zone.zone} aria-hidden="true" /><div><h3>{zone.zone === "chin" ? "下巴／嘴周" : shortZone[zone.zone] || zone.name}</h3><span>{zone.count > 0 ? `${zone.days}天` : "未紀錄"}</span></div><p>{zone.count > 0 ? shortIssue[zone.issue || ""] || zone.label : "尚無資料"}<strong>{value === null ? "—" : `${numberLabel(value)}級`}</strong></p></div>;
    })}</section>

    {analysisContent ?? <>
    <section className={styles.care} aria-label="保養重點"><h2>保養重點</h2><ul>{care.map(item => <li key={item.title}><strong>{item.title}</strong><span>{item.text}</span></li>)}</ul></section>
    <section className={styles.routines} aria-label="早晚保養順序">
      <div className={styles.routine}><h2>AM <span>早晨</span></h2><ol><li>溫和清潔</li><li>清爽保濕</li><li>防曬</li></ol></div>
      <div className={styles.routine}><h2>PM <span>晚間</span></h2><ol><li>溫和清潔</li><li>{model.dry ? "乾燥處保濕" : "分區保濕"}</li><li>{hasAcne ? "痘痘處減少碰觸" : "記錄膚況"}</li></ol></div>
    </section>
    <section className={styles.guidance} aria-label="成分與飲食建議">
      <div className={styles.ingredients} data-source="https://www.aad.org/public/everyday-care/skin-care-basics/dry/pick-moisturizer">
        <h2>建議成分</h2>
        <dl>
          <div><dt>甘油</dt><dd>日常保濕</dd></div>
          <div><dt>神經醯胺</dt><dd>{model.dry ? "乾燥部位保濕" : "保濕配方選擇"}</dd></div>
        </dl>
      </div>
      <div className={styles.diet} data-source="https://www.hpa.gov.tw/Pages/Detail.aspx?nodeid=4687&amp;pid=11677">
        <h2>飲食重點</h2>
        <ul><li>全穀、蔬菜均衡搭配</li><li>含糖飲料改為白開水</li></ul>
      </div>
    </section>
    </>}
  </article>;
}
