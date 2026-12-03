import { API_ORIGIN } from "@/lib/api-origin";
import type { WeeklyAnalysis } from "@/components/SkinWellnessReport";

export async function getWeeklySkinAnalysis(
  from: string,
  to: string,
  signal: AbortSignal,
): Promise<WeeklyAnalysis> {
  const params = new URLSearchParams({ date_from: from, date_to: to });
  const response = await fetch(`${API_ORIGIN}/api/skin-tracking/reports/analysis?${params}`, {
    credentials: "include",
    cache: "no-store",
    signal: AbortSignal.any([signal, AbortSignal.timeout(65_000)]),
  });
  if (!response.ok) throw new Error("Weekly analysis is unavailable");
  const result = await response.json();
  if (result.date_from !== from || result.date_to !== to || !["ai", "fallback", "insufficient"].includes(result.status)) {
    throw new Error("Weekly analysis period mismatch");
  }
  return result as WeeklyAnalysis;
}
