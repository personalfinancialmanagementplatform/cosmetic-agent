export type RootRoute =
  | "product_search"
  | "skin_record"
  | "skin_consult"
  | "clarify";

export type FaceRegion = "t_zone" | "left_cheek" | "right_cheek" | "chin";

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

export interface SkinTrackingResponse {
  reply: string;
  quick_replies: SkinTrackingQuickReply[];
  stage: string;
  done: boolean;
  data: {
    records?: unknown[];
    eligibility?: unknown;
    report?: unknown;
    operation?: unknown;
  } | null;
}
