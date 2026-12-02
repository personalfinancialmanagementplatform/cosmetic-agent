# BLINK AI 前端

Next.js App Router、React 與 TypeScript 實作的保養助理介面。產品與系統概覽見[專案首頁](../README.md)，部署以[平台操作入口](../PLATFORM_README.md)為準。

## 主要入口

| 路徑 | 用途 |
|---|---|
| `/` | 功能入口 |
| `/chat?flow=product_search` | 對話式商品推薦 |
| `/chat?flow=skin_consult` | 肌膚知識諮詢 |
| `/knowledge-map` | 知識圖譜探索 |
| `/skin-record`、`/skin-report` | 膚況紀錄與報告 |
| `/skin-photo` | 照片擷取與分析 |
| `/login`、`/profile` | 會員登入與基本資料 |
| `/daily-checkin` | 每日簽到與內容 |

舊 `/products`、`/skin-consult` 都導轉正式對話並保留單一 message 參數；正式對話入口使用上表的 `/chat?flow=…`。

## 環境與依賴

Node 版本以 [.nvmrc](.nvmrc) 為準，使用本目錄自己的 [package-lock.json](package-lock.json)。安裝時從 `frontend/` 執行 `npm ci`；不要連結舊工作區的 `node_modules`。服務啟停統一使用 `ops/runtime/`，本機展示網址為 `http://localhost:3000`。

API 來源由 [lib/api-origin.ts](lib/api-origin.ts) 與 [next.config.mjs](next.config.mjs) 決定：

| 設定 | 用途 |
|---|---|
| `NEXT_PUBLIC_LOCAL_API_BASE_URL` | localhost 瀏覽器 API 來源，預設空字串，使用同源 `/api` |
| `BACKEND_API_URL` | 開發期 rewrite 的上游，預設 `http://127.0.0.1:8010` |
| `LOCAL_BACKEND_OVERRIDE=1` | 明確指定 loopback 後端；也適用本機 production 模式 |
| `DEV_MEMBER_AUTH_API_BASE_URL` | 開發期會員代理上游，預設 `http://127.0.0.1:8010` |
| `NEXT_PUBLIC_API_BASE_URL` | 公開瀏覽器 API 來源；正式 rewrite 設定需另外核對 |
| `MEMBER_AUTH_API_BASE_URL` | production 會員代理上游 |
| `NEXT_PUBLIC_USE_MOCK` | 僅部分 API helper 的展示分支，**不代表整個應用離線或封鎖外部連線** |

[.env.example](.env.example) 提供同源本機 API 與 `8010` 後端範例；這不是可離線執行整個應用的設定。本次只更新範本，沒有修改現有 `.env` 或 `.env.local`。後端與認證設定只使用 `cosmetic-agent/.env`。不要把密鑰放進 `NEXT_PUBLIC_*`。

## 程式責任

- `app/`：頁面與 Next.js server routes。
- `components/`：共用 UI。
- `lib/api.ts`：主要業務 API／SSE client；`lib/*-api.ts` 保留領域封裝。
- `lib/auth-client.ts`：會員狀態；本機 cookie 請求經同源 `/member-auth` 代理。
- `lib/api-origin.ts`：瀏覽器與會員代理的來源選擇。
- `tests/`：指定範圍的 mock、契約及部分 HTTP smoke scripts；不是所有檔案都可離線執行。

## 驗證方式

只有相關程式修改後才執行指定檢查。型別檢查為 `npm run typecheck -- --incremental false`；mock 測試需先檢查各 script 的隔離條件，例如 `test:deployment`、`test:recovery`。本工作區沒有通用 `test:offline` script。

完整 build、服務啟動、HTTP smoke 與模型推論不是日常靜態檢查。先遵循[工作規則](../AGENTS.md)，再依修改範圍選擇驗證；本次已完成第一輪模組拆分與離線檢查，未啟動前端或模型。

## 首頁與模組維護

唯一首頁為 `app/page.tsx`；手機球形滑動在 `components/home/FeatureCarousel.tsx`，幾何計算在 `lib/home-carousel.ts`。桌面是同一頁的 responsive layout。不要重新加入舊首頁或歷史 CSS patch 副本。

聊天入口只組合工作區；UI 在 `components/chat/`，狀態／取消／flow 在 `hooks/use-chat-*.ts*`，純資料處理在 `lib/chat/`。新樣式優先 CSS Modules；既有 `app/styles/` 依入口 import 順序載入，搬移不代表已消除全域依賴。

前端這輪的離線檢查可針對修改選用：

```sh
node --test --test-concurrency=1 --test-timeout=5000 tests/home-carousel.mjs tests/chat-request-flow.mjs tests/chat-performance.mjs
node tests/source-contracts.mjs
```

`chat-performance.mjs` 預設只驗證行為，額外比較迴圈必須明確傳入 `--benchmark`；日常不需要重跑。已通過且無相關修改的檢查不重跑。

## 自動品質門檻

- `npm run lint`：app／components／hooks／lib 的 Hooks 順序與基本正確性；已抽離的小型 Hooks 另查 effect dependencies。
- `npm run typecheck:strict`：針對 tsconfig.strict.json 明列模組啟用 strict 與索引缺值檢查；尚未宣稱全站 strict。
- `npm run format:check`：本次重構區域的固定格式。
- `npm run test:cleanup`：有時間上限、串行、無真實模型的指定回歸。

已接入 push／PR 工作流程；版本由 package-lock 鎖定。不要以全面 formatter 覆蓋尚未遷移的使用者程式。
