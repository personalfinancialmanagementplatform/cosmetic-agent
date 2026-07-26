"use client";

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
  const regionProps = (region: FaceRegion) => ({
    className: `face-region ${selected === region ? "is-selected" : ""}`,
    role: clickable ? "button" : undefined,
    tabIndex: clickable ? 0 : undefined,
    "aria-label": clickable ? `選擇${labels[region]}` : undefined,
    onClick: clickable ? () => onSelect?.(region) : undefined,
    onKeyDown: clickable
      ? (event: React.KeyboardEvent<SVGElement>) => {
          if (event.key === "Enter" || event.key === " ") onSelect?.(region);
        }
      : undefined
  });

  return (
    <div className={`face-map ${compact ? "is-compact" : ""}`}>
      <svg viewBox="0 0 360 420" aria-label="互動式臉部地圖">
        <path className="face-hair-back" d="M73 160C55 82 94 25 180 25s125 57 107 135c-8 37-6 77-20 113-18 47-48 88-87 88s-69-41-87-88c-14-36-12-76-20-113Z"/>
        <path className="face-base" d="M95 151C95 74 127 49 180 49s85 25 85 102c0 106-36 190-85 190s-85-84-85-190Z"/>
        <path className="face-hair-front" d="M93 142C78 72 120 38 182 38c62 0 101 38 86 111-18-42-51-66-90-66-35 0-64 19-85 59Z"/>
        <path className="face-hair-strand" d="M111 86c-16 42-15 86-8 118M246 87c16 45 15 90 7 122"/>

        <path {...regionProps("t_zone")} d="M147 99c18-13 48-13 66 0l-12 62 13 66c-10 16-25 24-34 24s-24-8-34-24l13-66-12-62Z"/>
        <path {...regionProps("left_cheek")} d="M103 177c12-23 34-32 55-20l5 86c-14 24-35 34-54 20-16-12-18-58-6-86Z"/>
        <path {...regionProps("right_cheek")} d="M257 177c-12-23-34-32-55-20l-5 86c14 24 35 34 54 20 16-12 18-58 6-86Z"/>
        <path {...regionProps("chin")} d="M130 258c16-9 84-9 100 0-9 48-27 74-50 74s-41-26-50-74Z"/>

        <path className="face-brow" d="M122 151c12-8 26-8 37-2M201 149c12-6 26-5 37 2"/>
        <path className="face-eye" d="M122 173c11 10 25 10 36 0M202 173c11 10 25 10 36 0"/>
        <path className="face-nose" d="M179 181c-4 20-4 30 5 34"/>
        <path className="face-mouth" d="M162 245c11 8 25 8 36 0"/>
        <circle className="face-blush" cx="123" cy="211" r="9"/>
        <circle className="face-blush" cx="237" cy="211" r="9"/>
      </svg>
      {clickable ? <p className="face-map-help">直接點選彩色區塊</p> : null}
    </div>
  );
}
