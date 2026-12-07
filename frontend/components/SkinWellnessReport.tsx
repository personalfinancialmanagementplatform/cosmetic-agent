"use client";

import type { DateRange } from "react-day-picker";
import type {
  SkinRecommendationsResponse,
  SkinTrackingRecord,
} from "@/types/skin-tracking";
import { ScoredSkinReport } from "./ScoredSkinReport";

export interface WeeklyAnalysis {
  status: "ai" | "fallback" | "insufficient";
  generated_at: string;
  summary: { headline: string; detail: string };
  observations: Array<{
    title: string;
    evidence: string;
    interpretation: string;
    limitation: string;
  }>;
  actions: Array<{
    title: string;
    basis: string;
    steps: string[];
    timing: string;
    monitor: string;
  }>;
  routine: { morning: string[]; evening: string[] };
  ingredients: Array<{
    name: string;
    texture: string;
    area: string;
    reason: string;
  }>;
  lifestyle: Array<{
    title: string;
    basis: string;
    action: string;
    monitor: string;
  }>;
  follow_up: { items: string[]; evaluation: string };
  preferences: string[];
  limitations: string[];
  sources: Array<{ title: string; url: string }>;
  care_advice?: {
    rows: Array<{ label: string; action: string; basis: string }>;
    note: string;
    sources: Array<{ title: string; url: string }>;
  };
  selection_criteria?: string[];
  verified_products?: Array<{
    id: string;
    name: string;
    brand: string;
    category: string;
    price: number;
    ingredients: string[];
    full_ingredients?: string;
    reason: string;
    is_partner: boolean;
    source_url: string;
    verified_at: string;
    verification_note: string;
  }>;
}

export type SkinWellnessReportProps = {
  records: SkinTrackingRecord[];
  range: DateRange;
  onRangeChange: (range: DateRange) => void;
  recommendations: SkinRecommendationsResponse | null;
  recommendationsLoading: boolean;
  onRequestRecommendations?: () => void;
  analysis?: WeeklyAnalysis | null;
  analysisLoading?: boolean;
  analysisError?: string;
  onRetryAnalysis?: () => void;
};

export function SkinWellnessReport(props: SkinWellnessReportProps) {
  return <ScoredSkinReport {...props} />;
}
