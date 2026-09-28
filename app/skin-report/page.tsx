"use client";

import Link from "next/link";
import { format } from "date-fns";
import type { DateRange } from "react-day-picker";
import { useEffect, useMemo, useState } from "react";

import { FaceMap } from "@/components/FaceMap";
import { Icon } from "@/components/Icon";
import { OverallSkinDiary } from "@/components/OverallSkinDiary";
import { PageHeader } from "@/components/PageHeader";
import {
  getCurrentSkinReport,
  getSkinReportRecommendations,
  SkinTrackingApiError
} from "@/lib/skin-tracking-api";
import {
  buildHistoryRecords,
  buildRegionMapTags,
  buildRegionSummaries,
  buildSelectedRangeCareTips
} from "@/lib/skin-report";
import { resolveCurrentUserId } from "@/lib/auth-client";
import type {
  FaceRegion,
  SkinRecommendationsResponse,
  SkinReportResponse
} from "@/types/skin-tracking";

type ReportErrorInfo = {
  status: number;
  title: string;
  message: string;
};

function reportErrorMessage(error: unknown): ReportErrorInfo {
  if (error instanceof SkinTrackingApiError) {
    if (error.status === 401 || error.status === 403) {
      return {
        status: error.status,
        title: "登入後就能查看你的膚況報告",
        message: "正式網站不會沿用 localhost 的登入資料；登入同一個 BLINK AI 帳號後，就能安全讀取你的紀錄。"
      };
    }
    if (error.status === 408) {
      return {
        status: error.status,
        title: "這次整理花得比較久",
        message: "我們已停止持續等待，請重新整理一次；你的原始膚況紀錄不會因此遺失。"
      };
    }
    if (error.status === 503) {
      return {
        status: error.status,
        title: "膚況分析服務暫時忙碌",
        message: "請稍後再試，你已儲存的紀錄仍然會保留。"
      };
    }
  }
  return {
    status: 0,
    title: "目前無法顯示膚況報告",
    message: "網路或服務可能短暫不穩定，請重新整理一次。"
  };
}

function compactRecentRecord(items: string[]): string {
  const cleaned = items.map((item) => item.trim()).filter(Boolean);
  const severityItems = cleaned.filter(
    (item) => item.includes("程度"),
  );
  const candidates = severityItems.length > 0 ? severityItems : cleaned;
  const summaries = Array.from(
    new Set(
      candidates.map((item) => {
        let text = item;
        if (text.startsWith("[")) {
          const closingBracket = text.indexOf("]");
          if (closingBracket >= 0) text = text.slice(closingBracket + 1).trim();
        }
        text = text.replace("，程度 ", "，程度");
        while (text.endsWith("。") || text.endsWith(".")) text = text.slice(0, -1);
        return text.trim();
      }),
    ),
  ).filter(Boolean);
  const summary = summaries.slice(0, 2).join("、");
  return summary.length > 32 ? summary.slice(0, 32) + "…" : summary;
}

const REPORT_ACCESS_ALWAYS_ENABLED = true;

export default function SkinReportPage() {
  const [selectedRegion, setSelectedRegion] = useState<FaceRegion>("t_zone");
  const [payload, setPayload] = useState<SkinReportResponse | null>(null);
  const [selectedRange, setSelectedRange] = useState<DateRange | undefined>(undefined);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<ReportErrorInfo | null>(null);
  const [reloadKey, setReloadKey] = useState(0);
  const [recommendations, setRecommendations] =
    useState<SkinRecommendationsResponse | null>(null);
  const [recommendationsLoading, setRecommendationsLoading] = useState(false);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError(null);
void resolveCurrentUserId().then((userId) => getCurrentSkinReport(14, undefined, userId))
      .then((result) => {
        if (!active) return;
        setSelectedRange(undefined);
        setPayload(result);
        if (result.report?.worst_zone) setSelectedRegion(result.report.worst_zone);
      })
      .catch((reason) => {
        if (active) setError(reportErrorMessage(reason));
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [reloadKey]);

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

  useEffect(() => {
    if (!payload || !rangeFrom || !rangeTo || selectedSkinRecords.length === 0) {
      setRecommendations(null);
      setRecommendationsLoading(false);
      return;
    }

    let active = true;
    setRecommendations(null);
    setRecommendationsLoading(true);
    void resolveCurrentUserId()
      .then((userId) =>
        getSkinReportRecommendations(14, 3, undefined, userId, {
          from: rangeFrom,
          to: rangeTo
        })
      )
      .then((result) => {
        if (active) setRecommendations(result);
      })
      .catch(() => {
        if (active) {
          setRecommendations({
            basis: "依 " + rangeFrom + "～" + rangeTo + " 的膚況紀錄。",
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
  }, [payload, rangeFrom, rangeTo, selectedSkinRecords.length]);

  const summaries = useMemo(
    () => (payload ? buildRegionSummaries(payload) : []),
    [payload]
  );
  const historyRecords = useMemo(
    () => buildHistoryRecords(payload?.records ?? []),
    [payload]
  );
  const selectedMapTags = useMemo(() => {
    return buildRegionMapTags(payload?.records ?? [], selectedRegion, 4);
  }, [payload, selectedRegion]);
  const careTips = useMemo(
    () => buildSelectedRangeCareTips(selectedSkinRecords),
    [selectedSkinRecords]
  );
  const selectedSummary =
    summaries.find((summary) => summary.region === selectedRegion) ?? summaries[0];

  function handleRecordDetailClick() {
    document.getElementById("overall-skin-history")?.scrollIntoView({
      behavior: "smooth",
      block: "start"
    });
  }

  return (
    <div className="content-wrap report-page">
      <PageHeader
        eyebrow="SKIN DIARY"
        title="膚況分析報告"
        description="分析內容直接來自你已確認並儲存的膚況紀錄。"
      />

      {loading ? (
        <section className="retro-frame zone-record-panel" aria-live="polite">
          <h2>正在讀取膚況紀錄…</h2>
        </section>
      ) : error ? (
        <section className="retro-frame zone-record-panel" role="alert">
          <h2>{error.title}</h2>
          <p>{error.message}</p>
          <div className="report-status-actions">
            {error.status === 401 || error.status === 403 ? (
              <Link className="glossy-primary" href="/login">
                前往登入
              </Link>
            ) : (
              <button
                className="glossy-primary"
                type="button"
                onClick={() => setReloadKey((value) => value + 1)}
              >
                重新整理報告
              </button>
            )}
          </div>
        </section>
      ) : payload && !payload.report && !REPORT_ACCESS_ALWAYS_ENABLED ? (
        <>
          <section className="retro-frame zone-record-panel">
            <span className="section-tab lavender">REPORT STATUS</span>
            <h2>再記錄 {payload.eligibility.days_needed} 天即可產生分析報告</h2>
            <p>
              目前連續 {payload.eligibility.consecutive_days} 天；未達五天前只顯示原始紀錄，
              不提前推測趨勢。
            </p>
          </section>
          <OverallSkinDiary records={historyRecords} careTips={[]} />
        </>
      ) : (payload?.report || REPORT_ACCESS_ALWAYS_ENABLED) && selectedSummary ? (
        <>
          <section className="report-hero-grid report-zone-layout">
            <div className="retro-frame face-report-card">
              <span className="section-tab">近期臉部地圖</span>
              <div className="report-face-map-wrap">
                <FaceMap selected={selectedRegion} onSelect={setSelectedRegion} compact />
              </div>
              {selectedMapTags.length > 0 ? (
                <div className="report-map-tags" aria-label="臉部地圖標籤">
                  {selectedMapTags.map((tag) => (
                    <span className="report-map-tag" key={tag.key}>
                       {tag.subregionLabel ? <strong>{tag.subregionLabel}</strong> : null}
                      <span>{tag.displayName}</span>
                    </span>
                  ))}
                </div>
              ) : null}
              <p className="report-face-hint">點擊臉部區塊即可查看真實紀錄統計～</p>
              <div className="report-region-switches">
                {summaries.map((summary) => (
                  <button
                    key={summary.region}
                    type="button"
                    className={selectedRegion === summary.region ? "active" : ""}
                    onClick={() => setSelectedRegion(summary.region)}
                  >
                    {summary.name}
                  </button>
                ))}
              </div>
            </div>

            <div className="retro-frame zone-record-panel">
              <span className="section-tab lavender">ZONE RECORD</span>
              <div className="zone-record-heading">
                <div className="zone-record-name">
                  <h2>{selectedSummary.name}</h2>
                  <p>{selectedSummary.subtitle}</p>
                </div>
                <div className="zone-status-wrap">
                  <span className="zone-status-pill"><i />{selectedSummary.status}</span>
                  <small>{selectedSummary.statusReason}</small>
                </div>
              </div>

              <div className="zone-diary-content">
                <section className="zone-diary-card primary">
                  <div className="zone-diary-icon">
                      <img
                          src="/warning.png"
                          alt=""
                          aria-hidden="true"
                          className="zone-warning-icon-image"/>
                  </div>
                  <div className="zone-diary-copy">
                    <h3>最常出現的膚況</h3>
                    <strong>{selectedSummary.mainCondition}</strong>
                  </div>
                  <div className="record-count-cloud">
                    <span>{selectedSummary.recordCount}<b>次</b></span>
                    <small>記錄次數</small>
                  </div>
                </section>

                <section className="zone-diary-card weekly">
                  <div className="zone-diary-card-head">
                    <div className="zone-diary-title">
                      <span className="zone-diary-icon"><Icon name="calendar" /></span>
                      <div>
                        <h3>近期紀錄</h3>
                        <strong>共記錄 {selectedSummary.weeklyDays} 天</strong>
                        <p>{selectedSummary.encouragement}</p>
                      </div>
                    </div>
                    <button type="button" className="record-detail-button" onClick={handleRecordDetailClick}>
                      查看紀錄細節 <Icon name="arrow" />
                    </button>
                  </div>

                  <div className="weekly-record-columns">
                    {selectedSummary.recentRecords.length > 0 ? (
                      [...selectedSummary.recentRecords]
                          .sort((left, right) => left.date.localeCompare(right.date))
                          .map((record) => (
                        <article key={`${record.date}-${record.weekDay}`}>
                          <div className="weekly-record-column-date">
                            <time>{record.date}</time><span>（{record.weekDay}）</span>
                          </div>
                          <div className="weekly-record-count"><i />{record.items.length} 項狀況紀錄</div>
                          <p className="weekly-record-summary">{compactRecentRecord(record.items)}</p>
                        </article>
                      ))
                    ) : (
                      <p>這個區域目前沒有紀錄。</p>
                    )}
                  </div>
                </section>

              </div>
            </div>
          </section>

          <OverallSkinDiary
            records={historyRecords}
            careTips={careTips}
            onRangeChange={setSelectedRange}
            recommendations={recommendations}
            recommendationsLoading={recommendationsLoading}
          />
        </>
      ) : null}
    </div>
  );
}
