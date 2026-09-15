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

export interface QuickReply {
  label: string;
  value: string;
}

export interface ChatCardField {
  label: string;
  value: string;
}

export interface ChoiceChatCard {
  type: "choice";
  title: string;
  options: QuickReply[];
}

export interface SummaryChatCard {
  type: "summary";
  title: string;
  fields: ChatCardField[];
  actions: QuickReply[];
}

export type ChatCard = ChoiceChatCard | SummaryChatCard;

export interface RootAgentResponse {
  route: RootRoute;
  reply: string;
  sessionId: string;
  quick_replies?: QuickReply[];
  cards?: ChatCard[];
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
  wellnessStatus: string;
  periodStartDate: string;
  periodEndDate: string;
}

export interface SkinRecordPayload {
  recordDate: string;
  region: FaceRegion;
  conditions: SkinCondition[];
  severity: number;
  notes: string;
}
