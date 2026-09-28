import { format, parseISO } from "date-fns";

import { Icon } from "@/components/Icon";
import type { FaceRegion } from "@/types";

export type HistoryObservationTag = {
  key: string;
  displayName: string;
  subregionLabel?: string;
  category?: string;
};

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
  observationTags?: HistoryObservationTag[];
  regions: HistoryRegionRecord[];
};

type HistoryCardProps = {
  record: SkinHistoryRecord;
};

const REGION_ICON_PATHS: Record<FaceRegion, string> = {
  t_zone: "/skin-region-icons-v20260916/t-zone-face-v20260916.png?v=20260916-1",
  left_cheek: "/skin-region-icons-v20260916/left-cheek-face-v20260916.png?v=20260916-1",
  right_cheek: "/skin-region-icons-v20260916/right-cheek-face-v20260916.png?v=20260916-1",
  chin: "/skin-region-icons-v20260916/chin-mouth-face-v20260916.png?v=20260916-1"
};

function RegionIllustration({ region }: { region: FaceRegion }) {
  return (
    <img
      className={`history-region-illustration is-${region}`}
      src={REGION_ICON_PATHS[region]}
      alt=""
      aria-hidden="true"
    />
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

      {record.observationTags?.length ? (
        <section className="history-observation-tags" aria-label="觀察標籤">
          <h4>觀察標籤</h4>
          <div className="history-observation-tag-list">
            {record.observationTags.map((tag) => (
              <span className="history-observation-tag" key={tag.key}>
                {tag.subregionLabel ? `${tag.subregionLabel}・` : null}
                {tag.displayName}
              </span>
            ))}
          </div>
        </section>
      ) : null}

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
