# BLINK AI · Cosmetic Agent

**結合個人化推薦、知識圖譜與膚況追蹤的保養助理。**

BLINK AI 將使用者的需求、膚質與保養紀錄連結到商品及成分證據，提供對話式商品搜尋、肌膚知識查詢、知識地圖與長期紀錄介面。專案涵蓋 Next.js 前端、FastAPI 後端、Agent 協作、資料持久化及模型服務整合。

`Next.js` · `TypeScript` · `FastAPI` · `PostgreSQL` · `Neo4j` · `Redis` · `Graph RAG`

> 本頁說明 `main` 分支的功能與架構。正式前端由 Vercel 發布，AI-Stack 後端另行更新。

## 產品流程

| 使用情境 | 實作重點 | 原始碼入口 |
|---|---|---|
| 對話式商品推薦 | 依同一段對話中的膚質、品類、功效與預算推薦商品。先問「乾肌保濕面膜」，再問「500 元以內」，會沿用前面的條件篩選；需求模糊時可追問，找不到符合條件的商品時會告知 | [對話前端](frontend/app/chat/page.tsx) · [Root Agent](cosmetic-agent/agents/root/orchestrator.py) |
| 肌膚知識與成分探索 | 結合圖譜、語意檢索與來源資料，呈現關係與解釋 | [知識查詢管線](cosmetic-agent/app/services/knowledge_query_pipeline.py) · [知識地圖](frontend/app/knowledge-map/page.tsx) |
| 膚況追蹤與報告 | 將文字紀錄轉成結構化資料，依區域與時間呈現 | [膚況服務](cosmetic-agent/agents/skin_tracking/service.py) · [報告頁](frontend/app/skin-report/page.tsx) |
| 會員與日常互動 | 登入、個人資料、偏好、測驗與每日簽到 | [API 路由](cosmetic-agent/app/api/routes/) · [PostgreSQL repositories](cosmetic-agent/database/postgres/repositories/) |
| 照片輔助分析 | 照片觀察列出候選膚況與部位；細部位置缺乏依據時顯示待確認。啟用 MSL 且有結果時，另顯示臉部網格、分區分數與地圖 | [照片頁](frontend/app/skin-photo/page.tsx) · [服務實作](experiments/skin-vlm/photo_service.py) |

原始照片觀察與 MSL 分區共用「填寫膚況紀錄」入口。登入後可將本次照片的候選觀察帶入草稿，逐筆確認、調整部位或略過，再儲存。MSL 分數與網格只供畫面檢視。[草稿欄位與轉換](frontend/lib/skin-photo-draft.ts)

以上是原始碼已有的功能範圍。完整展示需要帳號、資料庫、經審查的商品／圖譜資料與外部服務設定；照片模型的研究結果與上線品質另有驗收門檻。

## 系統架構

```mermaid
flowchart LR
    UI[www.blinkai.tw · Vercel / Next.js] --> Tunnel[api.blinkai.tw · Cloudflare Tunnel]
    Tunnel --> Nginx[AI-Stack · Nginx 80]
    Nginx --> API[FastAPI 8010 · 身分與請求控制]
    API --> Flow[Root / Product / Knowledge / Skin Agents]
    API --> PG[(PostgreSQL · 會員與紀錄)]
    API --> Redis[(Redis · 限流與工作狀態)]
    Flow --> Graph[(Neo4j · 商品與知識圖譜)]
    Flow --> Clients[模型與外部服務 Clients]
    Clients --> Text[文字生成服務]
    Clients --> GPU[MI300X · Embedding / 照片模型]
```

正式站的前端由 Vercel 提供，登入、對話與膚況紀錄由 AI-Stack 的 FastAPI 處理。Mac 開發環境可在本機執行前後端，再透過 SSH 轉發連到私有模型服務。部署位置與各環境的操作方式見[平台操作入口](PLATFORM_README.md)。

## 值得閱讀的工程設計

- **將流程與證據拆開：** [知識檢索服務](cosmetic-agent/app/services/knowledge_retrieval_service.py)負責蒐集圖譜資訊，查詢管線處理中心節點與關係政策，避免讓 UI 承擔檢索規則。
- **控制昂貴請求：** [admission](cosmetic-agent/core/admission.py)、[請求安全層](cosmetic-agent/app/security/)與[模型 clients](cosmetic-agent/app/clients/)提供排隊、額度、逾時及連線重用；不同路徑的限制仍需逐一維護。
- **可追溯的知識資料：** [圖譜 Schema](cosmetic-agent/docs/architecture/KNOWLEDGE_GRAPH_SCHEMA.md)與[分批匯入／回復紀錄](cosmetic-agent/docs/architecture/TOPIC_A_PRODUCTION_RELEASE_2026-12-01.md)保留來源、審查與回讀證據。
- **分開驗證層級：** 本機以指定範圍的離線／mock 檢查為主；[CI 定義](.github/workflows/platform-validation.yml)在 push／PR 執行輕量品質與隔離回歸；完整建置／容量流程需手動選擇。歷史測試成績與本次靜態診斷分開記錄。

## 五分鐘閱讀路線

1. 從本頁了解產品與架構，再看[功能與 API 驗收表](cosmetic-agent/docs/architecture/PLATFORM_FUNCTION_ACCEPTANCE_2026-12-01.md)。
2. 選一條流程閱讀：`app/api/routes/chat.py` → `agents/root/orchestrator.py` → 對應 Agent／service。
3. 看[圖譜資料結構](cosmetic-agent/docs/architecture/KNOWLEDGE_GRAPH_SCHEMA.md)與[離線測試範例](cosmetic-agent/tests/test_knowledge_grounding_contract_offline.py)，了解證據如何被檢查。
4. 看[工程診斷與優先順序](cosmetic-agent/docs/architecture/ENGINEERING_AUDIT.md#portfolio-audit-2026-12-02)，了解現有取捨與下一步。

## 專案導覽

```text
frontend/                    Next.js 頁面、元件、API clients
cosmetic-agent/
  api/                       相容 ASGI 入口與組裝
  app/                       HTTP routes、services、clients、安全控制
  agents/                    對話與領域流程
  database/postgres/         Schema、migrations、repositories
  tests/                     回歸與離線檢查
  scripts/ingredients/       成分擷取與離線解析
  scripts/commerce/          手動資料維護（不作為自動測試）
  docs/architecture/         架構、資料契約與交付證據
ops/runtime/                 現行部署控制入口
experiments/skin-vlm/        照片服務與研究程式
ops/diagnostics/             盤點與診斷工具
ops/recovery/                復原／遷移工具
data/                        來源資料
output/                      審查／交付產物
```

`ops/diagnostics/` 集中盤點工具，`ops/recovery/` 保存復原腳本；AI-Stack 與本機服務的啟停由 `ops/runtime/` 管理。公開的模型瀏覽器資產、授權聲明、SQL migration 與 recovery scripts 各有用途，不以檔案大小或日期判斷能否刪除。

## 開發與驗證

- 前端環境與 API 來源：[frontend/README.md](frontend/README.md)。
- 後端責任邊界與相容入口：[cosmetic-agent/ARCHITECTURE.md](cosmetic-agent/ARCHITECTURE.md)。
- 啟停、部署與私有資料還原：[PLATFORM_README.md](PLATFORM_README.md)。
- 完整文件入口：[架構文件導航](cosmetic-agent/docs/architecture/README.md)。

本機不要用啟動模型、整套 pytest、Next build 或反覆推論來確認進度。已有且未受修改影響的檢查不重跑；GPU 與離線驗證規則見 [AGENTS.md](AGENTS.md)。

## 目前限制

大型聊天狀態、全域 CSS 與部分 Agent 仍需進一步拆分；管理端 I/O、數值驗證及審查檔案並行寫入已完成第一輪修復。詳見工程診斷，不以歷史驗收數字宣稱目前版本全面通過。

私密設定、會員資料、資料庫備份與模型權重不隨程式提供。還原步驟以 [平台操作文件](PLATFORM_README.md) 為準；公開範例影像與瀏覽器模型的授權資訊隨資產保存。

## 新檔案放哪裡

根目錄只保留介紹、操作入口、工作規則與必要設定。API／服務放在 `cosmetic-agent/`；UI 放在 `frontend/`；診斷與復原工具放在對應 `ops/` 子目錄。不要新增另一組根目錄 agents、core 或舊啟動器。

成分解析：`python cosmetic-agent/scripts/ingredients/parse.py <input.json>`，可指定 `--output-dir`。擷取工具 `scripts/ingredients/scrape.py` 需要明確執行並設定 `FIRECRAWL_API_KEY`；不在 import 或 CI 時發送請求。

`python cosmetic-agent/scripts/check_repository_layout.py` 檢查散落入口、備份產物、私密設定與特定憑證格式；不是完整安全掃描。歷史中已曝光的憑證仍需撤銷。
