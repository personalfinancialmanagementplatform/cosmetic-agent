"use client";

import { useEffect, useState } from "react";
import {
  loadKnowledgeProducts,
  PRODUCT_NODE_IDS,
  type KnowledgeProducts as ProductResult,
} from "@/lib/knowledge-products";
import styles from "./KnowledgeProducts.module.css";

export default function KnowledgeProducts({
  nodeId,
  demoMode,
}: {
  nodeId: string;
  demoMode: boolean;
}) {
  if (demoMode || !PRODUCT_NODE_IDS.has(nodeId)) return null;
  return <ProductPanel key={nodeId} nodeId={nodeId} />;
}

function ProductPanel({ nodeId }: { nodeId: string }) {
  const [target, setTarget] = useState(nodeId);
  const [offset, setOffset] = useState(0);
  const [data, setData] = useState<ProductResult | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setData(null);
    setError("");
    void loadKnowledgeProducts(target, offset, controller.signal)
      .then((result) => {
        if (!controller.signal.aborted) setData(result);
      })
      .catch((err) => {
        if (!controller.signal.aborted)
          setError(
            err instanceof Error ? err.message : "商品資料暫時無法載入。",
          );
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [target, offset]);

  function selectIngredient(id: string) {
    setData(null);
    setError("");
    setLoading(true);
    setOffset(0);
    setTarget(id);
  }

  return (
    <section
      className={styles.panel}
      aria-label="成分相關商品"
      aria-busy={loading}
    >
      <h3>
        {data?.ingredients.length ? "從保濕成分找商品" : "含此成分的商品"}
      </h3>
      {target !== nodeId && (
        <button
          type="button"
          className={styles.back}
          onClick={() => selectIngredient(nodeId)}
        >
          返回成分選擇
        </button>
      )}
      {loading && <p role="status">正在查詢商品成分紀錄…</p>}
      {error && <p role="alert">{error}</p>}
      {!loading && data && (
        <>
          {data.ingredients.length > 0 ? (
            <div className={styles.ingredients}>
              {data.ingredients.map((i) => (
                <button
                  type="button"
                  key={i.id}
                  onClick={() => selectIngredient(i.id)}
                >
                  {i.name}商品
                </button>
              ))}
            </div>
          ) : (
            <>
              <p className={styles.caption}>{data.node_name} · 商品成分紀錄</p>
              {data.products.length === 0 ? (
                <p>目前沒有符合條件且有來源連結的商品。</p>
              ) : (
                <ul className={styles.list}>
                  {data.products.map((p) => (
                    <li key={p.id} className={styles.card}>
                      <span className={styles.meta}>
                        {[p.brand, p.category].filter(Boolean).join(" · ")}
                      </span>
                      <a
                        className={styles.name}
                        href={p.source_url}
                        target="_blank"
                        rel="noopener noreferrer"
                      >
                        {p.name}
                      </a>
                      <span className={styles.match}>
                        紀錄成分：{p.matched_ingredient}
                      </span>
                      <a
                        className={styles.source}
                        href={p.ingredient_source_url}
                        target="_blank"
                        rel="noopener noreferrer"
                      >
                        {p.evidence_kind === "ingredient_list"
                          ? "查看成分來源"
                          : "查看商品標示來源"}{" "}
                        ↗
                      </a>
                    </li>
                  ))}
                </ul>
              )}
              {(offset > 0 || data.has_more) && (
                <nav className={styles.paging} aria-label="成分商品分頁">
                  <button
                    type="button"
                    disabled={offset === 0}
                    onClick={() => {
                      setData(null);
                      setLoading(true);
                      setOffset((n) => Math.max(0, n - 6));
                    }}
                  >
                    上一頁
                  </button>
                  <span>第 {Math.floor(offset / 6) + 1} 頁</span>
                  <button
                    type="button"
                    disabled={!data.has_more}
                    onClick={() => {
                      setData(null);
                      setLoading(true);
                      setOffset((n) => n + 6);
                    }}
                  >
                    下一頁
                  </button>
                </nav>
              )}
            </>
          )}
          <p className={styles.notice}>{data.notice}</p>
        </>
      )}
    </section>
  );
}
