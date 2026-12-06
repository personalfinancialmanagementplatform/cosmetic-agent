import { photoSubregion } from "./photo-regions";
/** Transfer only candidate findings, never the photograph or model prose. */
const TAGS: Record<string, [string, string]> = {
  acne_like_bumps: ["痘痘", "痘痘樣突起"], redness: ["泛紅", "泛紅"],
  dark_marks: ["斑點／痘疤", "深色痕跡"], flaking: ["乾燥", "脫屑"],
};
// Keys match the existing face picker. Unspecified sides stay unselected.
const REGIONS: Record<string, string[]> = {
  forehead: ["t_zone::額頭"], nose: ["t_zone::鼻子"], chin: ["chin::下巴"],
  cheek: [], eye_area: [], unknown: [],
};
const REGION_LABELS: Record<string, string> = {forehead:"額頭",nose:"鼻子",chin:"下巴",cheek:"臉頰",eye_area:"眼周",unknown:"部位待確認"};
export type PhotoRecordRow = { source: string; locations: string[]; customLabel: string; issue: string; severity: number | null; notes: string; confirmed: boolean; skipped?: boolean };
export type PhotoDraftReport = {status: string; observation?: {image_scope: string; observations: {tag: string; region: string; subregion?: string}[]}};
export function photoRecordRows(report: PhotoDraftReport): PhotoRecordRow[] {
  if (report.status !== "needs_confirmation" || !["face", "skin_closeup"].includes(report.observation?.image_scope || "")) return [];
  const seen = new Set<string>();
  return (report.observation?.observations || []).slice(0, 12).flatMap(({tag, region, subregion}) => {
    const detail = photoSubregion(region, subregion);
    const key = `${tag}:${region}:${detail ? subregion : ""}`;
    if (!Object.hasOwn(TAGS, tag) || !Object.hasOwn(REGIONS, region) || seen.has(key)) return [];
    seen.add(key);
    const locations = detail ? [detail.location] : [...REGIONS[region]];
    return [{source: `${REGION_LABELS[region]}${detail ? `（${detail.label}）` : ""} · ${TAGS[tag][1]}`, locations, customLabel: !detail && ["nose", "cheek", "eye_area"].includes(region) ? REGION_LABELS[region] : "",
      issue: TAGS[tag][0], severity: null, confirmed: false,
      notes: `照片候選觀察：${detail?.label || REGION_LABELS[region]}的${TAGS[tag][1]}；非診斷，經本人確認後記錄。`}];
  });
}
export const photoDraftKey = (id: string) => `blink:skin-save:photo-draft:${id}`;
export function encodePhotoDraft(report: PhotoDraftReport, owner: string, now: number): string {
  if (!owner || !photoRecordRows(report).length) throw Error("沒有可帶入的分析結果");
  return JSON.stringify({owner, created: now, report: {status: report.status, observation: {
    image_scope: report.observation!.image_scope,
    observations: report.observation!.observations.slice(0,12).map(({tag,region,subregion})=>({tag,region,...(photoSubregion(region, subregion) ? {subregion} : {})})),
  }}});
}
export function decodePhotoDraft(raw: string | null, owner: string, now: number): PhotoRecordRow[] {
  try {
    if (!raw || raw.length > 10000) return [];
    const data = JSON.parse(raw);
    if (!owner || data.owner !== owner || !Number.isFinite(data.created) || now < data.created || now-data.created > 15*60*1000) return [];
    return photoRecordRows(data.report);
  } catch { return []; }
}
