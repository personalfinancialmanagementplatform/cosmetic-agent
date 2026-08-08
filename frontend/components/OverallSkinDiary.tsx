"use client";

import { useMemo, useState } from "react";
import type { DateRange } from "react-day-picker";
import {
  isWithinInterval,
  parseISO
} from "date-fns";

import Calendar from "@/components/Calendar";
import { HistoryList } from "@/components/HistoryList";
import type { SkinHistoryRecord } from "@/components/HistoryCard";

/*
  暫時使用前端假資料。
  未來接後端時，只要把這個陣列替換成 API 回傳資料，
  Calendar 與 HistoryList 的畫面結構不需要重寫。
*/
const mockHistoryRecords: SkinHistoryRecord[] = [
  {
    date: "2026-07-26",
    weekDay: "日",
    regions: [
      {
        region: "t_zone",
        name: "T 字部位",
        subtitle: "額頭・眉間・鼻子",
        isStable: false,
        issues: [
          "下午出油較明顯。",
          "鼻翼附近有些黏膩感。"
        ]
      },
      {
        region: "left_cheek",
        name: "左臉頰",
        subtitle: "顴骨・臉側",
        isStable: true,
        issues: []
      },
      {
        region: "right_cheek",
        name: "右臉頰",
        subtitle: "顴骨・臉側",
        isStable: false,
        issues: [
          "出現一顆小痘痘。",
          "下午有短暫泛紅。"
        ]
      },
      {
        region: "chin",
        name: "下巴",
        subtitle: "嘴角・下顎線",
        isStable: false,
        issues: [
          "出現一顆內包粉刺。",
          "局部有輕微紅腫。"
        ]
      }
    ]
  },
  {
    date: "2026-07-27",
    weekDay: "一",
    regions: [
      {
        region: "t_zone",
        name: "T 字部位",
        subtitle: "額頭・眉間・鼻子",
        isStable: false,
        issues: [
          "午後仍有輕微出油。",
          "清潔後觸感較穩定。"
        ]
      },
      {
        region: "left_cheek",
        name: "左臉頰",
        subtitle: "顴骨・臉側",
        isStable: true,
        issues: []
      },
      {
        region: "right_cheek",
        name: "右臉頰",
        subtitle: "顴骨・臉側",
        isStable: false,
        issues: [
          "痘痘大小沒有明顯增加。",
          "泛紅範圍比前一天小。"
        ]
      },
      {
        region: "chin",
        name: "下巴",
        subtitle: "嘴角・下顎線",
        isStable: false,
        issues: [
          "內包粉刺仍可觸摸到。",
          "沒有新增明顯腫痛。"
        ]
      }
    ]
  },
  {
    date: "2026-07-28",
    weekDay: "二",
    regions: [
      {
        region: "t_zone",
        name: "T 字部位",
        subtitle: "額頭・眉間・鼻子",
        isStable: true,
        issues: []
      },
      {
        region: "left_cheek",
        name: "左臉頰",
        subtitle: "顴骨・臉側",
        isStable: true,
        issues: []
      },
      {
        region: "right_cheek",
        name: "右臉頰",
        subtitle: "顴骨・臉側",
        isStable: false,
        issues: [
          "痘痘逐漸變小。",
          "今天沒有新增泛紅。"
        ]
      },
      {
        region: "chin",
        name: "下巴",
        subtitle: "嘴角・下顎線",
        isStable: false,
        issues: [
          "粉刺數量沒有增加。",
          "觸感仍稍微粗糙。"
        ]
      }
    ]
  },
  {
    date: "2026-07-29",
    weekDay: "三",
    regions: [
      {
        region: "t_zone",
        name: "T 字部位",
        subtitle: "額頭・眉間・鼻子",
        isStable: false,
        issues: [
          "下午出油比前幾天少。",
          "鼻翼沒有明顯黏膩感。"
        ]
      },
      {
        region: "left_cheek",
        name: "左臉頰",
        subtitle: "顴骨・臉側",
        isStable: true,
        issues: []
      },
      {
        region: "right_cheek",
        name: "右臉頰",
        subtitle: "顴骨・臉側",
        isStable: true,
        issues: []
      },
      {
        region: "chin",
        name: "下巴",
        subtitle: "嘴角・下顎線",
        isStable: false,
        issues: [
          "只剩一顆小粉刺。",
          "紅腫狀況已經減輕。"
        ]
      }
    ]
  },
  {
    date: "2026-07-30",
    weekDay: "四",
    regions: [
      {
        region: "t_zone",
        name: "T 字部位",
        subtitle: "額頭・眉間・鼻子",
        isStable: true,
        issues: []
      },
      {
        region: "left_cheek",
        name: "左臉頰",
        subtitle: "顴骨・臉側",
        isStable: true,
        issues: []
      },
      {
        region: "right_cheek",
        name: "右臉頰",
        subtitle: "顴骨・臉側",
        isStable: true,
        issues: []
      },
      {
        region: "chin",
        name: "下巴",
        subtitle: "嘴角・下顎線",
        isStable: false,
        issues: [
          "粉刺沒有新增。",
          "局部出油量比前幾天少。"
        ]
      }
    ]
  }
];

const mockCareTips = [
  "左臉頰與額頭近期維持穩定，可以延續目前的清潔與保濕習慣。",
  "下巴近期重複出現粉刺，建議暫時避免頻繁擠壓、過度去角質或使用過度厚重的產品。",
  "若近期有使用酸類保養，請依照產品建議頻率使用；過度使用可能造成乾燥與脫皮，反而影響肌膚恢復。",
  "紀錄中曾提到生理期將近，可以持續觀察下巴狀況是否在後續幾天自然緩解。"
];

export function OverallSkinDiary() {
  /*
    預設顯示五天資料，方便目前直接確認畫面。
  */
  const [selectedRange, setSelectedRange] =
    useState<DateRange | undefined>({
      from: new Date(2026, 6, 26),
      to: new Date(2026, 6, 30)
    });

  const recordDates = useMemo(
    () =>
      mockHistoryRecords.map((record) =>
        parseISO(record.date)
      ),
    []
  );

  /*
    依照日曆選取區間過濾紀錄。
  */
  const selectedRecords = useMemo(() => {
    if (!selectedRange?.from) {
      return [];
    }

    const rangeEnd =
      selectedRange.to ?? selectedRange.from;

    return mockHistoryRecords.filter((record) =>
      isWithinInterval(parseISO(record.date), {
        start: selectedRange.from as Date,
        end: rangeEnd
      })
    );
  }, [selectedRange]);


  function handleRangeChange(
    range: DateRange | undefined
  ) {
    setSelectedRange(range);
  }

  return (
    <section
      id="overall-skin-history"
      className="retro-frame overall-skin-diary"
    >
      <span className="section-tab lavender">
        SKIN HISTORY
      </span>

      <div className="overall-diary-heading">
        <div>
          <span>OVERALL SKIN RECORD</span>
          <h2>整體膚況紀錄</h2>
          <p>
            選擇 1～5 天的日期區段，查看每天四個臉部區域的完整紀錄。
          </p>
        </div>
      </div>

      <div className="overall-diary-layout">
        <aside className="overall-calendar-panel">
        <Calendar
            selectedRange={selectedRange}
            recordDates={recordDates}
            onRangeChange={handleRangeChange}
        />
        </aside>

        <HistoryList
          records={selectedRecords}
          careTips={mockCareTips}
        />
      </div>
    </section>
  );
}