"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { format } from "date-fns";
import type { DateRange } from "react-day-picker";
import { useEffect, useMemo, useRef, useState } from "react";

import { reportRange, reportPeriodDays } from "@/lib/skin-report-period";
import { Icon } from "@/components/Icon";
import { OverallSkinDiary } from "@/components/OverallSkinDiary";
import { SkinWellnessReport, type WeeklyAnalysis } from "@/components/SkinWellnessReport";
import { getWeeklySkinAnalysis } from "@/lib/weekly-analysis-api";
import { getCurrentAuthIdentity } from "@/lib/auth-client";
import {
  getCurrentSkinReport,
  SkinTrackingApiError
} from "@/lib/skin-tracking-api";
import {
  buildHistoryRecords,
  buildSelectedRangeCareTips
} from "@/lib/skin-report";
import type {
  SkinReportResponse
} from "@/types/skin-tracking";

export function SkinReportDetailPage({ mode }: { mode: "history" | "care" }) {
  const router = useRouter();
  const [reloadKey, setReloadKey] = useState(0);
  const reading = useRef(true);
  const [analysisState, setAnalysisState] = useState<{ key: string; result?: WeeklyAnalysis; error?: string } | null>(null);
  const [payload, setPayload] = useState<SkinReportResponse | null>(null);
  const [selectedRange, setSelectedRange] = useState<DateRange | undefined>();
  const [resolvedUserId, setResolvedUserId] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    reading.current = true;
    setLoading(true);
    setError("");
    setPayload(null);
    setResolvedUserId("");
    setSelectedRange(undefined);
    setAnalysisState(null);
    const login = () => router.replace(`/login?next=${encodeURIComponent(`/skin-report/${mode}`)}`);
    void getCurrentAuthIdentity({ force: reloadKey > 0 })
      .then(async (identity) => {
        if (!active) return;
        if (!identity?.userId) { login(); return; }
        const result = await getCurrentSkinReport(mode === "care" ? 60 : 35, undefined, identity.userId, { force: reloadKey > 0 });
        if (!active) return;
        setResolvedUserId(identity.userId);
        setPayload(result);
        if (mode === "care") {
          const days = Number(new URLSearchParams(window.location.search).get("days") || 7);
          setSelectedRange(reportRange(days));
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

  const analysisKey = JSON.stringify([mode, resolvedUserId, rangeFrom, rangeTo, reloadKey]);
  const currentAnalysis = analysisState?.key === analysisKey ? analysisState : null;
  const canAnalyze = mode === "care" && !!resolvedUserId && !!rangeFrom && !!rangeTo && selectedSkinRecords.length > 0;
  useEffect(() => {
    if (!canAnalyze || !rangeFrom || !rangeTo || !resolvedUserId) return;
    let active = true;
    const controller = new AbortController();
    void getWeeklySkinAnalysis(rangeFrom, rangeTo, controller.signal)
      .then(result => { if (active) setAnalysisState({ key: analysisKey, result }); })
      .catch(() => { if (active) setAnalysisState({ key: analysisKey, error: " AI 暫時無法取得，先顯示紀錄解讀。" }); });
    return () => { active = false; controller.abort(); };
  }, [canAnalyze, analysisKey, rangeFrom, rangeTo, resolvedUserId]);

  function changeWeek(range: DateRange) {
    const days = reportPeriodDays(range);
    setSelectedRange(reportRange(days));
    const url = new URL(window.location.href);
    url.searchParams.delete("date");
    url.searchParams.set("days", String(days));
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
          recommendations={null}
          recommendationsLoading={false}
          analysis={currentAnalysis?.result}
          analysisError={currentAnalysis?.error}
          analysisLoading={canAnalyze && !currentAnalysis}
        />
      ) : payload ? (
        <OverallSkinDiary
          mode={mode}
          records={historyRecords}
          careTips={careTips}
          onRangeChange={setSelectedRange}
          recommendations={null}
          recommendationsLoading={false}
        />
      ) : null}
    </div>
  );
}
