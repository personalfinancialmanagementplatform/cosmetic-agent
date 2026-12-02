"use client";

import { useState } from "react";

export function SeveritySlider({
  onSubmit,
  disabled,
}: {
  onSubmit: (percentage: number) => void;

  disabled: boolean;
}) {
  const [val, setVal] = useState(50);

  const [sent, setSent] = useState(false);

  return (
    <div
      style={{
        marginTop: "12px",

        maxWidth: "320px",
      }}
    >
      <div
        style={{
          display: "flex",

          justifyContent: "space-between",

          fontSize: "12px",

          color: "#6b4f7a",
        }}
      >
        <span>1</span>

        <span>50</span>

        <span>100</span>
      </div>

      <input
        type="range"
        min={1}
        max={100}
        value={val}
        disabled={disabled || sent}
        onChange={(event) => setVal(Number(event.target.value))}
        style={{
          width: "100%",

          height: "6px",

          borderRadius: "3px",

          appearance: "none",

          outline: "none",

          background: `linear-gradient(
              to right,
              #b8e6d5 0%,
              #7fd4b8 ${val}%,
              #e8e8e8 ${val}%,
              #e8e8e8 100%
            )`,

          accentColor: "#7fd4b8",

          cursor: sent ? "default" : "pointer",
        }}
      />

      <div
        style={{
          display: "flex",

          alignItems: "center",

          justifyContent: "space-between",

          marginTop: "6px",
        }}
      >
        <span
          style={{
            fontSize: "13px",

            color: "#6b4f7a",
          }}
        >
          嚴重程度：
          {val}%
        </span>

        <button
          type="button"
          disabled={disabled || sent}
          onClick={() => {
            setSent(true);

            onSubmit(val);
          }}
          style={{
            padding: "4px 14px",

            borderRadius: "14px",

            border: "1px solid #7fd4b8",

            background: sent ? "#e8e8e8" : "#fff",

            color: "#3d8b70",

            fontSize: "13px",

            cursor: sent ? "default" : "pointer",
          }}
        >
          {sent ? "已送出" : "確定"}
        </button>
      </div>
    </div>
  );
}
