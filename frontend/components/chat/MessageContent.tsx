"use client";

import { Fragment, memo } from "react";
import type { RecommendationProductEvidence } from "@/types";
import {
  sanitizeRecommendationProducts,
  findRecommendationEvidence,
} from "@/lib/chat/recommendation-evidence";

export function normalizeMessageLinks(content: string): string {
  const repairedMarkdownLinks = content.replace(
    /\[([^\]\n]+)\]\(\s*(https?)([\s\S]*?)\)/gi,
    (original, label: string, scheme: string, rawTarget: string) => {
      const compactTarget = rawTarget.replace(/[\s\\]+/g, "");
      const slashPairIndex = compactTarget.indexOf("//");

      if (slashPairIndex < 0) {
        return original;
      }

      const url = `${scheme.toLowerCase()}:${compactTarget.slice(slashPairIndex)}`;

      try {
        new URL(url);
        return `[${label}](${url})`;
      } catch {
        return original;
      }
    },
  );

  return repairedMarkdownLinks.replace(
    /(https?)[\s\\:]*\/[\s\\]*\/[\s\\]*/gi,
    "$1://",
  );
}

export function isExternalTemplateArtifact(content: string): boolean {
  return /(?:amazonProductReview|product[\\_]*\.product[\\_]*review|translateModel|name[\\_]*translations|reviews['"]?\s*\|\s*translate)/i.test(
    content,
  );
}

export function sanitizeExternalMessageContent(content: string): string {
  return content
    .split(/\r?\n/)
    .filter((line) => !isExternalTemplateArtifact(line))
    .join("\n");
}

export function renderInlineContent(content: string, keyPrefix: string) {
  const normalizedContent = normalizeMessageLinks(
    sanitizeExternalMessageContent(content),
  );
  const labeledRawLink = normalizedContent.match(
    /^(查看商品資料|商品資料|參考資料|資料來源|來源)\s*[：:]\s*(https?:\/\/[^\s，。；;]+)\s*$/,
  );

  if (labeledRawLink) {
    const label = labeledRawLink[1];
    const linkText = label.includes("商品") ? "查看商品資料 ↗" : "查看來源";

    return label.includes("商品")
      ? [
          <a
            className="chat-message-link"
            href={labeledRawLink[2]}
            key={keyPrefix + "-labeled-source"}
            rel="noopener noreferrer"
            target="_blank"
          >
            {linkText}
          </a>,
        ]
      : [
          <strong
            className="chat-message-emphasis"
            key={keyPrefix + "-source-label"}
          >
            {label}：
          </strong>,
          " ",
          <a
            className="chat-message-link"
            href={labeledRawLink[2]}
            key={keyPrefix + "-labeled-source"}
            rel="noopener noreferrer"
            target="_blank"
          >
            {linkText}
          </a>,
        ];
  }

  const detailMatch = normalizedContent.match(
    /^(品牌：|適合你的原因：|重點成分：|商品特色：)(.*)$/,
  );
  if (detailMatch) {
    return [
      <strong className="chat-message-emphasis" key={keyPrefix + "-label"}>
        {detailMatch[1]}
      </strong>,
      ...renderInlineContent(detailMatch[2], keyPrefix + "-detail"),
    ];
  }
  return normalizedContent
    .split(
      /(\*\*[^*\n]+\*\*|「[^」\n]+」|\[[^\]\n]+\]\(https?:\/\/[^\s)]+\)|https?:\/\/[^\s，。；;)）\]}>]+)/g,
    )
    .filter(Boolean)
    .map((part, index) => {
      if (part.startsWith("「") && part.endsWith("」")) {
        return (
          <strong
            className="chat-message-emphasis"
            key={keyPrefix + "-quote-" + index}
          >
            {part.slice(1, -1)}
          </strong>
        );
      }

      if (part.startsWith("**") && part.endsWith("**")) {
        return (
          <strong
            className="chat-message-emphasis"
            key={keyPrefix + "-bold-" + index}
          >
            {part.slice(2, -2)}
          </strong>
        );
      }

      const linkMatch = part.match(/^\[([^\]\n]+)\]\((https?:\/\/[^\s)]+)\)$/);
      if (linkMatch) {
        return (
          <a
            className="chat-message-link"
            href={linkMatch[2]}
            key={keyPrefix + "-link-" + index}
            rel="noopener noreferrer"
            target="_blank"
          >
            {linkMatch[1]}
          </a>
        );
      }

      if (/^https?:\/\//.test(part)) {
        return (
          <a
            className="chat-message-link"
            href={part}
            key={keyPrefix + "-raw-link-" + index}
            rel="noopener noreferrer"
            target="_blank"
          >
            查看來源
          </a>
        );
      }

      return part;
    });
}

export function renderMessageContent(content: string) {
  const lines = normalizeMessageLinks(
    sanitizeExternalMessageContent(content),
  ).split("\n");

  return lines.map((line, lineIndex) => {
    const isProductTitle = line.startsWith("### ");
    const lineContent = isProductTitle ? line.slice(4) : line;
    const renderedLine = renderInlineContent(lineContent, "line-" + lineIndex);

    return (
      <Fragment key={"message-line-" + lineIndex}>
        {isProductTitle ? (
          <span className="chat-product-title">{renderedLine}</span>
        ) : (
          renderedLine
        )}
        {lineIndex < lines.length - 1 ? <br /> : null}
      </Fragment>
    );
  });
}

export interface ProductRecommendationBlock {
  number: string;
  title: string;
  lines: string[];
}

export interface ParsedProductRecommendations {
  introduction: string[];
  products: ProductRecommendationBlock[];
  conclusion: string[];
  hasConclusionDivider: boolean;
}

export const PRODUCT_RECOMMENDATION_FIELD_LABELS = new Set([
  "通路",
  "品牌",
  "類型",
  "價格",
  "售價",
  "適合你的原因",
  "為什麼適合",
  "推薦理由",
  "推薦重點",
  "重點成分",
  "商品介紹",
  "商品特色",
  "熱門依據",
  "參考資料",
  "資料來源",
  "來源",
  "查看商品資料",
  "商品資料",
]);

export const PRODUCT_RECOMMENDATION_SOURCE_LABELS = new Set([
  "參考資料",
  "資料來源",
  "來源",
  "查看商品資料",
  "商品資料",
]);

export function normalizeRecommendationStructure(line: string): string {
  let normalized = line.trim();

  normalized = normalized.replace(/^#{1,6}\s+/, "");
  normalized = normalized.replace(/^[-*]\s+/, "");

  if (normalized.startsWith("**") && normalized.endsWith("**")) {
    normalized = normalized.slice(2, -2).trim();
  }

  return normalized;
}

export function parseProductRecommendations(
  content: string,
): ParsedProductRecommendations | null {
  const lines = normalizeMessageLinks(sanitizeExternalMessageContent(content))
    .split(/\r?\n/)
    .map((line) => line.trim());
  const introduction: string[] = [];
  const products: ProductRecommendationBlock[] = [];
  const conclusion: string[] = [];
  let currentProduct: ProductRecommendationBlock | null = null;
  let hasConclusionDivider = false;
  let readingConclusion = false;

  for (let index = 0; index < lines.length; index += 1) {
    const line = lines[index];
    const structuralLine = normalizeRecommendationStructure(line);
    const numberedLine = structuralLine.match(
      /^(?:第\s*)?(\d+)\s*[.、．)）]\s*(.*)$/,
    );

    if (currentProduct && /^[-_—─]{3,}$/.test(structuralLine)) {
      hasConclusionDivider = true;
      readingConclusion = true;
      continue;
    }

    if (readingConclusion) {
      if (line) {
        conclusion.push(line);
      }
      continue;
    }

    if (numberedLine) {
      let title = numberedLine[2].trim();

      if (!title) {
        let titleIndex = index + 1;

        while (titleIndex < lines.length && !lines[titleIndex]) {
          titleIndex += 1;
        }

        title = normalizeRecommendationStructure(lines[titleIndex] ?? "");

        if (title) {
          index = titleIndex;
        }
      }

      if (!title) {
        return null;
      }

      currentProduct = {
        number: numberedLine[1],
        title,
        lines: [],
      };
      products.push(currentProduct);
      continue;
    }

    if (currentProduct) {
      if (line) {
        currentProduct.lines.push(line);
      }
    } else if (line) {
      introduction.push(line);
    }
  }

  const hasRecommendationFields = products.some((product) =>
    product.lines.some((line) => {
      const field = splitRecommendationField(line);
      return Boolean(
        field && PRODUCT_RECOMMENDATION_FIELD_LABELS.has(field.label),
      );
    }),
  );

  return products.length > 0 && hasRecommendationFields
    ? {
        introduction,
        products,
        conclusion,
        hasConclusionDivider,
      }
    : null;
}

export function splitRecommendationField(line: string): {
  label: string;
  value: string;
} | null {
  const normalized = normalizeRecommendationStructure(line)
    .replace(/\*\*/g, "")
    .trim();
  const markdownLink = normalized.match(
    /^\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)$/,
  );
  if (markdownLink) {
    return {
      label: markdownLink[1].replace(/\s*↗\s*$/, "").trim(),
      value: markdownLink[2],
    };
  }

  const match = normalized.match(/^([^：:]+)[：:]\s*(.*)$/);

  return match
    ? {
        label: match[1].trim(),
        value: match[2].trim(),
      }
    : null;
}

export function neutralizeUnverifiedAppliedHeadings(content: string): string {
  return content.replace(
    /(?:✔️?\s*)?(?:已自動套用你的資料|以自動套用你的偏好|已套用你的偏好)/g,
    "本次需求摘要（請確認）",
  );
}

export function ProductRecommendationCard({
  product,
  evidenceProducts,
}: {
  product: ProductRecommendationBlock;
  evidenceProducts?: RecommendationProductEvidence[];
}) {
  const fields = product.lines.map(splitRecommendationField).filter(
    (
      field,
    ): field is {
      label: string;
      value: string;
    } => field !== null,
  );
  const brandField = fields.find((field) => field.label === "品牌");
  const channelField = fields.find((field) => field.label === "通路");
  const categoryField = fields.find((field) => field.label === "類型");
  const explicitPriceField = fields.find(
    (field) => field.label === "價格" || field.label === "售價",
  );
  const metadata =
    brandField?.value
      .split(/[，,|｜]/)
      .map((item) => item.trim())
      .filter(Boolean) ?? [];
  const legacyPriceIndex = metadata.findIndex((item) =>
    /NT\$|NTD|售價|價格/.test(item),
  );
  const titlePriceMatch = product.title.match(
    /\s+[—-]\s*((?:NT\$|NTD)\s*[\d,.]+(?:（[^）]+）)?)\s*$/,
  );
  const price =
    explicitPriceField?.value ||
    (legacyPriceIndex >= 0 ? metadata[legacyPriceIndex] : "") ||
    titlePriceMatch?.[1] ||
    "";
  const displayTitle = titlePriceMatch
    ? product.title.slice(0, titlePriceMatch.index).trim()
    : product.title;
  const legacyBrand =
    metadata.filter((_, index) => index !== legacyPriceIndex)[0] ?? "";
  const brand =
    brandField?.value && legacyPriceIndex < 0 ? brandField.value : legacyBrand;
  const productType = categoryField?.value ?? "";
  const evidence = findRecommendationEvidence(
    displayTitle,
    brand,
    evidenceProducts,
  );
  const verifiedPersonalization =
    evidence?.personalization_policy_version === "personal-v3";
  const preferenceReasons = verifiedPersonalization
    ? (evidence.personalization_reasons ?? [])
    : [];
  const missing = verifiedPersonalization
    ? (evidence.personalization_missing?.[0] ?? "")
    : "";
  const limitation =
    evidence?.recommendation_limitations ||
    (evidence &&
    evidence.inci_status !== "full" &&
    evidence.ingredient_evidence_level !== "full_inci"
      ? "尚未取得完整配方資料，無法確認已排除所有禁忌成分。"
      : "");
  let priceSourceUrl = "";
  try {
    const candidate = new URL(evidence?.price_source_url ?? "");
    if (
      ["https:", "http:"].includes(candidate.protocol) &&
      !candidate.username &&
      !candidate.password
    ) {
      priceSourceUrl = candidate.href;
    }
  } catch {
    /* Missing or invalid sources stay absent. */
  }
  const observedAt = evidence?.price_observed_at;
  const observedDate =
    observedAt &&
    /^\d{4}-\d{2}-\d{2}(?:T|$)/.test(observedAt) &&
    Number.isFinite(Date.parse(observedAt))
      ? observedAt.slice(0, 10)
      : "";
  const sourceField = fields.find(
    (field) =>
      PRODUCT_RECOMMENDATION_SOURCE_LABELS.has(field.label) &&
      /^https?:\/\/[^\s]+$/.test(field.value),
  );
  const detailLines = product.lines.filter((line) => {
    const field = splitRecommendationField(line);

    if (
      field &&
      (["通路", "品牌", "類型", "價格", "售價", "重點成分"].includes(
        field.label,
      ) ||
        PRODUCT_RECOMMENDATION_SOURCE_LABELS.has(field.label))
    ) {
      return false;
    }

    if (
      verifiedPersonalization &&
      field &&
      ["適合你的原因", "為什麼適合", "推薦理由"].includes(field.label)
    ) {
      return false;
    }
    return !field || field.value.trim().length > 0;
  });

  return (
    <article className="product-recommendation-card">
      <div className="product-recommendation-card__eyebrow">
        <small>推薦 {product.number}</small>
        {channelField?.value ? <span>{channelField.value}</span> : null}
      </div>

      <header className="product-recommendation-card__header">
        {brand ? (
          <p className="product-recommendation-card__brand">{brand}</p>
        ) : null}
        <h3>{renderMessageContent(displayTitle)}</h3>
        {productType ? (
          <div className="product-recommendation-card__tags">
            <span>{productType}</span>
          </div>
        ) : null}
      </header>

      {detailLines.map((line, index) => {
        const field = splitRecommendationField(line);
        const isHighlight =
          field?.label === "適合你的原因" ||
          field?.label === "為什麼適合" ||
          field?.label === "推薦理由";
        const isSource = Boolean(
          field && PRODUCT_RECOMMENDATION_SOURCE_LABELS.has(field.label),
        );
        const rawSourceUrl = isSource
          ? (field?.value.match(/^https?:\/\/[^\s]+$/)?.[0] ?? "")
          : "";
        const className = isHighlight
          ? "product-recommendation-card__highlight"
          : isSource
            ? "product-recommendation-card__source-row"
            : "product-recommendation-card__description";

        return (
          <section className={className} key={`${line}-${index}`}>
            {field ? (
              <>
                <span>{field.label}</span>
                <p>
                  {rawSourceUrl ? (
                    <a
                      className="chat-message-link"
                      href={rawSourceUrl}
                      rel="noopener noreferrer"
                      target="_blank"
                    >
                      {field.label.includes("商品")
                        ? "查看商品資料 ↗"
                        : "查看來源"}
                    </a>
                  ) : (
                    renderMessageContent(field.value)
                  )}
                </p>
              </>
            ) : (
              <p>{renderMessageContent(line)}</p>
            )}
          </section>
        );
      })}

      {preferenceReasons.length > 0 ? (
        <section className="product-recommendation-card__highlight">
          <span>依你偏好</span>
          {preferenceReasons.map((reason) => (
            <p key={reason}>{reason}</p>
          ))}
        </section>
      ) : null}
      {missing || limitation ? (
        <section className="product-recommendation-card__description">
          <span>資料待確認</span>
          <p>{[missing, limitation].filter(Boolean).join("；")}</p>
        </section>
      ) : null}

      {fields.find((field) => field.label === "重點成分")?.value ? (
        <section className="product-recommendation-card__ingredients">
          <span>重點成分</span>
          <div>
            {fields
              .find((field) => field.label === "重點成分")!
              .value.split(/[、,，]/)
              .map((ingredient) => ingredient.trim())
              .filter(Boolean)
              .filter(
                (ingredient, index, values) =>
                  values.indexOf(ingredient) === index,
              )
              .map((ingredient) => (
                <small key={ingredient}>{ingredient}</small>
              ))}
          </div>
        </section>
      ) : null}

      {price ? (
        <section className="product-recommendation-card__description">
          <span>參考價格</span>
          <p>
            {observedDate
              ? `價格觀察：${observedDate}；實際價格以通路為準。`
              : "未提供價格更新時間，實際價格以通路為準。"}
          </p>
          {priceSourceUrl ? (
            <a
              className="chat-message-link"
              href={priceSourceUrl}
              target="_blank"
              rel="noopener noreferrer"
            >
              價格來源 ↗
            </a>
          ) : null}
        </section>
      ) : null}

      {price || sourceField ? (
        <footer className="product-recommendation-card__footer">
          {price ? (
            <strong className="product-recommendation-card__price">
              {price}
            </strong>
          ) : (
            <span />
          )}
          {sourceField ? (
            <a
              className="chat-message-link"
              href={sourceField.value}
              rel="noopener noreferrer"
              target="_blank"
            >
              查看商品資料 ↗
            </a>
          ) : null}
        </footer>
      ) : null}
    </article>
  );
}

export function ProductRecommendationIntroduction({
  lines,
}: {
  lines: string[];
}) {
  const normalized = lines.map((line) =>
    normalizeRecommendationStructure(line),
  );
  const profileHeadingIndex = normalized.findIndex(
    (line) =>
      line === "已自動套用你的資料" ||
      line === "✔️以自動套用你的偏好" ||
      line === "已套用你的偏好" ||
      line === "本次需求摘要（請確認）",
  );
  const reasonHeadingIndex = normalized.findIndex(
    (line) => line === "適合你的原因" || line === "這次怎麼挑",
  );

  if (profileHeadingIndex < 0) {
    return (
      <p className="product-recommendation-response__intro">
        {renderMessageContent(
          neutralizeUnverifiedAppliedHeadings(lines.join("\n")),
        )}
      </p>
    );
  }

  const lead = lines.slice(0, profileHeadingIndex).filter(Boolean);
  const profileText = normalized
    .slice(
      profileHeadingIndex + 1,
      reasonHeadingIndex >= 0 ? reasonHeadingIndex : normalized.length,
    )
    .filter(Boolean)
    .join("｜")
    .replace(/^[-*]\s*/, "");
  const profileItems = profileText
    .split("｜")
    .map((item) => item.trim())
    .filter(Boolean);
  const reason =
    reasonHeadingIndex >= 0
      ? lines
          .slice(reasonHeadingIndex + 1)
          .filter(Boolean)
          .join(" ")
      : "";

  return (
    <div className="product-recommendation-response__intro">
      {lead.length > 0 ? (
        <p>
          {renderMessageContent(
            neutralizeUnverifiedAppliedHeadings(lead.join("\n")),
          )}
        </p>
      ) : null}

      <section className="product-recommendation-response__profile">
        <span>本次需求摘要（請確認）</span>
        <div>
          {profileItems.map((item) => (
            <small key={item}>{item}</small>
          ))}
        </div>
      </section>

      {reason ? (
        <section className="product-recommendation-response__reason">
          <span>適合你的原因</span>
          <p>{renderMessageContent(reason)}</p>
        </section>
      ) : null}
    </div>
  );
}

export const ReadableAssistantMessage = memo(function ReadableAssistantMessage({
  content,
  products,
}: {
  content: string;
  products?: RecommendationProductEvidence[];
}) {
  const recommendations = parseProductRecommendations(content);

  if (!recommendations) {
    return (
      <div className="chat-prose">
        {neutralizeUnverifiedAppliedHeadings(content)
          .replace(/\r\n?/g, "\n")
          .trim()
          .split(/\n\s*\n/)
          .filter(Boolean)
          .map((paragraph, index) => (
            <p key={index}>{renderMessageContent(paragraph)}</p>
          ))}
      </div>
    );
  }

  return (
    <div className="product-recommendation-response">
      {recommendations.introduction.length > 0 && (
        <ProductRecommendationIntroduction
          lines={recommendations.introduction}
        />
      )}

      <div className="product-recommendation-list">
        {recommendations.products.map((product) => (
          <ProductRecommendationCard
            key={`${product.number}-${product.title}`}
            product={product}
            evidenceProducts={products}
          />
        ))}
      </div>

      {(recommendations.hasConclusionDivider ||
        recommendations.conclusion.length > 0) && (
        <div className="product-recommendation-response__conclusion">
          {recommendations.hasConclusionDivider && <hr />}
          {recommendations.conclusion.map((line, index) => (
            <p key={`${line}-${index}`}>{renderMessageContent(line)}</p>
          ))}
        </div>
      )}
    </div>
  );
});
