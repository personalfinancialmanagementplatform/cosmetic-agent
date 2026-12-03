# 知識地圖成分與商品入口

2026-12-02：本機實作，讀取 Aura 既有商品資料，沒有新增或修改 Aura 節點／關係。

## 操作與範圍

知識地圖點選「乾燥脫皮」或「保濕」節點後，摘要面板列出甘油、玻尿酸、神經醯胺的商品入口。直接點選這三種成分節點，則顯示含該成分的商品，每頁六筆，可翻頁並開啟商品／成分來源。Demo 模式不查商品。依使用者要求，已撤回獨立商品區與「查看商品 ↓」按鈕，恢復節點摘要內的呈現方式。

## 查詢契約

`GET /api/knowledge/products/{node_id}?offset=0&limit=6`

- 支援 `concern_dry_flaky_skin`、`need_hydration`、`ingredient_glycerin`、`ingredient_hyaluronic_acid`、`ingredient_ceramide`。
- 入口必須是唯一、已審核且已發布的 `BlinkKGv1` 節點。乾燥與保濕的成分選項沿用已審核、已發布的 `RELEVANT_TO_CARE`／`SUPPORTS_NEED` 關係。
- 圖譜成分與商品庫 Ingredient 為兩套資料。使用上述三個 ID 的明確中英文名稱對應，經由既有 `Product-[:CONTAINS]->Ingredient` 讀取商品；不以模糊字串匹配，也不把兩套節點合併。
- 商品必須同時在 `ingredients_inci` 或 `ingredients_list` 留有完整成分名稱，具備 SKU、名稱與 HTTP(S) 來源，且屬於明確列入的外用商品類型。未知類型與口服商品不展示。
- 第一階段不將 Sodium Hyaluronate、Ceramide NP 等個別衍生物自動等同於玻尿酸或神經醯胺。
- 回應包含 `ingredients`、`products`、`offset`、`has_more`、`notice`；無商品為空清單，資料來源故障回 503，未支援或不可公開節點回 404。
- 商品只表示商品庫記錄含此成分，不代表效果、適用性或個人推薦。資料可能為完整配方或商品重點成分，介面以來源文字區別；不展示未核對的價格／庫存。

## 程式位置

- `app/repositories/knowledge_product_repository.py`：唯讀、精確對應、商品篩選及來源白名單欄位。
- `app/api/routes/knowledge_explorer.py`：沿用知識圖譜功能開關，新增限流及逾時控制。
- `frontend/lib/knowledge-products.ts`：限時回應讀取與格式／來源網址檢查。
- `frontend/components/KnowledgeProducts.tsx`：商品面板、成分切換及分頁；切換或卸載時取消舊請求。
- `frontend/app/knowledge-map/page.tsx`：節點摘要內掛載商品面板。

## 驗證

- 後端 mock：`tests/test_knowledge_products.py` 與 `tests/test_knowledge_explorer_routes.py`，25 項通過。
- 前端離線：`tests/knowledge-products.mjs` 與 `tests/knowledge-request-flow.mjs`，43 項通過。
- TypeScript `tsc --noEmit --incremental false` 通過。
- 本機 8010 透過既有 runtime 腳本重載；`/livez` HTTP 200。
- 經本機 3000 代理實讀 Aura：乾燥脫皮、保濕各回三種成分；三種成分各回六筆商品，均有後續頁；甘油第二頁回六筆。
- `/knowledge-map` 開發頁編譯及 HTTP 200 通過。本聊天無本機瀏覽器控制權，尚未完成實際畫面點擊／視覺驗收。
- 未呼叫 GPU／模型，未執行全平台狀態或效能測試，未部署或推送 GitHub。

## 2026-12-03 GitHub 整合

以 GitHub `main` 的 `7a3196d` 為基底，在獨立工作樹整合 B 區發布資料、收據、短名稱提案與商品入口。保留該版的前端樣式、`data-knowledge-map` 標記及儲存庫整理結果；沒有帶入本機 `.env`、虛擬環境或 Next 產生檔。短名稱提案仍未套用 Aura。

整合後的 25 項後端 mock、43 項前端相關測試、TypeScript 一般與 strict 檢查、ESLint、既有 Prettier 檢查通過；七份 B 區 patch 通過離線 schema 驗證及現有收據雜湊比對。main 原有三個首頁相關檔案只經 Prettier 格式化，沒有功能改動。將商品前端 mock 測試加入既有 CI。

此整合不重啟本機或遠端服務，不執行 Aura 匯入或 GPU 請求。上述 2026-12-02 的線上結果為歷史驗收；整合版尚未重新做瀏覽器點擊或線上就緒驗收。
