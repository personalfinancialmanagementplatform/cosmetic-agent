# 2026-11-28 主線、功能資料與部署修復稽核

本次依 GitHub 實際 refs、原始碼與已提交的交付紀錄核對。沒有啟動網站、後端、資料庫或模型，沒有發出推論、SSH、寄信或線上資料寫入。下列「已有」表示程式存在，不表示本次已驗收線上功能。

## 正確專案與分支

遠端為 `https://github.com/personalfinancialmanagementplatform/cosmetic-agent.git`，預設分支 `main`。已 fetch 分支並於結束前再次用 `git ls-remote` 核對下列完整 SHA。GitHub PR、保護規則與 CI 狀態未取得，因此不宣稱 PR 已合併或 CI 全綠。

| 分支／工作區 | 核對的提交 | 作者與時間（UTC+8） | 判讀 |
|---|---|---|---|
| main | `03f45713c1259005746474fb4b86eef196e2ca39` | 郭孟綺，11/25 15:10 | 最新主線；知識 Agent 結構化失敗處理 |
| 1115 | `6d317b25416a36c8bbd6e7674394c9f84111f6bd` | tzu0713，11/25 21:33 | 登入路由與延後建立模型客戶端；不是 main 的單純後繼 |
| deploy/blink-ai-recovery-2026-11-07 | `1e85f6f29e6b4fbff467743f58d461a4fbeda12d` | nanachen00，11/18 00:08 | 照片 GPU API 接線分支 |
| 原本本機 feature/qiao-skin-report-v6 | `b21a2dd5bc9acb67b1607214d71e896e8a0ea95f` | 8 月版本 | 已大幅落後；保留原本未提交修改，不拿它判斷組員現況 |

`main...1115` 雙向差異為 **16 / 11** 筆提交。`1115` 另外包含 JiaShien 11/23 的 vLLM 建置記憶體／依賴修復；本次未執行 GPU 建置，也未直接搬整個分支覆蓋 main。主線已包含 nanachen00 11/18 的 hosted photo API 更新與喬 11/17 的商品推薦／AI 工作流程更新。

修復工作區：`/Users/qiao/cosmetic-agent-release-audit`，分支 `codex/production-hardening-20261128`，基於上述 main SHA。修改尚未 commit、push 或部署。原工作區 `/Users/qiao/cosmetic-agent` 完整保留。

## 功能與資料缺口

| 功能 | 最新 main 已有的實作 | 還需補齊／確認 |
|---|---|---|
| 密碼登入、Google／LINE、會員初次設定 | `app/api/routes/auth.py`、`oauth.py`、前端 login 與 success pages | 實際 OAuth provider 設定、HTTPS callback、cookie origin 一致性；1115 的本機登入流程與較早分支修改尚未整合驗收。不能只套最末提交就宣稱修好所有 OAuth |
| Email 註冊／找回密碼 | email_registration、password_recovery routes 與 SMTP mailer | SMTP 帳號、寄件地址、註冊／重設簽章密鑰、寄達與單次 token 驗收。本次補設定範本，不寄信 |
| 個人資料、偏好、人格測驗、簽到 | profile、recommendation_preferences、quiz、daily_checkin routes 與 PostgreSQL repositories | 正式資料庫 migration、既有資料還原、會員間權限隔離的正式驗收。不是只有 localStorage 模擬 |
| 商品推薦與審查 | product_search 主聊天流程、admin/products、product_review_service | 私有商品審查資料檔、完整配方與官方來源、配方市場、價格日期、審查決策及 Neo4j 商品／向量資料；目前無法從 Git 得知正式商品數量與完整率 |
| 膚況知識與聊天 | `/chat?flow=skin_consult`、GraphRAG、對話與背景工作 API | Neo4j 資料、向量索引版本、來源／引用品質、多輪驗收；本次未呼叫 embedding 或聊天 |
| 知識地圖 | 現行 page.tsx、後端 knowledge explorer 與 snapshot | Git 有 `data/knowledge_graph/v1/knowledge_map.json`，但正式預設 `neo4j-reviewed`，不能把靜態 JSON 存在當成正式圖譜就緒 |
| 肌膚記錄、報告、照片分析 | skin_records／skin_tracking、skin-photo 網頁與受限代理 | 真實手機、多膚色與稀有特徵的人工標註與來源授權；驗證集／test 隔離及品質門檻。11/17 交付紀錄載明研究 adapter 未達門檻、未部署；不能以公開範例成功等同品質達標 |
| 每日內容 | daily_contents、admin/content | 每天需要可用、已發布且啟用的 beauty_tip 與 dermatologist_faq 各一筆。前端有保底文字，不能據此判斷資料庫每日內容已備妥 |
| 舊獨立流程 | `/products` 是明確標示的固定虛構商品頁；`/skin-consult` 是規則式互動示範 | 正式流程已在首頁連到 `/chat?flow=product_search` 與 `skin_consult`。舊 URL 應後續統一導向正式流程；本次暫停新增功能測試，未將示範冒充完成的 API 功能 |
| 會員資料管理與說明 | 有登出、對話／肌膚記錄刪除、社群帳號解除綁定 | 本次靜態盤點未找到獨立隱私／服務說明頁、會員自助帳號刪除／完整資料匯出入口。需先明確負責人、聯絡方式、保留期限、照片／對話使用方式及刪除範圍，再實作對應流程 |

上述依 [API 原始碼索引](API_SOURCE_INDEX.md)、`frontend/app/` 與 [11/17 交付紀錄](PLATFORM_DELIVERY_PLAN.md) 查核；歷史驗收數字沒有當成本次新測結果。

## 要交付哪些資料

以下商品檔案在這次乾淨主線 checkout **0 / 8** 存在。這符合私有 runtime data 不進 Git 的備份原則，但部署／搬機必須另行還原。不是「正式資料庫目前是空的」的結論。

位於 `cosmetic-agent/data/product_review/`，或透過 `PRODUCT_REVIEW_DATA_DIR` 指定私有目錄：

- `product_catalog_seed_2026.json`
- `product_catalog_seed_historical_2024_2026.json`
- `product_catalog_crawled_candidates.json`
- `product_trend_sources_2024_2026.json`
- `brand_market_registry.json`
- `product_name_registry.json`
- `product_review_decisions.json`
- `product_verified_enrichments.json`

依來源實際使用的資料集還原，並核對 manifest、數量、版本與 checksum，不應為了湊齊檔名建立虛假的空資料。`product_review_service._read_json` 遇缺檔會使用 fallback，因此啟動成功也可能只顯示空審查庫。

商品補件欄位：穩定識別碼、正式品名／別名、品牌、容量、配方市場、官方 URL、完整 INCI 原文與正規化成分、成分來源與取得日期、價格／幣別／價格日期、功效證據、審查人／日期／狀態。主打成分不能取代完整 INCI；資料不全時不能宣稱已排除全部過敏原。

部署資料包還需要：PostgreSQL schema/migration 版本與加密備份、Neo4j 資料／索引與 embedding 版本、Redis 持久化與復原設定、每日內容發布資料、模型 revision/checksum 與獨立備份紀錄。密鑰只放部署環境；本次未讀出或修改正式 `.env`，不要把帳密貼到聊天或提交 Git。

## 本次完成的修復

1. `verify_platform.sh` 原本會連續發出 TAIDE、embedding、GraphRAG、照片推論；已移除此流程。預設只核對離線索引，不讀 `.env`，並以 exit 2 明確保留「尚未線上驗收」狀態；`--status` 才讀取既有服務狀態。
2. `validate-platform.sh` 預設只執行這次有界限的 mock 回歸；完整 pytest、研究契約與 frontend build 需 `--full-ci` 且位於 CI。本機不會因日常驗證誤跑整套。
3. 會員代理補上 15 秒總期限、64 KiB 請求上限、1 MiB 回應上限、用戶取消傳遞、來源檢查、路徑限制、no-store、單次請求及不洩漏上游錯誤；保留 OAuth redirect、多個 Set-Cookie 與 Retry-After。
4. 把三處登入回跳檢查統一到 `lib/safe-next-path.ts`，阻擋反斜線與控制字元造成跨站跳轉。
5. 選擇性採用組員 `6d317b2` 延後建立 Terra SDK 的做法，保留主線測試／呼叫端注入 client 的相容性。舊 `ask_model` 入口共用同一連線、逾時與重試設定，移除直接執行檔案就發模型請求的範例。SDK 延後建立不是 GPU 硬體保護。
6. 移除 96 個知識地圖歷史副本／patch／舊測試／輸出／失效 symlink，以及 1 個空 Python 檔；現行知識地圖及正式後端測試保留。約 1.30 MB 的歷史檔案，Git 基線可還原；詳見 [移除清單](REMOVED_ARCHIVES_2026-11-28.md)。
7. 產生 **92 個 HTTP 裝飾器定義、176 個模組的公開函式／類別，以及 4 個 Next.js route 檔** 的離線索引。它不是 live OpenAPI，也不證明所有定義已掛載；不以無靜態呼叫判定 API 可刪除。
8. 補 OAuth／SMTP 設定範本與私有商品資料目錄說明，修正 AGENTS 的過期部署埠／位置，保存 GPU 限制。

## 工作模式與效能判斷

日常維護：讀原始碼、查 Git refs、隔離 mock、指定測試與有界限的靜態檢查。部署狀態：明確指定 `--status`，只檢查既有服務，不啟動／重啟。模型品質：另外確認目標、執行位置、既有程序、單次上限、逾時與停止條件，經使用者明確要求後才執行。

目前主線已具備 Redis admission／工作狀態、HTTP 連線池、查詢快取與確定性標題；不應再另造一套重複入口。這次清除無用 TypeScript 副本並延後 SDK 初始化，減少不必要掃描／初始化工作，**未進行效能壓測，沒有新延遲或吞吐提升百分比**。11/17 文件仍記有商品單一內容 chunk 與有限的小樣本時延，商品真正串流與長期流量表現應待既有觀測資料確認後優化，不用重複 GPU 測試猜測。

## 驗證結果與尚未通過的上線條件

本次 **16 項不同的離線回歸全部通過**：lazy/shared client 5 項、驗證腳本安全模式 4 項、會員代理／回跳 7 項。SDK 與上游 fetch 均為 fake；腳本測試在暫存目錄執行 stub。另通過新 transport／redirect helpers 嚴格 TypeScript 檢查、4 個修改頁面／route 的 TypeScript 語法檢查、shell 語法與 diff whitespace 檢查。索引產生過程只做 AST 解析。

Node 驗證環境是本機 v25.8.1，專案指定 v24.15.0；未安裝整套新依賴、未執行新主線完整 build／完整測試，也未取得此分支的遠端 CI 結果。修改的 syntax/type checks 使用原工作區現有 TypeScript 工具，沒有執行舊 Next.js app。

尚未可宣稱正式上線：需在指定部署主機核對 release/build 對齊、HTTPS／cookie／OAuth／SMTP、資料還原與權限隔離、可用備份與回復流程、健康狀態。未執行歷史 Linux 路徑的 status，也未對使用者既有服務送請求；這遵循根目錄 GPU／驗證限制，非驗收成功。

優先順序：先保存並審查本修復分支 → 確認資料包與帳號設定 → 指定 release 的 CI／建置驗收 → 核對實際部署狀態 → 最後再依授權範圍做必要單次功能驗收。暫停模型訓練、壓測與新功能品質測試。
