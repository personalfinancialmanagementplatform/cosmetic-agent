import { API_ORIGIN } from "@/lib/api-origin";
import { fetchWithBodyDeadline } from "@/lib/fetch-with-body-deadline";

export const PRODUCT_NODE_IDS = new Set([
  "concern_dry_flaky_skin",
  "need_hydration",
  "ingredient_glycerin",
  "ingredient_hyaluronic_acid",
  "ingredient_ceramide",
]);

export type IngredientProduct = {
  id: string;
  name: string;
  brand: string;
  category: string;
  source_url: string;
  ingredient_source_url: string;
  matched_ingredient: string;
  evidence_kind: "ingredient_list" | "catalog_highlight";
};
export type KnowledgeProducts = {
  node_id: string;
  node_name: string;
  ingredients: Array<{ id: string; name: string }>;
  products: IngredientProduct[];
  offset: number;
  has_more: boolean;
  notice: string;
};

export function safeProductUrl(value: unknown): value is string {
  if (typeof value !== "string" || value.length > 2048) return false;
  try {
    const url = new URL(value);
    return (
      ["https:", "http:"].includes(url.protocol) &&
      Boolean(url.hostname) &&
      !url.username &&
      !url.password &&
      !/[\x00-\x1f]/.test(value)
    );
  } catch {
    return false;
  }
}

export async function loadKnowledgeProducts(
  nodeId: string,
  offset: number,
  signal: AbortSignal,
): Promise<KnowledgeProducts> {
  if (!PRODUCT_NODE_IDS.has(nodeId)) throw new Error("這個主題尚未連接商品。");
  const response = await fetchWithBodyDeadline(
    `${API_ORIGIN}/api/knowledge/products/${encodeURIComponent(nodeId)}?offset=${offset}&limit=6`,
    { credentials: "include", cache: "no-store", signal },
    { timeoutMs: 15_000, maxBytes: 128 * 1024 },
  );
  if (!response.ok)
    throw new Error(
      response.status === 404
        ? "這個主題目前沒有可公開的商品連結。"
        : "商品資料暫時無法載入，請稍後再試。",
    );
  const data = (await response.json()) as KnowledgeProducts;
  if (
    data.node_id !== nodeId ||
    !Array.isArray(data.products) ||
    !Array.isArray(data.ingredients) ||
    typeof data.has_more !== "boolean" ||
    data.offset !== offset
  )
    throw new Error("商品資料格式不完整。");
  if (
    data.products.some(
      (p) =>
        !p ||
        typeof p.id !== "string" ||
        !p.id ||
        typeof p.name !== "string" ||
        typeof p.matched_ingredient !== "string" ||
        !safeProductUrl(p.source_url) ||
        !safeProductUrl(p.ingredient_source_url),
    )
  )
    throw new Error("商品來源資料不完整。");
  if (
    data.ingredients.some(
      (i) => !i || !PRODUCT_NODE_IDS.has(i.id) || typeof i.name !== "string",
    )
  ) {
    throw new Error("成分資料格式不完整。");
  }
  return data;
}
