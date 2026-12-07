import { parseISO, differenceInCalendarDays } from "date-fns";
import type { DateRange } from "react-day-picker";
import { calendarDay } from "./skin-wellness";

export const REPORT_PERIODS = [7, 14, 30] as const;
export function reportToday(now = new Date()): string {
  return new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Taipei", year: "numeric", month: "2-digit", day: "2-digit" }).format(now);
}
export function reportPeriodDays(range: DateRange): number {
  if (!range.from) return 7;
  const days = differenceInCalendarDays(range.to ?? range.from, range.from) + 1;
  return REPORT_PERIODS.some(value => value === days) ? days : 7;
}
export function reportRange(days: number, today = reportToday()): DateRange {
  const period = REPORT_PERIODS.some(value => value === days) ? days : 7;
  return { from: parseISO(calendarDay(today, 1 - period)), to: parseISO(today) };
}
export function rangeLength(from: string, to: string): number {
  return differenceInCalendarDays(parseISO(to), parseISO(from)) + 1;
}
