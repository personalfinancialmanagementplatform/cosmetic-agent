import faceMap from "@/public/msl/face-map.json";
import { REGION_SCALE, TWIN_REGION_IDS, type TwinRegion, type TwinRegionId } from "./types";

export const UNSEEN_COLOR = "#cfcfd4";
export const FEATURE_COLORS = { e: "#ece8e6", b: "#d9d2cf", l: "#e6d6d6" } as const;
type FeatureCode = keyof typeof FEATURE_COLORS;
export type MeshGroup = TwinRegionId | FeatureCode;

const STOPS: Array<[number, [number, number, number]]> = [
  [10, [0xf4, 0xe9, 0xef]], [40, [0xc9, 0x8f, 0xb0]], [70, [0x6e, 0x2b, 0x58]],
];
const hex = (value: number) => Math.round(value).toString(16).padStart(2, "0");

/** Severity 10–70 → site plum ramp (three-stop linear interpolation). */
export function severityColor(severity: number): string {
  const value = Math.min(REGION_SCALE.max, Math.max(REGION_SCALE.min, severity));
  const upper = value <= STOPS[1][0] ? 1 : 2;
  const [a, from] = STOPS[upper - 1], [b, to] = STOPS[upper];
  const t = (value - a) / (b - a);
  return "#" + from.map((channel, index) => hex(channel + (to[index] - channel) * t)).join("");
}

export function regionColor(region: TwinRegion | undefined): string {
  return region && region.visible && region.severity !== null ? severityColor(region.severity) : UNSEEN_COLOR;
}

export const LEGEND_GRADIENT = `linear-gradient(90deg, ${STOPS.map(([, rgb], index) => `#${rgb.map(hex).join("")} ${index * 50}%`).join(", ")})`;

const codeGroup: Record<string, MeshGroup> = { e: "e", b: "b", l: "l" };
TWIN_REGION_IDS.forEach(id => {
  const key = Object.entries(faceMap.regions).find(([, name]) => name === id)?.[0];
  if (key) codeGroup[key] = id;
});

export const MESH_VERTEX_COUNT = 468;
const triangleCount = Math.min(faceMap.code.length, Math.floor(faceMap.tri.length / 3));

/** One SVG path per region/feature so the mesh renders as ~10 elements, not 898. */
export function meshPaths(point: (index: number) => [number, number]): Array<{ group: MeshGroup; d: string }> {
  const parts = new Map<MeshGroup, string[]>();
  for (let t = 0; t < triangleCount; t++) {
    const group = codeGroup[faceMap.code[t]];
    if (!group) continue;
    const [a, b, c] = [faceMap.tri[t * 3], faceMap.tri[t * 3 + 1], faceMap.tri[t * 3 + 2]].map(point);
    const segment = `M${a[0].toFixed(2)} ${a[1].toFixed(2)}L${b[0].toFixed(2)} ${b[1].toFixed(2)}L${c[0].toFixed(2)} ${c[1].toFixed(2)}Z`;
    const list = parts.get(group);
    if (list) list.push(segment); else parts.set(group, [segment]);
  }
  return Array.from(parts, ([group, segments]) => ({ group, d: segments.join("") }));
}

export const isFeature = (group: MeshGroup): group is FeatureCode => group in FEATURE_COLORS;

/** Canonical frontal face in SVG units (interocular distance × 100). */
export const MAP_SCALE = 100;
export const mapPoint = (index: number): [number, number] =>
  [faceMap.uv[index * 2] * MAP_SCALE, faceMap.uv[index * 2 + 1] * MAP_SCALE];

export function mapViewBox(pad = 8): string {
  let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
  for (let i = 0; i < faceMap.uv.length / 2; i++) {
    const [x, y] = mapPoint(i);
    minX = Math.min(minX, x); maxX = Math.max(maxX, x); minY = Math.min(minY, y); maxY = Math.max(maxY, y);
  }
  return `${(minX - pad).toFixed(1)} ${(minY - pad).toFixed(1)} ${(maxX - minX + pad * 2).toFixed(1)} ${(maxY - minY + pad * 2).toFixed(1)}`;
}
