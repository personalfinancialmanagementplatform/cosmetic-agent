"use client";

import { useEffect, useMemo, useState } from "react";
import { format, parseISO } from "date-fns";

import { HistoryCard } from "@/components/HistoryCard";
import type { SkinHistoryRecord } from "@/components/HistoryCard";

type HistoryListProps = {
  records: SkinHistoryRecord[];
  careTips: string[];
};

export function HistoryList({
  records,
  careTips
}: HistoryListProps) {
  const [activeDate, setActiveDate] = useState<string>(
    records[0]?.date ?? ""
  );

  /*
    當使用者重新選擇日期區間時，
    自動切換到新區間的第一筆紀錄。
  */
  useEffect(() => {
    setActiveDate(records[0]?.date ?? "");
  }, [records]);

  /*
    找出目前被選取日期所對應的完整紀錄。
    如果找不到，就退回目前資料中的第一筆。
  */
  const activeRecord = useMemo(
    () =>
      records.find((record) => record.date === activeDate) ??
      records[0],
    [activeDate, records]
  );

  /*
    所選日期範圍內沒有任何紀錄時，
    顯示空狀態提示。
  */
  if (!activeRecord) {
    return (
      <div className="history-empty-state">
        <IconPlaceholder />

        <div>
          <h3>這段日期還沒有膚況紀錄</h3>
          <p>請重新選擇有愛心標記的日期。</p>
        </div>
      </div>
    );
  }

  return (
    <div className="history-list-panel">
      {/*
        最上方日期頁籤。
        原始資料使用 yyyy-MM-dd，
        畫面只顯示 MM/dd，避免日期太長造成跑版。
      */}
      <div className="history-date-tabs">
        {records.map((record) => (
          <button
            key={record.date}
            type="button"
            className={
              activeDate === record.date ? "active" : ""
            }
            onClick={() => setActiveDate(record.date)}
          >
            <strong>
              {format(parseISO(record.date), "MM/dd")}
            </strong>

            <span>（{record.weekDay}）</span>
          </button>
        ))}
      </div>

      {/* 顯示目前所選日期的四個臉部區域紀錄 */}
      <HistoryCard record={activeRecord} />

      {/* 顯示所選日期區段的整體保養方向 */}
      <section className="history-care-summary">
        <div className="history-care-heading">
          <span
            className="history-care-icon"
            aria-hidden="true"
          >
            ✦
          </span>

          <div>
            <h3>這段期間的保養方向</h3>
            <p>依照所選日期的整體膚況紀錄整理</p>
          </div>
        </div>

        <div className="history-care-tips">
          {careTips.map((tip) => (
            <p key={tip}>
              <span aria-hidden="true">♡</span>
              {tip}
            </p>
          ))}
        </div>

        <small>
          保養方向僅供日常參考，實際狀況仍以你的膚感、紀錄及專業建議為主。
        </small>
      </section>
    </div>
  );
}

/*
  空狀態使用簡單 CSS 圖形，
  不另外加入不符合目前網站風格的插畫。
*/
function IconPlaceholder() {
  return (
    <span
      className="history-empty-icon"
      aria-hidden="true"
    >
      ♡
    </span>
  );
}