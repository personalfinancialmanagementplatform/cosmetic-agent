"use client";

import { useMemo } from "react";
import { format } from "date-fns";
import { buildWellness } from "@/lib/skin-wellness";
import { CompactSkinReport } from "./CompactSkinReport";
import { SkinReportAnalysis } from "./SkinReportAnalysis";
import type { SkinWellnessReportProps } from "./SkinWellnessReport";

// Keep the original record overview, radar and single-concern trend intact.
// Only the content below the record panels is replaced by the analysis summary.
export function ScoredSkinReport(props: SkinWellnessReportProps) {
  const from = format(props.range.from!, "yyyy-MM-dd");
  const to = format(props.range.to ?? props.range.from!, "yyyy-MM-dd");
  const model = useMemo(
    () => buildWellness(props.records, from, to),
    [props.records, from, to],
  );
  return (
    <CompactSkinReport
      model={model}
      from={from}
      to={to}
      onRangeChange={props.onRangeChange}
      analysis={props.analysis ?? null}
      analysisContent={<SkinReportAnalysis {...props} />}
    />
  );
}
