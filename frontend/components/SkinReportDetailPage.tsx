"use client";

import Link from "next/link";
import { format, parseISO, subDays } from "date-fns";
import type { DateRange } from "react-day-picker";
import { useEffect, useMemo, useState } from "react";

import { Icon } from "@/components/Icon";
import { OverallSkinDiary } from "@/components/OverallSkinDiary";
import { SkinWellnessReport, type WeeklyAnalysis } from "@/components/SkinWellnessReport";
import { getWeeklySkinAnalysis } from "@/lib/weekly-analysis-api";
import { resolveCurrentUserId } from "@/lib/auth-client";
import {
  getCurrentSkinReport,
  getSkinReportRecommendations
} from "@/lib/skin-tracking-api";
import {
  buildHistoryRecords,
  buildSelectedRangeCareTips
} from "@/lib/skin-report";
import type {
  SkinRecommendationsResponse,
  SkinReportResponse
} from "@/types/skin-tracking";

export function SkinReportDetailPage({ mode }: { mode: "history" | "care" }) {
  const [analysisState, setAnalysisState] = useState<{key: string; result: WeeklyAnalysis | null; loading: boolean; error: string}>({key: "", result: null, loading: false, error: ""});
  const [analysisAttempt, setAnalysisAttempt] = useState(0);
  const [payload, setPayload] = useState<SkinReportResponse | null>(null);
  const [selectedRange, setSelectedRange] = useState<DateRange | undefined>();
  const [resolvedUserId, setResolvedUserId] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [recommendations, setRecommendations] =
    useState<SkinRecommendationsResponse | null>(null);
  const [recommendationsLoading, setRecommendationsLoading] = useState(false);

  useEffect(() => {
    let active = true;
    setLoading(true);
    void resolveCurrentUserId()
      .then((userId) => {
        setResolvedUserId(userId);
        return getCurrentSkinReport(35, undefined, userId);
      })
      .then((result) => {
        if (active) {
          setPayload(result);
          if (mode === "care") {
            const requested = new URLSearchParams(window.location.search).get("date");
            const latest = result.records.map(record => record.date).sort().at(-1);
            const candidate = requested ? parseISO(requested) : null; const anchor = candidate && !Number.isNaN(candidate.getTime()) && format(candidate, "yyyy-MM-dd") === requested ? requested! : latest ?? format(new Date(), "yyyy-MM-dd");
            const end = parseISO(anchor);
            setSelectedRange({ from: subDays(end, 6), to: end });
          }
        }
      })
      .catch(() => {
        if (active) setError("目前無法載入膚況資料，請稍後再試。");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [mode]);

  const rangeFrom = selectedRange?.from
    ? format(selectedRange.from, "yyyy-MM-dd")
    : null;
  const rangeTo = selectedRange?.from
    ? format(selectedRange.to ?? selectedRange.from, "yyyy-MM-dd")
    : null;

  const selectedSkinRecords = useMemo(() => {
    if (!payload || !rangeFrom || !rangeTo) return [];
    return payload.records.filter(
      (record) => record.date >= rangeFrom && record.date <= rangeTo
    );
  }, [payload, rangeFrom, rangeTo]);

  const historyRecords = useMemo(
    () => buildHistoryRecords(payload?.records ?? []),
    [payload]
  );
  const careTips = useMemo(
    () => buildSelectedRangeCareTips(selectedSkinRecords),
    [selectedSkinRecords]
  );

  useEffect(() => {
    if (
      mode !== "care" ||
      !resolvedUserId ||
      !rangeFrom ||
      !rangeTo ||
      selectedSkinRecords.length === 0
    ) {
      setRecommendations(null);
      setRecommendationsLoading(false);
      return;
    }

    let active = true;
    setRecommendationsLoading(true);
    void getSkinReportRecommendations(14, 3, undefined, resolvedUserId, {
      from: rangeFrom,
      to: rangeTo
    })
      .then((result) => {
        if (active) setRecommendations(result);
      })
      .catch(() => {
        if (active) {
          setRecommendations({
            basis: `依 ${rangeFrom}～${rangeTo} 的膚況紀錄。`,
            products: [],
            excluded_ingredients: [],
            message: "商品資料暫時無法讀取，稍後重新整理即可再試。"
          });
        }
      })
      .finally(() => {
        if (active) setRecommendationsLoading(false);
      });

    return () => {
      active = false;
    };
  }, [mode, resolvedUserId, rangeFrom, rangeTo, selectedSkinRecords.length]);

  const analysisKey = `${resolvedUserId}:${rangeFrom}:${rangeTo}`;
  useEffect(() => {
    if (mode !== "care" || !resolvedUserId || !rangeFrom || !rangeTo || !selectedSkinRecords.length) {
      setAnalysisState({key: analysisKey, result: null, loading: false, error: ""});
      return;
    }
    const controller = new AbortController();
    setAnalysisState({key: analysisKey, result: null, loading: true, error: ""});
    void getWeeklySkinAnalysis(rangeFrom, rangeTo, controller.signal).then(result => {
      if (!controller.signal.aborted) setAnalysisState({key: analysisKey, result, loading: false, error: ""});
    }).catch(() => {
      if (!controller.signal.aborted) setAnalysisState({key: analysisKey, result: null, loading: false, error: "AI 分析暫時無法取得，紀錄與趨勢仍可查看。請重新分析。"});
    });
    return () => controller.abort();
  }, [mode, resolvedUserId, rangeFrom, rangeTo, selectedSkinRecords.length, analysisKey, analysisAttempt]);

  function changeWeek(range: DateRange) {
    setSelectedRange(range);
    if (range.from) {
      const url = new URL(window.location.href);
      url.searchParams.set("date", format(range.to ?? range.from, "yyyy-MM-dd"));
      window.history.replaceState(null, "", url.toString());
    }
  }

  return (
    <div className={"content-wrap report-page report-detail-page" + (mode === "care" ? " wellness-page" : "")}>
      <header className="report-subpage-nav">
        <Link href="/skin-report" aria-label="返回膚況分析總覽" style={{ display: "inline-flex", alignItems: "center", gap: 8, fontSize: 14, lineHeight: 1.5 }}>
          <Icon name="arrow" width={18} height={18} style={{ width: 18, height: 18, flexShrink: 0, transform: "rotate(180deg)" }} aria-hidden="true" />
          <span>返回總覽</span>
        </Link>
      </header>

      {loading ? (
        <section className="report-detail-state" aria-live="polite">
          <span className="report-detail-spinner" />
          <p>正在整理你的膚況資料…</p>
        </section>
      ) : error ? (
        <section className="report-detail-state" role="alert">
          <p>{error}</p>
        </section>
      ) : payload && mode === "care" && selectedRange?.from ? (
        <SkinWellnessReport records={payload.records} range={selectedRange} onRangeChange={changeWeek} recommendations={recommendations} recommendationsLoading={recommendationsLoading}
          analysis={analysisState.key === analysisKey ? analysisState.result : null}
          analysisLoading={Boolean(selectedSkinRecords.length) && (analysisState.key !== analysisKey || analysisState.loading)}
          analysisError={analysisState.key === analysisKey ? analysisState.error : ""}
          onRetryAnalysis={() => setAnalysisAttempt(value => value + 1)} />
      ) : payload ? (
        <OverallSkinDiary
          mode={mode}
          records={historyRecords}
          careTips={careTips}
          onRangeChange={setSelectedRange}
          recommendations={recommendations}
          recommendationsLoading={recommendationsLoading}
        />
      ) : null}
    </div>
  );
}
