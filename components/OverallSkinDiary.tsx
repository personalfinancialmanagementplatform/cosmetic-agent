"use client";

import { useEffect, useMemo, useState } from "react";
import type { DateRange } from "react-day-picker";
import { isWithinInterval, parseISO } from "date-fns";

import Calendar from "@/components/Calendar";
import {
  HistoryCareSummary,
  HistoryList
} from "@/components/HistoryList";
import type { SkinHistoryRecord } from "@/components/HistoryCard";
import type { SkinRecommendationsResponse } from "@/types/skin-tracking";

type OverallSkinDiaryProps = {
  records: SkinHistoryRecord[];
  careTips: string[];
  onRangeChange?: (range: DateRange | undefined) => void;
  recommendations?: SkinRecommendationsResponse | null;
  recommendationsLoading?: boolean;
};

function defaultRange(records: SkinHistoryRecord[]): DateRange | undefined {
  const dates = records.map((record) => parseISO(record.date)).sort((a, b) => a.getTime() - b.getTime());
  if (dates.length === 0) return undefined;
  return {
    from: dates[Math.max(0, dates.length - 5)],
    to: dates[dates.length - 1]
  };
}

export function OverallSkinDiary({
  records,
  careTips,
  onRangeChange,
  recommendations = null,
  recommendationsLoading = false
}: OverallSkinDiaryProps) {
  const [selectedRange, setSelectedRange] = useState<DateRange | undefined>(() =>
    defaultRange(records)
  );

  useEffect(() => {
    const range = defaultRange(records);
    setSelectedRange(range);
    onRangeChange?.(range);
  }, [records, onRangeChange]);

  const recordDates = useMemo(
    () => records.map((record) => parseISO(record.date)),
    [records]
  );

  const selectedRecords = useMemo(() => {
    if (!selectedRange?.from) return [];
    const rangeEnd = selectedRange.to ?? selectedRange.from;
    return records.filter((record) =>
      isWithinInterval(parseISO(record.date), {
        start: selectedRange.from as Date,
        end: rangeEnd
      })
    );
  }, [records, selectedRange]);

  return (
    <section id="overall-skin-history" className="retro-frame overall-skin-diary">
      <span className="section-tab lavender">SKIN HISTORY</span>
      <div className="overall-diary-heading">
        <div>
          <h2>整體膚況紀錄</h2>
          <p>選擇 1～5 天的日期區段，查看每天四個臉部區域的完整紀錄。</p>
        </div>
      </div>

      <div className="overall-diary-layout">
        <aside className="overall-calendar-panel">
          <Calendar
            selectedRange={selectedRange}
            recordDates={recordDates}
            onRangeChange={(range) => {
              setSelectedRange(range);
              onRangeChange?.(range);
            }}
          />
        </aside>
        <HistoryList
          records={selectedRecords}
        />
      </div>

      {selectedRecords.length > 0 ? (
        <>
          <div className="overall-diary-divider" aria-hidden="true" />
          <HistoryCareSummary
            careTips={careTips}
            recommendations={recommendations}
            recommendationsLoading={recommendationsLoading}
          />
        </>
      ) : null}
    </section>
  );
}
