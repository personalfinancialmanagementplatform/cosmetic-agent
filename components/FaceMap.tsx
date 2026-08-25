"use client";

import { useEffect, useRef, useState } from "react";
import type { FaceRegion } from "@/types";

const labels: Record<FaceRegion, string> = {
  t_zone: "T 字部位",
  left_cheek: "左臉頰",
  right_cheek: "右臉頰",
  chin: "下巴"
};

export function FaceMap({
  selected,
  onSelect,
  compact = false
}: {
  selected?: FaceRegion;
  onSelect?: (region: FaceRegion) => void;
  compact?: boolean;
}) {
  const clickable = Boolean(onSelect);
  const initialSelected = useRef(selected);
  const [hasChosenRegion, setHasChosenRegion] = useState(false);

  useEffect(() => {
    if (selected !== initialSelected.current) setHasChosenRegion(true);
  }, [selected]);

  const faceImage = !hasChosenRegion
    ? "/face-map/face-open.png"
    : selected === "t_zone" || selected === "chin"
      ? "/face-map/face-closed.png"
      : selected === "left_cheek"
        ? "/face-map/face-left-open.png"
        : "/face-map/face-right-open.png";

  const regionProps = (region: FaceRegion) => ({
    className: `face-region ${selected === region ? "is-selected" : ""}`,
    role: clickable ? "button" : undefined,
    tabIndex: clickable ? 0 : undefined,
    "aria-label": clickable ? `選擇${labels[region]}` : undefined,
    onClick: clickable
      ? () => {
          setHasChosenRegion(true);
          onSelect?.(region);
        }
      : undefined,
    onKeyDown: clickable
      ? (event: React.KeyboardEvent<SVGElement>) => {
          if (event.key === "Enter" || event.key === " ") {
            setHasChosenRegion(true);
            onSelect?.(region);
          }
        }
      : undefined
  });

  return (
    <div className={`face-map ${compact ? "is-compact" : ""}`}>
      <div className="face-map-stage">
        <img src={faceImage} alt="互動式臉部地圖" draggable={false} />

        <svg viewBox="0 0 624 1039" aria-label="選擇臉部區域">
          <path {...regionProps("t_zone")} d="M219 405C249 380 375 380 405 405L378 555 399 715C367 747 337 760 312 760s-55-13-87-45l21-160-27-150Z" />
          <path {...regionProps("left_cheek")} d="M116 602c27-50 84-70 136-39l9 169c-35 54-101 73-137 34-29-32-33-111-8-164Z" />
          <path {...regionProps("right_cheek")} d="M508 602c-27-50-84-70-136-39l-9 169c35 54 101 73 137 34 29-32 33-111 8-164Z" />
          <path {...regionProps("chin")} d="M222 752c43-20 137-20 180 0-16 100-48 151-90 151s-74-51-90-151Z" />
        </svg>
      </div>
      {clickable ? <p className="face-map-help">直接點選彩色區塊</p> : null}
    </div>
  );
}
