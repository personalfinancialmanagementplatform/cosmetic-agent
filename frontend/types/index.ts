export type RootRoute =
  | "product_search"
  | "skin_record"
  | "skin_consult"
  | "clarify";

export type FaceRegion = "t_zone" | "left_cheek" | "right_cheek" | "chin";

export type SkinIssue =
  | "acne"
  | "dryness"
  | "redness"
  | "oiliness"
  | "itching"
  | "dark_spot"
  | "other";

export interface RootAgentResponse {
  route: RootRoute;
  reply: string;
  sessionId: string;
}

export interface ProfileForm {
  name: string;
  gender: string;
  birthday: string;
  email: string;
  lineBound: boolean;
  skinType: string;
  allergens: string[];
  otherAllergen: string;
  customerType: string;
}

export interface SkinTrackingQuickReply {
  label: string;
  value: string;
}

export interface SkinTrackingCardField {
  label: string;
  value: string;
}

export interface SkinTrackingChoiceCard {
  type: "choice";
  title: string;
  options: SkinTrackingQuickReply[];
}

export interface SkinTrackingSummaryCard {
  type: "summary";
  title: string;
  fields: SkinTrackingCardField[];
  actions: SkinTrackingQuickReply[];
}

export type SkinTrackingCard = SkinTrackingChoiceCard | SkinTrackingSummaryCard;

export interface SkinTrackingResponse {
  reply: string;
  quick_replies: SkinTrackingQuickReply[];
  cards?: SkinTrackingCard[];
  stage: string;
  done: boolean;
  data: {
    records?: unknown[];
    eligibility?: unknown;
    report?: unknown;
    operation?: unknown;
  } | null;
}

export interface SkinTrackingRecord {
  record_id: string;
  date: string;
  issue: string | null;
  severity: number | null;
  zone: string | null;
  onset_date?: string | null;
  duration_days?: number | null;
  note?: string;
  products: string[];
  record_status: "recorded" | "stable";
  stability_source: "user_reported" | "agent_confirmed" | null;
}

export interface SkinReportEligibility {
  eligible: boolean;
  consecutive_days: number;
  days_needed: number;
  streak_dates: string[];
}

export interface SkinReportZone {
  zone: FaceRegion;
  record_count: number;
  top_issue: SkinIssue | null;
  avg_severity: number | null;
  max_severity: number | null;
  trend: "improving" | "stable" | "worsening" | null;
  products: string[];
}

export interface SkinReportData {
  user_id: string;
  date_from: string;
  date_to: string;
  consecutive_days: number;
  zones: SkinReportZone[];
  worst_zone: FaceRegion | null;
  summary_text: string;
}

export interface SkinReportResponse {
  eligibility: SkinReportEligibility;
  report: SkinReportData | null;
  records: SkinTrackingRecord[];
}
