import type { buildWellness } from "@/lib/skin-wellness";

type WellnessModel = ReturnType<typeof buildWellness>;
type Series = WellnessModel["series"][number];

export type ChartValue = { date: string; value: number | null };
export type RadarMetric = {
  key: string;
  label: string;
  value: number | null;
  description: string;
};

type ObservedDay = { date: string; day: number; value: number };
const DAY_MS = 86_400_000;

function calendarIndex(date: string): number | null {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(date)) return null;
  const time = Date.parse(`${date}T00:00:00.000Z`);
  if (!Number.isFinite(time) || new Date(time).toISOString().slice(0, 10) !== date) return null;
  return time / DAY_MS;
}

function finiteNumber(value: unknown): value is number {
  return typeof value === "number" && Number.isFinite(value);
}

function validDegree(value: unknown): value is number {
  return finiteNumber(value) && value >= 1 && value <= 5;
}

function mean(values: number[]): number {
  return values.reduce((sum, value) => sum + value, 0) / values.length;
}

function score(value: number): number {
  return Math.round(Math.max(0, Math.min(100, value)));
}

function observedDays(values: ChartValue[]): ObservedDay[] {
  const dates = new Map<number, { date: string; values: number[] }>();
  for (const point of values) {
    const day = calendarIndex(point.date);
    if (day === null || !validDegree(point.value)) continue;
    const entry = dates.get(day) ?? { date: point.date, values: [] };
    entry.values.push(point.value);
    dates.set(day, entry);
  }
  return [...dates.entries()]
    .sort(([left], [right]) => left - right)
    .map(([day, entry]) => ({ date: entry.date, day, value: mean(entry.values) }));
}

function issueMetric(model: WellnessModel, issue: string, label: string): RadarMetric {
  const dates = new Map<number, Map<string, number[]>>();
  for (const series of model.series) {
    if (series.issue !== issue) continue;
    for (const point of observedDays(series.values)) {
      const zones = dates.get(point.day) ?? new Map<string, number[]>();
      const zoneValues = zones.get(series.zone) ?? [];
      zoneValues.push(point.value);
      zones.set(series.zone, zoneValues);
      dates.set(point.day, zones);
    }
  }
  const dailyValues = [...dates.values()].map(zones => mean([...zones.values()].map(mean)));
  return {
    key: issue,
    label,
    value: dailyValues.length ? score((5 - mean(dailyValues)) / 4 * 100) : null,
    description: dailyValues.length
      ? `依 ${dailyValues.length} 天有效分級反向換算；先計算同日各部位平均，再對日期等權平均。`
      : "尚無這類問題的有效分級紀錄。",
  };
}

export function buildRadarMetrics(model: WellnessModel): RadarMetric[] {
  const seriesDays = model.series.map((series: Series) => observedDays(series.values));
  const adjacentDifferences: number[] = [];
  for (const days of seriesDays) {
    for (let index = 1; index < days.length; index += 1) {
      if (days[index].day - days[index - 1].day !== 1) continue;
      adjacentDifferences.push(Math.abs(days[index].value - days[index - 1].value));
    }
  }
  const improvementValues = seriesDays
    .filter(days => days.length >= 3)
    .map(days => 50 + 12.5 * (days[0].value - days[days.length - 1].value));
  const focusDays = model.focus ? observedDays(model.focus.values) : [];

  return [
    issueMetric(model, "oiliness", "控油表現"),
    issueMetric(model, "dryness", "保濕表現"),
    issueMetric(model, "acne", "痘痘狀態"),
    {
      key: "stability",
      label: "穩定性",
      value: adjacentDifferences.length >= 3 ? score((1 - mean(adjacentDifferences) / 4) * 100) : null,
      description: adjacentDifferences.length >= 3
        ? `依 ${adjacentDifferences.length} 組同部位、同問題的相鄰日期級差換算；日間差異越小，分數越高。`
        : "至少需要 3 組同部位、同問題的相鄰日期分級，缺值日期不連接。",
    },
    {
      key: "improvement",
      label: "改善趨勢",
      value: improvementValues.length ? score(mean(improvementValues)) : null,
      description: improvementValues.length
        ? `依 ${improvementValues.length} 組各有至少 3 天有效分級的部位與問題，首末變化等權換算；持平為 50 分。`
        : "同一部位、同一問題至少需 3 天有效分級，才比較首次與最近一次程度。",
    },
    {
      key: "maintenance",
      label: "日常維持",
      value: focusDays.length >= 4 ? score(focusDays.filter(point => point.value <= 2).length / focusDays.length * 100) : null,
      description: focusDays.length >= 4
        ? `依主要觀察項目 ${focusDays.length} 天有效分級中，程度不高於 2 級的天數比例換算。`
        : "主要觀察項目至少需 4 天有效分級；未記錄日期不算低程度日。",
    },
  ];
}

export function movingAverage(values: ChartValue[], windowSize = 3): ChartValue[] {
  if (!Number.isInteger(windowSize) || windowSize < 1) {
    throw new RangeError("windowSize must be a positive integer.");
  }
  return values.map((point, index) => {
    if (index < windowSize - 1) return { date: point.date, value: null };
    let total = 0;
    let previousDay: number | null = null;
    for (let cursor = index - windowSize + 1; cursor <= index; cursor += 1) {
      const entry = values[cursor];
      const day = calendarIndex(entry.date);
      if (day === null || !finiteNumber(entry.value) || (previousDay !== null && day - previousDay !== 1)) {
        return { date: point.date, value: null };
      }
      total += entry.value;
      previousDay = day;
    }
    return { date: point.date, value: total / windowSize };
  });
}
