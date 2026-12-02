<a id="portfolio-audit-2026-12-02"></a>

# 工程診斷與整理進度

更新：2026-12-02。維護來源為 `knowledge/topic-a`，整理分支為 `chore/repository-cleanup-20261202`。以下是原始碼與離線檢查結果，尚未部署；沒有啟動模型、GPU、後端或瀏覽器。使用者既有未提交修改及其他正在進行的維運修改沒有覆蓋或算成本次成果。

## 版本與正確前端

- 遠端以 `git ls-remote` 與 fetch 核對：main `536023399952262917066b6c982dc7822d1eceff`；新版基線 `3aff751287f51df9880c1ace3a258f3d578e043b`。雙向差異 1 / 20 commits，不能直接用任一分支覆蓋另一個。
- 使用者最後確認的辨識條件是「首頁球形卡片左右滑動」。兩個分支的首頁原始碼相同；此互動原本在手機寬度 ≤768px 啟用，桌面使用同一頁的響應式版面，不是兩份首頁。
- 已將 main 的 1115 桌面修正與圖片選擇性整合；保留新版知識圖譜、會員代理與聊天修復。沒有把 main 的 96 個已清除的知識地圖舊稿帶回來。
- 唯讀核對本機 3000 的既有 listener：工作目錄為 `/Users/qiao/cosmetic-agent-release-audit/frontend`，不是舊工作樹。沒有送 HTTP 請求或重啟。
- 唯一首頁入口是 `frontend/app/page.tsx`，球形互動在 `components/home/FeatureCarousel.tsx`／`lib/home-carousel.ts`；天氣在 `hooks/use-home-weather.ts`。
- `/skin-consult` 已是正式聊天的相容導轉；`/products` 的虛構商品 UI 已移除，改為正式商品流程導轉。正式商品入口是 `/chat?flow=product_search`。

## 已完成修正

| 問題 | 現在的行為 |
|---|---|
| 風險規則查詢失敗回傳空警告 | `RiskRuleTool` 將查詢／結果迭代失敗轉成 `KnowledgeServiceUnavailable`，不冒充查無風險。 |
| async 管理 API 同步 I/O | 四個 mutation endpoint 先在 threadpool 驗證管理身份，再解析請求；完整同步交易／檔案操作在 threadpool 執行，維持交易邊界。 |
| priority／價格數值缺口 | Pydantic schema 限制狀態列舉、priority 0–1000、有限且非負價格；拒絕 bool、NaN／Infinity、非 object 與空更新；錯誤訊息不回顯原始輸入。 |
| 商品審查跨程序 lost update | 穩定獨立鎖檔協調 read-modify-write，唯一暫存檔、fsync 與 atomic replace；損壞決策檔拒絕寫回。完整更新另有 fail-fast operation lock，避免重複外部匯入。 |
| 列表反覆讀完整商品資料 | 單一有界 catalogue snapshot，以所有輸入檔案版本失效；回傳深拷貝，建構期間變更拒絕發布不一致快照。 |
| 報告模型批次失敗仍補送 | 模型呼叫失敗停止後續批次；資料解析失敗另行處理。預設未啟用同步模型，驗證只用 fake。 |
| 簽到頁諮詢入口缺失 | 補回可點擊的「開始膚況諮詢」，導向正式 chat flow。 |

檔案鎖適用 macOS/Linux 的共享本機檔案系統，不提供多主機分散式交易；若部署到不同主機各自持有 JSON，仍需 PostgreSQL 等共用交易儲存。

## 清除範圍

本輪刪除 827 個原追蹤檔案，其中 44 份 Markdown（不含本報告改名）：

- 817 個歷史實驗、舊引擎比較、一次性安裝／採集腳本與 `crawler.zip`；其中 `ops/` 814 個。四組 `p-sys1*` 凍結樹一併移除。
- 7 個過時架構／完成／效能／備份報告副本。有效操作入口、資料契約與當前交付證據保留。
- 兩個公開的舊 Python 文字副本，以及根目錄沒有 package.json 對應的空 package-lock.json。

刪除前核對現行 API、前端、runtime、CI 引用、候選檔案是否有未提交差異，以及本機程序命令是否引用候選。未操作遠端服務。可由基線 Git 物件還原；逐檔 hash 清單留在儲存庫外 `/Users/qiao/cosmetic-agent-legacy/audit-2026-12-02/deleted-history.json`。沒有再建立一整份原始碼備份。

未刪除當前資料匯入／回復包、migration、模型資產與授權、現行 `ops/runtime`／`ops/api`、使用者未提交輸出、共用 Git metadata 或執行中服務快取。這些不是因為名稱含日期就能視為暫存。

## 拆分結果與限制

行數取本機整理前的保存版本及目前檔案；不是把搬出的程式當成消失。

| 入口 | 整理前 | 現在 | 責任邊界 |
|---|---:|---:|---|
| globals.css | 17,505 | 29 | 有序載入 25 個樣式區塊，保留 cascade 順序 |
| chat/page.tsx | 4,555 | 21 | Suspense 與聊天工作區入口 |
| 首頁 page.tsx | 566 | 236 | 頁面組合；球形元件 191 行，天氣獨立 |
| Root orchestrator | 3,489 | 1,916 | 狀態、確認、追問、個人脈絡、商品呈現及單輪路由已抽離 |

聊天 UI、呈現、generation、request flow 與 session 分開；最大的 session Hook 仍為 1,169 行、訊息呈現 762 行，後續應繼續按歷史恢復／請求生命週期與卡片元件拆分。Root 的狀態機協調仍偏大。這是第一輪結構整理，不宣稱全專案已達最終結構。

CSS 另外用 PostCSS AST 移除 12 組相同 selector、條件與宣告的重複規則，共 69 行；其餘移動不降低總 CSS 下載量。沒有用「重複 selector」直接刪掉必要的 responsive／狀態覆寫，也沒有量測或宣稱頁面效能提升。CSS 行數多不等於瀏覽器一定掛掉；仍需分別檢查載入量、樣式計算、render 與外部請求。

## Coding style

- [PEP 8](https://peps.python.org/pep-0008/) 的行長建議是每行字元數，不是每檔行數上限；同一模組應一致，不能為格式破壞相容行為。
- [React custom Hooks](https://react.dev/learn/reusing-logic-with-custom-hooks)：將有明確用途的狀態與外部系統同步抽成 Hook；UI 與傳輸分開，避免僅將大檔原封搬到另一個名稱。
- [Next.js CSS](https://nextjs.org/docs/app/getting-started/css)：新頁面／元件優先 CSS Modules；global 只承擔共用規則。舊 cascade 逐區遷移，import 順序不任意重排。
- 本次新 Python 模組以 Ruff 0.14.10 格式化，新 TS／TSX 以 Prettier 3.6.2 格式化；未一次改寫使用者整個工作樹。沒有宣稱「業界規定每檔 300 行」。

## 離線驗證

- 後端邊界與商品審查：38 passed；Root 抽離模組 6 passed；聊天路由／商品條件 12 passed、9 subtests passed。分批針對相關改動執行，修正測試 fixture 後只重驗失敗範圍。
- 前端 typecheck 通過；聊天 request flow 7、首頁 carousel 3、unlocked content 4 個檢查通過；source contracts、訊息呈現／history behavior、recommendation truthfulness 通過。沒有執行 benchmark 模式。
- 新 Python 模組及 Root 的未定義名稱／語法靜態檢查通過。73 個保留／抽離的 Root 函式通過 AST 邏輯對照（忽略 docstring 格式及明確的服務注入）；外部服務由明確依賴注入。
- 初次檢查曾遇到隔離環境缺 opentelemetry、fixture 必填欄位、格式敏感的 source regex 與拆分後漏保留一個 import；皆已修正。沒有把失敗記錄刪掉或稱為首跑全綠。

隔離環境：Python 3.12，使用 `cosmetic-agent/requirements-cleanup-offline.lock` 的雜湊鎖定依賴。`scripts/verify_cleanup_offline.py` 封鎖 socket 與模型 SDK，30 秒總上限；可選 boundaries、catalogue、routing、entry、root，切勿直接跑整個 pytest。

## 尚待驗收／後續範圍

- 沒有前端 build、瀏覽器畫面驗收、正式資料庫或模型驗證，不能把來源修正等同線上已更新。
- GitHub branch protection 未核對；整理分支供審查，不代表已合併 main 或部署。其他使用者修改須按相依範圍審查。
- 仍有大型 profile／CustomerQuiz／AppShell、商品 run 與 OAuth callback；本輪沒有一併重寫。
- PostgreSQL 連線池、工具 driver lifespan、全站 TypeScript strict 與更完整的 lint 仍是後續工程項目；沒有以刪檔數量掩蓋它們。

## 第二輪：儲存庫入口與品質門檻

- 根目錄一般檔案由基線的 35 份降至 3 份（README、操作入口、AGENTS），必要隱藏設定另計。
- 移除根目錄舊 Agent／schema／監控副本、空原型、過時 supervisor 設定、8011 啟動器與一次性安裝包。
- 15 個有效工具集中至 ops/diagnostics、ops/recovery、scripts/commerce 與 ops/runtime，啟動引用同步更新；未啟動或修改模型設定。
- 兩份 parser 的主要邏輯相同、預設輸入不同；已合併為 CLI。損壞輸入拒絕輸出，缺風險資料改為未評估。
- 舊 crawler 的硬編碼 Firecrawl key 已移除，改讀環境變數；未測試有效性。若曾有效仍需撤銷／輪替；Git 歷史未重寫。擷取為單次請求、30 秒逾時、無重試。
- 來源目錄／暫存／私密設定／特定憑證格式檢查已加入 CI，不代表全面安全認證。
- ESLint 10.16.0、typescript-eslint 8.74.0、Hooks plugin 7.1.1 與 Prettier 3.6.2 已固定版本。基本 lint、指定模組 strict、全前端型別與格式通過。
- Ruff 檢查及格式涵蓋 17 個已重構 Python 檔案；先確認掃描清單非空。
- push／PR 跑輕量品質與隔離回歸；完整 build／capacity 改為 workflow_dispatch 明確選用，未在本機執行。
- 本輪相關驗證：repository／維護工具 4 個、舊網址導轉 4 個、首頁幾何 3 個測試與推薦呈現檢查通過。未受影響且已通過的測試沒有重跑。


## 2026-12-02 聊天延遲修正：離線驗證完成，等待啟用

本節只描述程式修改。尚未套用 Neon migration 0003、啟用 outbox 或重啟現有後端，亦未重新測量模型回答耗時。

- 三個聊天 API 都把已驗證的 Idempotency-Key 與限額檢查讀到的歷史交給本回合。訊息保存鍵包含帳號、對話、請求與角色；回合結束或失敗均清除暫存。這是訊息保存的冪等性，不是外部 API 的 exactly-once 承諾。
- 本機 canonical `.env` 的 PRODUCT_COPY_USE_LLM 已設為 0。沿用商品證據與確定性文案路徑；正在執行的程序尚未重新載入設定。
- psycopg-pool 3.3.0 已加入 requirements 與 hash lock。程序內連線池 min=0、max=4、取得逾時 5 秒、等待上限 32、閒置回收 60 秒。每個 repository scope 的交易結束即歸還，不持有連線等待 Zep／模型。
- 本回合的基本資料、偏好、分析與最新問卷以一次查詢共用，跨回合不共用；明確更新資料後會清除本回合快取。
- migration 0003 新增 chat_memory_state 與 zep_sync_outbox。每則訊息、近期歷史快照與同步工作在同一交易提交，合併為 3 次 SQL 往返（另有交易控制）。既有不完整 mirror 不冒充完整歷史；首次寫入時使用原 Zep 最近 200 則作為快照基底，保留原歷史資料。
- 背景工作按帳號順序處理，120 秒 lease、最多 5 次嘗試、指數退避；超過上限保留 dead 工作供查核。新訊息會喚醒本程序 worker，無工作時最長 600 秒才做恢復掃描，避免短週期輪詢一直維持免費 Neon compute 活躍。工作仍會消耗一般 Neon 運算用量。
- Zep v3 未確認提供 exactly-once 寫入契約。每則訊息攜帶穩定 marker，重試前查詢遠端以處理「已收件但回覆遺失」；此機制是至少一次傳遞與補送對帳，不能宣稱所有故障下絕不重複。
- 頁面與下一回合可直接讀到 PostgreSQL 已提交但尚未同步的訊息。改名也排入同一 outbox；刪除暫停該帳號同步並以 FK cascade 清除對應工作，避免工作完成後重建已刪除對話。暫停期限 5 分鐘，程序中斷不會永久卡住帳號。

離線驗證：`ops/runtime/test-chat-memory-offline.py` 使用私有 Unix socket 的拋棄式 PostgreSQL、合成帳號與假 Zep，15 個獨立情境通過；只重跑與後續修改相關的項目。14 個修改檔通過 AST 語法檢查。未載入模型、未呼叫 GPU、未連線雲端資料庫。結果見 `output/platform-repair-2026-12-02/chat-latency-implementation.json` 與 `chat-memory-offline-results.json`。

啟用順序：使用後端 Python 執行 `ops/runtime/chat-memory-outbox.py apply-schema`，確認成功後在 canonical `.env` 設定 `ZEP_SYNC_OUTBOX_ENABLED=1`，再透過 ops/runtime 只重啟已識別的本機後端。`status` 只輸出狀態計數／失敗工作編號與錯誤類型；查明原因後可用 `requeue --job-id ID` 重新排入 dead 工作。不得在未送達工作仍存在時直接關閉 outbox 或降版。sent 工作目前保留以維持冪等紀錄，另行規劃保存／封存政策後才能清理。

相關官方契約：[Psycopg pool](https://www.psycopg.org/psycopg3/docs/advanced/pool.html)、[Zep v3 message API](https://help.getzep.com/v3/sdk-reference/thread/add-messages-to-a-thread)。Postman 可做日後單次端到端量測；上述交易、重試與隔離驗證使用專用離線測試，沒有啟用 Collection Runner。

## Isolated review snapshot verification

The selected review branch combines main and knowledge/topic-a, then applies the cleanup. Unrelated in-progress Neon/outbox, tracing, backup and authentication edits remain in the original worktree. This exact review snapshot passed 60 backend offline tests (9 subtests), 24 frontend checks, typecheck, the strict subset, lint and format checks. No service, GPU, model request or frontend build was started. One upstream Starlette test-client deprecation warning remains.
