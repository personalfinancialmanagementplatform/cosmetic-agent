import type { FaceRegion, SkinTrackingRecord } from "@/types/skin-tracking";
import { calendarDay, ISSUES, ZONES } from "./skin-wellness";

export const REPORT_POLICY = "BLINK tracking-v1";
export const MIN_DAYS = 3;
const mean = (values: number[]) =>
  values.reduce((sum, n) => sum + n, 0) / values.length;
const round = (n: number) => Math.round(n * 10) / 10;
const dateValid = (value: string) =>
  /^\d{4}-\d{2}-\d{2}$/.test(value) &&
  Number.isFinite(Date.parse(value)) &&
  new Date(value).toISOString().slice(0, 10) === value;
const severityValid = (value: number | null): value is number =>
  typeof value === "number" &&
  Number.isFinite(value) &&
  value >= 1 &&
  value <= 5;

export function buildReportScores(records: SkinTrackingRecord[], end: string, periodDays = 7) {
  if (!dateValid(end)) throw new Error("Invalid report date");
  if (![7, 14, 30].includes(periodDays)) throw new Error("Invalid report period");
  const dates = Array.from({ length: periodDays }, (_, i) => calendarDay(end, i + 1 - periodDays));
  const priorDates = dates.map((date) => calendarDay(date, -periodDays));
  const byId = new Map<string, SkinTrackingRecord>();
  const conflicts = new Set<string>();
  for (const record of records) {
    if (
      !record.record_id ||
      !dateValid(record.date) ||
      !record.zone ||
      !(record.zone in ZONES)
    )
      continue;
    const previous = byId.get(record.record_id);
    if (
      previous &&
      [
        "date",
        "zone",
        "issue",
        "severity",
        "record_status",
        "stability_source",
      ].some(
        (key) =>
          previous[key as keyof SkinTrackingRecord] !==
          record[key as keyof SkinTrackingRecord],
      )
    )
      conflicts.add(record.record_id);
    byId.set(record.record_id, record);
  }
  const valid = [...byId.values()].filter(
    (record) => !conflicts.has(record.record_id),
  );
  const zones = (Object.keys(ZONES) as FaceRegion[]).map((zone) => {
    const entries = valid.filter((record) => record.zone === zone);
    const points = dates.map((date) => {
      const day = entries.filter((record) => record.date === date);
      const symptoms = day.filter(
        (record) => record.record_status !== "stable",
      );
      const stable = day.some(
        (record) =>
          record.record_status === "stable" &&
          ["user_reported", "agent_confirmed"].includes(
            record.stability_source ?? "",
          ),
      );
      const issues = [...new Set(symptoms.map((record) => record.issue))];
      const incomplete = symptoms.some(
        (record) => !record.issue || !severityValid(record.severity),
      );
      const averages = issues.map((issue) =>
        mean(
          symptoms
            .filter((record) => record.issue === issue)
            .map((record) => record.severity as number),
        ),
      );
      const value = incomplete
        ? null
        : averages.length
          ? Math.max(...averages) * 20
          : stable
            ? 0
            : null;
      return {
        date,
        value,
        records: day,
        reason: incomplete
          ? "有未分級紀錄，本日不計分"
          : value === 0
            ? "明確回報穩定"
            : value === null
              ? "沒有有效紀錄"
              : "各問題同日平均後，取最高程度 × 20",
      };
    });
    const observed = points.filter(
      (p): p is typeof p & { value: number } => p.value !== null,
    );
    const trends = [
      ...new Set(
        entries
          .filter(
            (r) =>
              r.record_status !== "stable" && r.issue && r.issue !== "other",
          )
          .map((r) => r.issue!),
      ),
    ]
      .map((issue) => {
        const sample = (days: string[]) =>
          days.flatMap((date) => {
            const observations = entries.filter(
              (r) =>
                r.date === date &&
                r.issue === issue &&
                r.record_status !== "stable",
            );
            if (
              !observations.length ||
              observations.some((r) => !severityValid(r.severity))
            )
              return [];
            return [
              {
                date,
                value: mean(observations.map((r) => r.severity as number)) * 20,
                records: observations,
              },
            ];
          });
        const current = sample(dates),
          previous = sample(priorDates);
        const sufficient =
          current.length >= MIN_DAYS && previous.length >= MIN_DAYS;
        return {
          issue,
          label: ISSUES[issue] ?? issue,
          current,
          previous,
          currentMean: current.length
            ? round(mean(current.map((p) => p.value)))
            : null,
          previousMean: previous.length
            ? round(mean(previous.map((p) => p.value)))
            : null,
          delta: sufficient
            ? round(
                mean(current.map((p) => p.value)) -
                  mean(previous.map((p) => p.value)),
              )
            : null,
        };
      })
      .filter((t) => t.current.length || t.previous.length);
    return {
      zone,
      name: ZONES[zone],
      points,
      days: observed.length,
      score:
        observed.length >= MIN_DAYS
          ? round(mean(observed.map((p) => p.value)))
          : null,
      trends,
    };
  });
  const cells = zones.reduce((sum, zone) => sum + zone.days, 0);
  const focus =
    [...zones]
      .filter((z) => z.score !== null)
      .sort((a, b) => b.score! - a.score!)[0] ?? null;
  return {
    version: REPORT_POLICY,
    dates,
    priorDates,
    zones,
    cells,
    expectedCells: periodDays * 4,
    coverage: round((cells / (periodDays * 4)) * 100),
    focus,
    conflicts: conflicts.size,
    demo: valid.some(
      (r) =>
        r.date >= dates[0] &&
        r.date <= end &&
        /DEMO|虛構資料/.test(r.note ?? ""),
    ),
  };
}

export type ReportScores = ReturnType<typeof buildReportScores>;
