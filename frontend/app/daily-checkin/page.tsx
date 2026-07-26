"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { DoctorSticker } from "@/components/Illustrations";
import { Icon } from "@/components/Icon";
import { PageHeader } from "@/components/PageHeader";
import { submitDailyCheckin } from "@/lib/api";
import { readLocal, writeLocal } from "@/lib/storage";

const defaultDays = [true, true, false, false, false, false, false, false, false, false, false, false, false, false];

export default function DailyCheckinPage() {
  const [days, setDays] = useState(defaultDays);
  const [checking, setChecking] = useState(false);
  const [message, setMessage] = useState("");

  useEffect(() => setDays(readLocal("blink-checkin-days", defaultDays)), []);
  const completed = days.filter(Boolean).length;

  async function checkIn() {
    const nextIndex = days.findIndex((day) => !day);
    if (nextIndex < 0) {
      setMessage("14 天已經全部完成囉！");
      return;
    }
    setChecking(true);
    try {
      await submitDailyCheckin();
      const next = days.map((day, index) => index === nextIndex ? true : day);
      setDays(next);
      writeLocal("blink-checkin-days", next);
      setMessage(`第 ${nextIndex + 1} 天簽到成功，獲得 10P ♡`);
    } catch {
      setMessage("簽到失敗，請稍後再試。");
    } finally {
      setChecking(false);
    }
  }

  return (
    <div className="content-wrap daily-page">
      <PageHeader eyebrow="DAILY BEAUTY" title="每日簽到集點卡" description="每天簽到領點數，連續簽到解鎖更多獎勵及功能。"/>

      <section className="retro-frame checkin-card">
        <div className="points-ticket"><span>我的點數</span><strong>{completed * 10}P</strong></div>
        <div className="stamp-grid">
          {days.map((done, index) => (
            <div className={`stamp-item ${done ? "done" : ""}`} key={index}>
              <span>第{index + 1}天</span>
              <b>{done ? "★" : "☆"}</b>
            </div>
          ))}
        </div>
        <button className="glossy-primary checkin-button" onClick={checkIn} disabled={checking}>{checking ? "簽到中…" : "今日簽到"}</button>
        {message ? <p className="inline-notice">{message}</p> : null}
      </section>

      <section className="magazine-card lavender-card">
        <div className="magazine-icon"><Icon name="sparkle"/></div>
        <div><span>每日美妝小知識</span><h2>保養不是步驟越多越好，而是越適合自己越好。</h2><p>從清潔、保濕與防曬開始，建立能長期維持的基礎習慣。</p></div>
      </section>

      <section className="magazine-card coffee-card">
        <DoctorSticker/>
        <div><span>皮膚科醫師建議</span><h2>最近有肌膚問題嗎？先記錄症狀與持續時間。</h2><p>點擊後可進入膚況諮詢，整理部位、程度與目前使用產品。</p></div>
        <Link href="/skin-consult" className="outline-button">開始諮詢 <Icon name="arrow"/></Link>
      </section>
    </div>
  );
}
