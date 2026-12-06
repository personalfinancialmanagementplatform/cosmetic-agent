"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { format, parseISO, subDays } from "date-fns";
import type { DateRange } from "react-day-picker";
import { useEffect, useMemo, useRef, useState } from "react";

import { Icon } from "@/components/Icon";
import { OverallSkinDiary } from "@/components/OverallSkinDiary";
import { SkinWellnessReport, type WeeklyAnalysis } from "@/components/SkinWellnessReport";
import { getWeeklySkinAnalysis } from "@/lib/weekly-analysis-api";
import { getCurrentAuthIdentity } from "@/lib/auth-client";
import {
  getCurrentSkinReport,
  getSkinReportRecommendations,
  SkinTrackingApiError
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
  const router = useRouter();
  const [reloadKey, setReloadKey] = useState(0);
  const reading = useRef(true);
  const [analysisRequest, setAnalysisRequest] = useState<{ key: string; payload: SkinReportResponse } | null>(null);
  const [analysisState, setAnalysisState] = useState<{
    request: { key: string };
    result?: WeeklyAnalysis;
    error?: string;
  } | null>(null);
  const [payload, setPayload] = useState<SkinReportResponse | null>(null);
  const [selectedRange, setSelectedRange] = useState<DateRange | undefined>();
  const [resolvedUserId, setResolvedUserId] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [recommendationState, setRecommendationState] = useState<{
    key: string; data: SkinRecommendationsResponse | null; loading: boolean;
  } | null>(null);

  useEffect(() => {
    let active = true;
    reading.current = true;
    setLoading(true);
    setError("");
    setPayload(null);
    setResolvedUserId("");
    setSelectedRange(undefined);
    setAnalysisRequest(null);
    setAnalysisState(null);
    const login = () => router.replace(`/login?next=${encodeURIComponent(`/skin-report/${mode}`)}`);
    void getCurrentAuthIdentity({ force: reloadKey > 0 })
      .then(async (identity) => {
        if (!active) return;
        if (!identity?.userId) { login(); return; }
        const result = await getCurrentSkinReport(35, undefined, identity.userId, { force: reloadKey > 0 });
        if (!active) return;
        setResolvedUserId(identity.userId);
        setPayload(result);
        if (mode === "care") {
          const requested = new URLSearchParams(window.location.search).get("date");
          const candidate = requested ? parseISO(requested) : null;
          const latest = result.records.map(record => record.date).sort().at(-1);
          const end = candidate && !Number.isNaN(candidate.getTime()) &&
            format(candidate, "yyyy-MM-dd") === requested ? candidate : latest ? parseISO(latest) : new Date();
          setSelectedRange({ from: subDays(end, 6), to: end });
        }
      })
      .catch((reason) => {
        if (!active) return;
        if (reason instanceof SkinTrackingApiError && (reason.status === 401 || reason.status === 403)) {
          login();
          return;
        }
        setError("目前無法載入膚況資料。你的紀錄仍會保留，可以重新讀取。");
      })
      .finally(() => {
        if (active) { reading.current = false; setLoading(false); }
      });
    return () => { active = false; };
  }, [mode, reloadKey, router]);

  function retryReport() {
    if (reading.current) return;
    reading.current = true;
    setReloadKey(value => value + 1);
  }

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

  // Scope rendered candidates to their owner/range before effects run.
  const recommendationKey = JSON.stringify([mode, resolvedUserId, rangeFrom, rangeTo, reloadKey]);
  const canRecommend = mode === "care" && !!resolvedUserId && !!rangeFrom && !!rangeTo && selectedSkinRecords.length > 0;
  const recommendations = canRecommend && recommendationState?.key === recommendationKey ? recommendationState.data : null;
  const recommendationsLoading = canRecommend && (recommendationState?.key !== recommendationKey || recommendationState.loading);

  useEffect(() => {
    if (!canRecommend || !rangeFrom || !rangeTo) return;
    let active = true;
    setRecommendationState({ key: recommendationKey, data: null, loading: true });
    void getSkinReportRecommendations(14, 3, undefined, resolvedUserId, {
      from: rangeFrom, to: rangeTo
    }, { force: reloadKey > 0 })
      .then((data) => {
        if (active) setRecommendationState({ key: recommendationKey, data, loading: false });
      })
      .catch(() => {
        if (active) setRecommendationState({ key: recommendationKey, loading: false, data: {
          basis: `依 ${rangeFrom}～${rangeTo} 的膚況紀錄。`, products: [], excluded_ingredients: [],
          message: "商品資料暫時無法讀取，稍後重新整理即可再試。"
        }});
      });
    return () => { active = false; };
  }, [canRecommend, recommendationKey, resolvedUserId, rangeFrom, rangeTo, reloadKey]);

  const analysisKey = JSON.stringify([resolvedUserId, rangeFrom, rangeTo]);
  const currentRequest = analysisRequest?.key === analysisKey && analysisRequest.payload === payload ? analysisRequest : null;
  const currentAnalysis = analysisState?.request === currentRequest ? analysisState : null;

  useEffect(() => {
    if (mode !== "care" || !currentRequest || !rangeFrom || !rangeTo || !resolvedUserId) return;
    const controller = new AbortController();
    void getWeeklySkinAnalysis(rangeFrom, rangeTo, controller.signal)
      .then(result => {
        if (!controller.signal.aborted) setAnalysisState({ request: currentRequest, result });
      })
      .catch(() => {
        if (!controller.signal.aborted) setAnalysisState({
          request: currentRequest,
          error: "AI 分析暫時無法取得，紀錄與趨勢仍可查看。",
        });
      });
    return () => controller.abort();
  }, [mode, currentRequest, rangeFrom, rangeTo, resolvedUserId]);

  function changeWeek(range: DateRange) {
    setAnalysisRequest(null);
    setSelectedRange(range);
    if (!range.from) return;
    const url = new URL(window.location.href);
    url.searchParams.set("date", format(range.to ?? range.from, "yyyy-MM-dd"));
    window.history.replaceState(null, "", url);
  }

  return (
    <div className={`content-wrap report-page report-detail-page${mode === "care" ? " wellness-page" : " report-history-page"}`}>
      <header className="report-subpage-nav">
        <Link href="/skin-report" aria-label="返回膚況分析總覽">
          <Icon name="arrow" />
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
          <button type="button" onClick={retryReport}>重新讀取膚況資料</button>
        </section>
      ) : payload && mode === "care" && selectedRange?.from ? (
        <SkinWellnessReport
          records={payload.records}
          range={selectedRange}
          onRangeChange={changeWeek}
          recommendations={recommendations}
          recommendationsLoading={recommendationsLoading}
          analysis={currentAnalysis?.result}
          analysisError={currentAnalysis?.error}
          analysisLoading={Boolean(currentRequest && !currentAnalysis)}
          onRetryAnalysis={() => setAnalysisRequest({ key: analysisKey, payload })}
        />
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
