export const DEFAULT_SEVERITY_DESCRIPTIONS = [
  "偶爾出現，近看才明顯。",
  "局部可見，日常感受不強。",
  "持續可見，需要留意變化。",
  "範圍或不適感較明顯。",
  "反覆或強烈，建議尋求專業評估。"
];

export const ISSUE_SEVERITY_DESCRIPTIONS: Record<string, string[]> = {
  痘痘: [
    "偶爾一兩顆，近看才明顯。",
    "局部有少量痘痘或粉刺，沒有明顯不適。",
    "數量增加或反覆出現，需要持續觀察。",
    "多處明顯，並伴隨紅腫或疼痛。",
    "範圍廣、持續惡化或有明顯疼痛。"
  ],
  乾燥: [
    "偶爾有些緊繃，外觀不明顯。",
    "局部乾燥或輕微粗糙，日常影響不大。",
    "持續緊繃，並有局部脫皮。",
    "多處脫皮、粗糙或有明顯不適。",
    "廣泛乾裂、刺痛或持續惡化。"
  ],
  泛紅: [
    "短暫泛紅，休息後會慢慢退去。",
    "局部可見泛紅，沒有明顯灼熱。",
    "泛紅持續可見，偶爾伴隨熱感。",
    "範圍擴大，並有明顯灼熱或敏感。",
    "持續紅腫、疼痛或快速惡化。"
  ],
  出油: [
    "只有些微油光，觸感仍清爽。",
    "局部油光明顯，但不太影響妝感。",
    "數小時內明顯出油，需要補妝或清潔。",
    "大範圍油膩，並容易堵塞毛孔。",
    "持續大量出油，伴隨明顯粉刺或發炎。"
  ],
  搔癢: [
    "偶爾輕癢，很快就能緩解。",
    "局部發癢，但不影響日常活動。",
    "反覆搔癢，會忍不住碰觸。",
    "搔癢明顯，並影響專注或睡眠。",
    "強烈持續搔癢，伴隨破皮或紅腫。"
  ],
  "斑點／痘疤": [
    "近看才看得見，顏色很淡。",
    "局部可見淡色斑點或痘印。",
    "多處可見，色差開始明顯。",
    "顏色較深，或範圍持續擴大。",
    "色差非常明顯，或短期快速變化。"
  ]
};

export const SEVERITY_LABELS = ["輕微", "輕度", "中等", "明顯", "嚴重"];
export function severityMeta(percent: number, issue: string, useDefault = false) {
  const level = Math.min(4, Math.max(0, Math.ceil(percent / 20) - 1));
  const descriptions = useDefault ? DEFAULT_SEVERITY_DESCRIPTIONS : ISSUE_SEVERITY_DESCRIPTIONS[issue] || DEFAULT_SEVERITY_DESCRIPTIONS;
  return { label: SEVERITY_LABELS[level], description: descriptions[level] };
}
export function severityWords(value: number) {
  if (!Number.isFinite(value) || value < 1 || value > 5) return "未分級";
  const lower = Math.floor(value) - 1, upper = Math.ceil(value) - 1;
  return lower === upper ? SEVERITY_LABELS[lower] : `${SEVERITY_LABELS[lower]}～${SEVERITY_LABELS[upper]}`;
}
export function severityDescriptions(issue: string) {
  const key = ({acne:"痘痘", dryness:"乾燥", redness:"泛紅", oiliness:"出油", itching:"搔癢", pigmentation:"斑點／痘疤", acne_scar:"斑點／痘疤", dark_spot:"斑點／痘疤"} as Record<string,string>)[issue];
  return ISSUE_SEVERITY_DESCRIPTIONS[key] || DEFAULT_SEVERITY_DESCRIPTIONS;
}
