export const TWIN_REGION_IDS = [
  "forehead", "periorbital_left", "periorbital_right", "perinasal", "left_cheek", "right_cheek", "chin",
] as const;

export type TwinRegionId = typeof TWIN_REGION_IDS[number];

export type TwinRegion = {
  id: TwinRegionId;
  severity: number | null;
  count: number | null;
  visible: boolean;
};

export type Twin = {
  status: "ok" | "no_face" | "low_quality" | "unavailable";
  source: "experimental_msl" | "demo";
  face: { severity: number | null; refer: boolean } | null;
  regions: TwinRegion[];
  landmarks?: Array<[number, number]> | null;
  image?: { width: number; height: number } | null;
  inference_seconds?: number;
};

export const REGION_LABELS: Record<TwinRegionId, string> = {
  forehead: "額頭", periorbital_left: "左眼周", periorbital_right: "右眼周", perinasal: "鼻周",
  left_cheek: "左頰", right_cheek: "右頰", chin: "下巴",
};

export const FACE_SCALE = { min: 30, max: 100, refer: 61 } as const;
export const REGION_SCALE = { min: 10, max: 70 } as const;
