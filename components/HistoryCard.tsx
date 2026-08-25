import { format, parseISO } from "date-fns";

import { Icon } from "@/components/Icon";
import type { FaceRegion } from "@/types";

export type HistoryRegionRecord = {
  region: FaceRegion;
  name: string;
  subtitle: string;
  isStable: boolean;
  issues: string[];
};

export type SkinHistoryRecord = {
  date: string;
  weekDay: string;
  regions: HistoryRegionRecord[];
};

type HistoryCardProps = {
  record: SkinHistoryRecord;
};

function RegionIllustration({ region }: { region: FaceRegion }) {
  return (
    <svg className={`history-region-illustration is-${region}`} viewBox="0 0 48 48" aria-hidden="true">
      <path className="history-region-star-point point-top" d="M24 4 29 19 24 24 19 19 24 4Z" />
      <path className="history-region-star-point point-right" d="m44 24-15 5-5-5 5-5 15 5Z" />
      <path className="history-region-star-point point-bottom" d="m24 44-5-15 5-5 5 5-5 15Z" />
      <path className="history-region-star-point point-left" d="m4 24 15-5 5 5-5 5-15-5Z" />
      <circle className="history-region-star-center" cx="24" cy="24" r="2.2" />
    </svg>
  );
}

export function HistoryCard({
  record
}: HistoryCardProps) {
  return (
    <article className="history-record-card">
      <div className="history-record-heading">
        <div>
          <span>DAILY SKIN RECORD</span>

          {/*
            原始日期格式是 2026-07-26。
            畫面改成較自然的 07 月 26 日。
          */}
          <h3>
            {format(
              parseISO(record.date),
              "MM 月 dd 日"
            )}

            <small>（{record.weekDay}）</small>
          </h3>
        </div>

        <div className="history-record-heading-icon">
          <Icon name="calendar" />
        </div>
      </div>

      {/* 一天完整顯示四個臉部區域 */}
      <div className="history-region-grid">
        {record.regions.map((region) => (
          <section
            key={region.region}
            className={
              region.isStable
                ? "history-region-card is-stable"
                : "history-region-card"
            }
          >
            <div className="history-region-title">
              <span className="history-region-picture">
                <RegionIllustration region={region.region} />
              </span>

              <div>
                <h4>{region.name}</h4>
                <small>{region.subtitle}</small>
              </div>
            </div>

            {region.isStable ? (
              /*
                穩定區域使用四葉草狀態框，
                比原本只有一行文字更容易辨識。
              */
              <div className="history-stable-message">
                <span
                  className="history-stable-clover"
                  aria-hidden="true"
                >
                  ✤
                </span>

                <div>
                  <strong>今日狀態穩定</strong>

                  <p>
                    沒有新增異常，整體維持良好。
                  </p>
                </div>
              </div>
            ) : (
              /*
                有膚況問題時，逐條顯示完整紀錄。
              */
              <ul>
                {region.issues.map((issue) => (
                  <li key={issue}>{issue}</li>
                ))}
              </ul>
            )}
          </section>
        ))}
      </div>
    </article>
  );
}
