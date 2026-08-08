"use client";

import { useState } from "react";
import Link from "next/link";

import { FaceMap } from "@/components/FaceMap";
import { Icon } from "@/components/Icon";
import { PageHeader } from "@/components/PageHeader";
import type { FaceRegion } from "@/types";
import { OverallSkinDiary } from "@/components/OverallSkinDiary";

const regionSummary = [
  {
    region: "t_zone" as FaceRegion,
    name: "T 字部位",
    subtitle: "額頭・眉間・鼻子",
    status: "近期反覆",
    statusReason: "近 7 天有 4 天出現出油，最近狀況仍有反覆。",
    mainCondition: "午後出油反覆出現。",
    possibleReason:
      "可能原因：近期天氣較熱、睡眠時間較晚，或清潔後保濕不足。",
    recordCount: 4,
    weeklyDays: 5,
    encouragement: "紀錄得很完整，繼續保持！",
    careTips: [
      "維持溫和清潔，避免因出油而增加洗臉次數。",
      "清潔後仍要補充適量保濕，避免肌膚過度乾燥。",
      "若午後出油特別明顯，可以同步記錄當天氣溫與作息。"
    ],
    recentRecords: [
      {
        date: "07/27",
        weekDay: "六",
        items: ["下午出油較明顯", "鼻翼附近有些黏膩感"]
      },
      {
        date: "07/29",
        weekDay: "一",
        items: ["出油狀況稍微減少", "沒有新增明顯粗糙感"]
      },
      {
        date: "07/30",
        weekDay: "二",
        items: ["午後仍有輕微出油", "清潔後觸感較穩定"]
      }
    ]
  },
  {
    region: "left_cheek" as FaceRegion,
    name: "左臉頰",
    subtitle: "顴骨・臉側",
    status: "整體穩定",
    statusReason: "近 7 天沒有明顯反覆狀況，整體維持穩定。",
    mainCondition: "左臉頰近期大致穩定。",
    possibleReason:
      "可能原因：近期保養方式較固定，沒有同時更換多項產品。",
    recordCount: 1,
    weeklyDays: 4,
    encouragement: "左臉頰狀態佳，美麗可愛～",
    careTips: [
      "繼續維持目前的基礎保濕與溫和清潔。",
      "臉頰皮膚較薄，擦拭與清潔時避免大力摩擦。",
      "新增產品時仍建議先少量分區使用。"
    ],
    recentRecords: [
      {
        date: "07/25",
        weekDay: "四",
        items: ["整體狀態穩定", "沒有明顯泛紅或刺感"]
      },
      {
        date: "07/28",
        weekDay: "日",
        items: ["洗臉後有輕微緊繃", "保濕後很快緩解"]
      },
      {
        date: "07/30",
        weekDay: "二",
        items: ["膚況平穩", "沒有新增不適狀況"]
      }
    ]
  },
  {
    region: "right_cheek" as FaceRegion,
    name: "右臉頰",
    subtitle: "顴骨・臉側",
    status: "需持續觀察",
    statusReason: "近 7 天有 2 天出現泛紅，目前沒有持續加重。",
    mainCondition: "右臉頰偶爾出現泛紅。",
    possibleReason:
      "可能原因：近期曾更換精華，或口罩摩擦時間較長。",
    recordCount: 2,
    weeklyDays: 4,
    encouragement: "已經有穩定紀錄，繼續觀察就好～",
    careTips: [
      "臉頰與眼周皮膚較脆弱，保養時避免反覆摩擦。",
      "新增產品可先局部測試，觀察幾天後再擴大使用。",
      "若泛紅與刺感持續不退，建議先停用近期新增產品。"
    ],
    recentRecords: [
      {
        date: "07/25",
        weekDay: "四",
        items: ["睡醒後右臉頰有些泛紅", "下午自然消退"]
      },
      {
        date: "07/27",
        weekDay: "六",
        items: ["泛紅範圍比前次小", "有短暫刺感"]
      },
      {
        date: "07/30",
        weekDay: "二",
        items: ["沒有新增泛紅", "觸感比前幾天穩定"]
      }
    ]
  },
  {
    region: "chin" as FaceRegion,
    name: "下巴",
    subtitle: "嘴角・下顎線",
    status: "需持續觀察",
    statusReason: "近 7 天有 3 天出現粉刺，最近狀況略有減少。",
    mainCondition: "粉刺反覆出現。",
    possibleReason:
      "可能原因：近期睡眠時間較晚、壓力較大，或正值生理期前後。",
    recordCount: 3,
    weeklyDays: 4,
    encouragement: "繼續保持，加油！💪",
    careTips: [
      "維持溫和清潔，避免因粉刺而過度去角質或反覆觸摸。",
      "可選擇質地清爽、不易造成毛孔負擔的基礎保濕產品。",
      "睡眠、壓力或生理期可能與狀況同時出現，仍要以實際紀錄為依據。"
    ],
    recentRecords: [
      {
        date: "07/27",
        weekDay: "六",
        items: [
          "下巴有內包粉刺與輕微紅腫",
          "靠近下顎線有局部出油"
        ]
      },
      {
        date: "07/29",
        weekDay: "一",
        items: [
          "粉刺數量比前次減少",
          "偶爾泛紅，但沒有持續不適"
        ]
      },
      {
        date: "07/30",
        weekDay: "二",
        items: [
          "只剩一顆小粉刺，沒有新增",
          "出油量減少，觸感較平滑"
        ]
      }
    ]
  }
];

export default function SkinReportPage() {

    /*

    指向下方「整體膚況紀錄」區塊，讓上方按鈕能自動平滑捲動過去。

  */

  const [selectedRegion, setSelectedRegion] =
    useState<FaceRegion>("chin");

  const selectedSummary =
    regionSummary.find((item) => item.region === selectedRegion) ??
    regionSummary[0];

  function handleRecordDetailClick() {
    document
      .getElementById("overall-skin-history")
      ?.scrollIntoView({
        behavior: "smooth",
        block: "start"
      });
  }

  return (
    <div className="content-wrap report-page">
      <PageHeader
        eyebrow="SKIN DIARY"
        title="膚況分析報告"
        description="點擊臉部區域，查看每個部位最近的膚況紀錄。"
      />

      <section className="report-hero-grid report-zone-layout">
        <div className="retro-frame face-report-card">
          <span className="section-tab">本週臉部地圖</span>

          <div className="report-face-map-wrap">
            <FaceMap
              selected={selectedRegion}
              onSelect={setSelectedRegion}
              compact
            />
          </div>

          <p className="report-face-hint">
            點擊臉部區塊即可查看膚況紀錄～
          </p>

          <div className="report-region-switches">
            {regionSummary.map((item) => (
              <button
                key={item.region}
                type="button"
                className={
                  selectedRegion === item.region ? "active" : ""
                }
                onClick={() => setSelectedRegion(item.region)}
              >
                {item.name}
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
              <span className="zone-status-pill">
                <i />
                {selectedSummary.status}
              </span>

              <small>{selectedSummary.statusReason}</small>
            </div>
          </div>

          <div className="zone-diary-content">
            <section className="zone-diary-card primary">
              <div className="zone-diary-icon">
                <Icon name="heart" />
              </div>

              <div className="zone-diary-copy">
                <h3>主要狀態</h3>
                <strong>{selectedSummary.mainCondition}</strong>
                <p>{selectedSummary.possibleReason}</p>

                <small>
                  以上為可能因素，實際狀況仍以你的紀錄與確認內容為主。
                </small>
              </div>

              <div
                className="record-count-cloud"
                aria-label={`目前記錄到 ${selectedSummary.recordCount} 次相關膚況`}
              >
                <span>
                  {selectedSummary.recordCount}
                  <b>次</b>
                </span>
                <small>相關紀錄</small>
              </div>
            </section>

            <section className="zone-diary-card weekly">
              <div className="zone-diary-card-head">
                <div className="zone-diary-title">
                  <span className="zone-diary-icon">
                    <Icon name="calendar" />
                  </span>

                  <div>
                    <h3>本週紀錄</h3>
                    <strong>
                      本週共記錄 {selectedSummary.weeklyDays} 天
                    </strong>
                    <p>{selectedSummary.encouragement}</p>
                  </div>
                </div>

                <button
                  type="button"
                  className="record-detail-button"
                  onClick={handleRecordDetailClick}
                >
                  查看紀錄細節
                  <Icon name="arrow" />
                </button>
              </div>

              <div className="weekly-record-columns">
                {selectedSummary.recentRecords.map((record) => (
                  <article key={`${record.date}-${record.weekDay}`}>
                    <div className="weekly-record-column-date">
                      <time>{record.date}</time>
                      <span>（{record.weekDay}）</span>
                    </div>

                    <div className="weekly-record-count">
                      <i />
                      {record.items.length} 項狀況紀錄
                    </div>

                    <ol>
                      {record.items.map((item) => (
                        <li key={item}>{item}</li>
                      ))}
                    </ol>
                  </article>
                ))}
              </div>
            </section>

            <section className="zone-diary-card care">
              <div className="zone-diary-icon">
                <Icon name="sparkle" />
              </div>

              <div className="zone-diary-copy">
                <h3>這一區可以這樣照顧</h3>

                <div className="zone-care-list">
                  {selectedSummary.careTips.map((tip) => (
                    <p key={tip}>
                      <span>♡</span>
                      {tip}
                    </p>
                  ))}
                </div>
              </div>
            </section>
          </div>
        </div>
      </section>

      {/*
        整體膚況紀錄是獨立 Section。
        使用者需要往下捲動才會看到，
        不會被擠進上方首屏。
      */}
      <OverallSkinDiary/>

      <section className="retro-frame conclusion-card">
        <div className="conclusion-badge">
          <Icon name="sparkle" />
        </div>

        <div>
          <span>綜合評估</span>
          <h2>
            整體維持穩定，部分區域仍有反覆狀況，可以繼續透過每日紀錄觀察。
          </h2>
          <p>
            報告中的可能原因只會使用使用者曾經提過或確認過的內容，不會自行判定。
          </p>
        </div>

        <Link className="glossy-primary" href="/skin-record">
          新增今日紀錄
        </Link>
      </section>
    </div>
  );
}