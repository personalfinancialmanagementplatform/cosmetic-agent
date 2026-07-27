export type RootRoute =
  | "product_search"
  | "skin_record"
  | "skin_consult"
  | "clarify";

export type FaceRegion = "t_zone" | "left_cheek" | "right_cheek" | "chin";

export type SkinCondition =
  | "dryness"
  | "oiliness"
  | "tightness"
  | "redness_feeling"
  | "roughness"
  | "sticky_feeling"
  | "stable";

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

export interface SkinRecordPayload {
  recordDate: string;
  region: FaceRegion;
  conditions: SkinCondition[];
  severity: number;
  notes: string;
}
