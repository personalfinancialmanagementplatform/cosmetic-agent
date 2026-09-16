import type { SkinHistoryRecord } from "@/components/HistoryCard";
import type {
  FaceRegion,
  SkinReportResponse,
  SkinReportZone,
  SkinTrackingRecord
} from "@/types/skin-tracking";

const REGION_META: Record<FaceRegion, { name: string; subtitle: string }> = {
  t_zone: { name: "T 字部位", subtitle: "額頭・眉間・鼻子" },
  left_cheek: { name: "左臉頰", subtitle: "左眼周・顴骨・臉側" },
  right_cheek: { name: "右臉頰", subtitle: "右眼周・顴骨・臉側" },
  chin: { name: "下巴／嘴周", subtitle: "人中・嘴角・下巴" }
};

const ISSUE_LABELS: Record<string, string> = {
  acne: "痘痘／粉刺",
  dryness: "乾燥／脫皮",
  redness: "泛紅",
  oiliness: "出油",
  itching: "搔癢",
  dark_spot: "斑點／痘疤",
  other: "其他膚況"
};

const TREND_LABELS = {
  improving: "改善中",
  stable: "持平觀察",
  worsening: "需要注意"
} as const;

const WEEK_DAYS = ["日", "一", "二", "三", "四", "五", "六"];

export type RegionSummary = {
  region: FaceRegion;
  name: string;
  subtitle: string;
  status: string;
  statusReason: string;
  mainCondition: string;
  possibleReason: string;
  recordCount: number;
  weeklyDays: number;
  encouragement: string;
  careTips: string[];
  recentRecords: Array<{ date: string; weekDay: string; items: string[] }>;
};

function isFaceRegion(value: string | null): value is FaceRegion {
  return value !== null && value in REGION_META;
}

function describeRecord(record: SkinTrackingRecord): string[] {
  const issue = ISSUE_LABELS[record.issue ?? ""] ?? "已記錄膚況";
  const severity = record.severity === null ? "" : `，程度 ${record.severity}/5`;
  const status = record.record_status === "stable" ? "（已明確確認穩定）" : "";
  const details = [`${issue}${severity}${status}`];
  if (record.note?.trim()) details.push(record.note.trim());
  return details;
}

function weekDay(date: string): string {
  return WEEK_DAYS[new Date(`${date}T00:00:00`).getDay()];
}

function careTip(zone: SkinReportZone): string {
  const name = REGION_META[zone.zone].name;
  if (zone.record_count === 0) return `${name}目前沒有足夠紀錄，暫不推測趨勢。`;
  if (zone.trend === "improving") return `${name}的紀錄程度正在下降，建議維持目前做法並繼續觀察。`;
  if (zone.trend === "worsening") return `${name}的紀錄程度有上升，建議先核對近期產品與生活變化。`;
  return `${name}目前趨勢持平，持續用相同尺度記錄會更容易比較。`;
}

function summaryPoints(summary: string): string[] {
  return summary
    .split(/\s*[｜\n]+\s*/)
    .map((point) => point.trim())
    .filter(Boolean);
}

function summaryLead(summary: string): string {
  const firstPoint = summaryPoints(summary)[0] ?? "";
  return firstPoint.replace(/^[^：]{1,12}：\s*/, "");
}

export function buildRegionSummaries(payload: SkinReportResponse): RegionSummary[] {
  const report = payload.report;  if (!report) {    return (Object.keys(REGION_META) as FaceRegion[]).map((region) => {      const meta = REGION_META[region];      const records = payload.records.filter((record) => record.zone === region);      const dates = Array.from(new Set(records.map((record) => record.date))).sort();      const recentRecords = dates.slice(-3).map((date) => ({        date: date.slice(5).replace("-", "/"),        weekDay: weekDay(date),        items: records.filter((record) => record.date === date).flatMap(describeRecord),      }));      const sortedRecords = records.slice().sort((left, right) => left.date.localeCompare(right.date));      const latest = sortedRecords[sortedRecords.length - 1];      return {        region,        name: meta.name,        subtitle: meta.subtitle,        status: records.length > 0 ? "持續觀察" : "尚無紀錄",        statusReason: records.length > 0 ? "已依目前紀錄整理" : "完成第一筆紀錄後開始分析",        mainCondition: latest ? ISSUE_LABELS[latest.issue] ?? "已記錄膚況" : "尚無膚況紀錄",        possibleReason: "",        recordCount: records.length,        weeklyDays: dates.length,        encouragement: records.length > 0 ? "目前已有 " + dates.length + " 天紀錄，可持續追蹤變化。" : "目前還沒有紀錄，完成第一筆後就會顯示趨勢。",        careTips: [],        recentRecords,      };    });  }

  return report.zones.map((zone) => {
    const meta = REGION_META[zone.zone];
    const records = payload.records.filter((record) => record.zone === zone.zone);
    const dates = Array.from(new Set(records.map((record) => record.date)));
    const grouped = new Map<string, SkinTrackingRecord[]>();
    records.forEach((record) => {
      grouped.set(record.date, [...(grouped.get(record.date) ?? []), record]);
    });
    const recentRecords = Array.from(grouped.entries())
      .sort(([left], [right]) => right.localeCompare(left))
      .slice(0, 3)
      .map(([date, dailyRecords]) => ({
        date: date.slice(5).replace("-", "/"),
        weekDay: weekDay(date),
        items: dailyRecords.flatMap(describeRecord)
      }));

    return {
      region: zone.zone,
      name: meta.name,
      subtitle: meta.subtitle,
      status: zone.record_count === 0 ? "尚無紀錄" : TREND_LABELS[zone.trend ?? "stable"],
      statusReason: `共 ${zone.record_count} 筆有效紀錄，涵蓋 ${dates.length} 天。`,
      mainCondition: zone.top_issue ? ISSUE_LABELS[zone.top_issue] : "目前沒有可分析的膚況紀錄",
      possibleReason: "僅依你實際確認的紀錄整理，不推測未回報的原因。",
      recordCount: zone.record_count,
      weeklyDays: dates.length,
      encouragement: summaryLead(report.summary_text) || `已完成連續 ${report.consecutive_days} 天紀錄。`,
      careTips: [careTip(zone)],
      recentRecords
    };
  });
}

export function buildHistoryRecords(records: SkinTrackingRecord[]): SkinHistoryRecord[] {
  const validRecords = records.filter((record) => isFaceRegion(record.zone));
  const dates = Array.from(new Set(validRecords.map((record) => record.date)))
    .sort();

  return dates.map((date) => ({
    date,
    weekDay: weekDay(date),
    regions: (Object.keys(REGION_META) as FaceRegion[]).map((region) => {
      const dailyRecords = validRecords.filter(
        (record) => record.date === date && record.zone === region
      );
      const isStable =
        dailyRecords.length > 0 &&
        dailyRecords.every((record) => record.record_status === "stable");
      return {
        region,
        ...REGION_META[region],
        isStable,
        issues: isStable
          ? []
          : dailyRecords.length > 0
            ? dailyRecords.flatMap(describeRecord)
            : ["當日沒有紀錄"]
      };
    })
  }));
}

export function buildReportCareTips(payload: SkinReportResponse): string[] {
  if (!payload.report) return [];
  if (payload.report.summary_text) return summaryPoints(payload.report.summary_text);
  return payload.report.zones.map(careTip);
}
