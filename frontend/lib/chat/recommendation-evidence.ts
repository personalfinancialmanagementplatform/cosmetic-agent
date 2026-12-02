import type { RecommendationProductEvidence } from "@/types";
export function sanitizeRecommendationProducts(
  value: unknown,
): RecommendationProductEvidence[] {
  if (!Array.isArray(value)) return [];
  const text = (item: unknown, limit = 400): string =>
    typeof item === "string" ? item.trim().slice(0, limit) : "";
  const strings = (item: unknown, limit: number): string[] =>
    Array.isArray(item)
      ? [
          ...new Set(
            item
              .slice(0, 20)
              .map((entry) => text(entry))
              .filter(Boolean),
          ),
        ].slice(0, limit)
      : [];
  const amount = (item: unknown): number | undefined =>
    typeof item === "number" && Number.isFinite(item) && item >= 0
      ? item
      : undefined;
  return value.slice(0, 20).flatMap((item) => {
    if (!item || typeof item !== "object" || Array.isArray(item)) return [];
    const row = item as Record<string, unknown>;
    const name = text(row.name, 200);
    if (!name) return [];
    return [
      {
        id: text(row.id, 150),
        name,
        brand: text(row.brand, 150),
        price: amount(row.price),
        currency: text(row.currency, 12),
        product_version: text(row.product_version, 120),
        capacity: text(row.capacity, 80),
        personalization_policy_version: text(
          row.personalization_policy_version,
          50,
        ),
        personalization_reasons: strings(row.personalization_reasons, 2),
        personalization_missing: strings(row.personalization_missing, 1),
        recommendation_limitations: text(row.recommendation_limitations),
        inci_status: text(row.inci_status, 80),
        ingredient_evidence_level: text(row.ingredient_evidence_level, 80),
        formula_market: text(row.formula_market, 40),
        inci_source_url: text(row.inci_source_url, 1000),
        texture: text(row.texture, 120),
        texture_source_url: text(row.texture_source_url, 1000),
        texture_verification_status: text(row.texture_verification_status, 50),
        price_observed_at: text(row.price_observed_at, 80),
        price_source_url: text(row.price_source_url, 1000),
        source_title: text(row.source_title, 200),
        source_url: text(row.source_url, 1000),
        evidence_status: text(row.evidence_status, 50),
        evidence_updated_at: text(row.evidence_updated_at, 80),
      },
    ];
  });
}
export function findRecommendationEvidence(
  title: string,
  brand: string,
  products: RecommendationProductEvidence[] | undefined,
): RecommendationProductEvidence | undefined {
  const key = (value: string) =>
    value
      .normalize("NFKC")
      .replace(/\*\*/g, "")
      .replace(/\s+[—-]\s*(?:NT\$|NTD).*$/, "")
      .replace(/\s+/g, " ")
      .trim()
      .toLocaleLowerCase();
  const titleKey = key(title);
  const matches = (products ?? []).filter((product) => {
    if (!product || typeof product.name !== "string") return false;
    if (brand && (!product.brand || key(brand) !== key(product.brand)))
      return false;
    const name = product.name.trim();
    // Match the same optional brand-prefix removal as the backend formatter.
    const shortName =
      product.brand &&
      name.toLocaleLowerCase().startsWith(product.brand.toLocaleLowerCase())
        ? name
            .slice(product.brand.length)
            .replace(/^[ ｜|—\-・]+/, "")
            .trim() || name
        : name;
    return titleKey === key(name) || titleKey === key(shortName);
  });
  // Never attach another item's evidence by position or an ambiguous display name.
  return matches.length === 1 ? matches[0] : undefined;
}
