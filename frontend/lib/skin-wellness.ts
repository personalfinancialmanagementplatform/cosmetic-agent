import type { FaceRegion, SkinTrackingRecord } from "@/types/skin-tracking";

export const ZONES: Record<FaceRegion, string> = { t_zone: "T 字部位", left_cheek: "左臉頰", right_cheek: "右臉頰", chin: "下巴／嘴周" };
export const ISSUES: Record<string, string> = { oiliness: "出油", dryness: "乾燥", acne: "痘痘／粉刺", redness: "泛紅", itching: "搔癢", pigmentation: "色素沉著", acne_scar: "痘印", dark_spot: "斑點", other: "其他膚況" };
export function degree(value: number | null): string { return value === null ? "未分級" : value <= 2 ? "輕微" : value <= 3 ? "中等" : "明顯"; }
export function calendarDay(date: string, offset = 0): string { const d = new Date(date + "T12:00:00Z"); d.setUTCDate(d.getUTCDate() + offset); return d.toISOString().slice(0, 10); }
export function issueOf(record: SkinTrackingRecord): string {
  if (record.issue && record.issue !== "other") return record.issue;
  const tags = [...(record.tag_slugs ?? []), ...(record.tags ?? []).map(t => typeof t === "string" ? t : t.slug ?? "")];
  return tags.find(t => t in ISSUES && t !== "other") ?? "other";
}
const validDegree = (v: number | null): v is number => v !== null && Number.isFinite(v) && v >= 1 && v <= 5;
export function buildWellness(records: SkinTrackingRecord[], from: string, to: string) {
  const periodDays = Math.max(1, Math.round((Date.parse(to + "T12:00:00Z") - Date.parse(from + "T12:00:00Z")) / 86400000) + 1);
  const scoped = records.filter(r => r.date >= from && r.date <= to && r.zone !== null && r.zone in ZONES);
  const active = scoped.filter(r => r.record_status !== "stable");
  const days = [...new Set(scoped.map(r => r.date))].sort();
  const buckets = new Map<string, SkinTrackingRecord[]>();
  active.forEach(r => { const key = r.zone + ":" + issueOf(r); buckets.set(key, [...(buckets.get(key) ?? []), r]); });
  const series = [...buckets.entries()].map(([key, entries]) => {
    const sample = entries[0];
    const values = Array.from({length: periodDays}, (_, i) => {
      const day = calendarDay(from, i);
      const observations = entries.filter(r => r.date === day && validDegree(r.severity));
      return { date: day, value: observations.length ? observations.reduce((sum, r) => sum + (r.severity ?? 0), 0) / observations.length : null };
    });
    const observed = values.filter((p): p is {date: string; value: number} => p.value !== null);
    const first = observed[0]?.value ?? null;
    const last = observed[observed.length - 1]?.value ?? null;
    const trend = observed.length < 2 || first === null || last === null ? "unknown" : last < first - 0.25 ? "down" : last > first + 0.25 ? "up" : "steady";
    return {key, zone: sample.zone as FaceRegion, issue: issueOf(sample), label: ZONES[sample.zone as FaceRegion] + " · " + (ISSUES[issueOf(sample)] ?? "膚況"), values, observedDays: observed.length, first, last, trend};
  }).sort((a, b) => b.observedDays - a.observedDays || a.key.localeCompare(b.key));
  const zones = (Object.keys(ZONES) as FaceRegion[]).map(zone => {
    const entries = scoped.filter(r => r.zone === zone).sort((a, b) => b.date.localeCompare(a.date));
    const latestDate = entries[0]?.date;
    const latest = entries.filter(r => r.date === latestDate);
    const latestActive = latest.filter(r => r.record_status !== "stable");
    const issue = latestActive.sort((a,b) => (b.severity ?? 0) - (a.severity ?? 0))[0];
    const group = issue ? series.find(s => s.zone === zone && s.issue === issueOf(issue)) : null;
    const severity = issue && validDegree(issue.severity) ? issue.severity : null;
    return { zone, name: ZONES[zone], days: new Set(entries.map(r => r.date)).size, count: entries.length, latestDate, issue: issue ? issueOf(issue) : null, label: issue ? ISSUES[issueOf(issue)] ?? "已記錄膚況" : entries.length ? "已回報穩定" : "尚無紀錄", severity, trend: group?.trend ?? "unknown" };
  });
  const oil = active.some(r => r.zone === "t_zone" && issueOf(r) === "oiliness");
  const dry = active.some(r => ["left_cheek", "right_cheek"].includes(r.zone ?? "") && issueOf(r) === "dryness");
  const concerns = new Set(active.map(issueOf));
  const focus = series[0];
  const pattern = oil && dry ? "分區平衡型" : concerns.has("dryness") ? "保濕優先型" : concerns.has("redness") || concerns.has("itching") ? "溫和養護型" : concerns.has("acne") ? "局部調理型" : active.length ? "持續觀察型" : days.length ? "日常維持型" : "開始認識肌膚";
  const headline = oil && dry ? "T 字減少負擔，兩頰補足保濕。" : concerns.has("dryness") ? "讓保濕回到日常的中心。" : concerns.has("redness") || concerns.has("itching") ? "放慢保養節奏，先照顧舒適度。" : concerns.has("acne") ? "局部細心照顧，整體保持簡單。" : days.length ? "跟著肌膚的變化，找到合適的節奏。" : "從第一筆感受，建立你的肌膚輪廓。";
  const lead = oil && dry ? series.find(s => s.zone === "t_zone" && s.issue === "oiliness")?.trend === "down" ? "T 字出油較起點減輕，兩頰則回報乾燥感。目前更適合分區照顧。" : "出油與乾燥出現在不同區域，不需要全臉使用同一種保養方式。" : "依這段期間記下的膚況，整理目前最值得留意的照顧方向。";
  const priorities = [
    dry ? {title:"兩頰先保濕", text:"把熟悉的保濕產品放在兩頰，留意洗臉後與冷氣房的緊繃感。", tone:"mint"} : {title:"維持溫和保濕",text:"先沿用熟悉的清潔與保濕步驟，觀察使用後的舒適度。",tone:"mint"},
    oil ? {title:"T 字維持清爽",text:"避免反覆清潔或一次加用多項調理品，以不緊繃、不黏膩為原則。",tone:"lavender"} : {title:"減少新增變因",text:"一次只調整一項產品或步驟，才容易回顧使用感受的差異。",tone:"lavender"},
    concerns.has("acne") ? {title:(zones.find(z=>z.issue==="acne")?.name ?? "痘痘部位")+"持續追蹤",text:"記下痘痘的位置與程度，對照作息和產品變動，先不急著判定原因。",tone:"peach"} : {title:"繼續分區記錄",text:"用相同尺度記錄明顯程度，並補上睡眠與使用感受。",tone:"peach"}
  ];
  return {scoped, days, series, zones, focus, oil, dry, concerns: [...concerns], pattern, headline, lead, priorities};
}
