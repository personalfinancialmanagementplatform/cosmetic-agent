# 平台功能與偏好路由部署驗收表（2026-12-01）

本表為程式與 API 契約盤點，**不是所有功能已線上驗收通過**。本次子任務只讀本機來源、修正偏好錯誤分類並執行隔離 mock；沒有連資料庫、啟動服務、送推論或執行瀏覽器驗收。遠端 schema 及部署結果由主工作流程回報，以下與本機 mock 結果分開記錄。

## 本輪已回報的實際驗收

| 項目 | 證據與範圍 |
|---|---|
| Google 登入 | 使用者已確認成功；不等於 LINE、解除綁定與密碼恢復全部驗收完成 |
| 每日簽到 | 主流程已確認實際 UI 簽到成功，顯示 10P，當日按鈕禁止重按；不宣稱跨日／併發測試已完成 |
| 推薦偏好路由 | 主流程已部署 router；必要 schema 已核對存在，沒有執行新 migration；完整偏好寫入／重登入讀回另留驗收證據 |
| 非串流 transport | 本次修復報告／膚況寫入 30 秒、帳號／測驗 15 秒的 headers＋body 總期限；原 7 項及追加 1 項隔離 mock 均通過，未觸發外部服務 |


## 推薦偏好：最小部署

新版前端的個人檔案頁使用 `components/RecommendationPreferencesCard.tsx` → `lib/preferences-api.ts` → `GET/PATCH/DELETE /api/user/preferences`。舊後端未掛此路由時會得到 404，與未登入的 401 不同。

| 必要項目 | 位置／要求 |
|---|---|
| 路由模組 | `app/api/routes/recommendation_preferences.py` |
| 資料存取模組 | `database/postgres/repositories/recommendation_preferences.py` |
| 既有 DB 邊界 | `database/postgres/connection.py` 的 `postgres_connection`、`postgres_jsonb`；需 psycopg 3 |
| Python 依賴 | FastAPI、Pydantic 2（`field_validator`、`model_validator`）、psycopg；不需要模型／GPU |
| 認證來源 | 注入既有 `_require_auth_session`，不得接受前端傳入的 user_id 作為所有權依據 |
| CSRF | 保留整個 app 的既有寫入保護；不能為了讓 PATCH 成功而取消來源驗證 |
| 環境 | 沿用 canonical `cosmetic-agent/.env` 中的 `DATABASE_URL`，不另建 8011 或第二份登入服務 |

在 `api/api_server.py` 既有 `_require_auth_session` 定義之後、`create_profile_router` 掛載附近，加入以下最小整合；本子任務未修改入口檔：

```python
from app.api.routes.recommendation_preferences import (
    create_recommendation_preferences_router,
)

app.include_router(
    create_recommendation_preferences_router(
        require_auth_session=_require_auth_session,
    )
)
```

僅讓偏好可讀寫不等於推薦引擎已使用新偏好。完整推薦流程還應核對 `tools/user/user_analysis_context_bridge.py` 讀取 `user_preferences` 的版本：須保留使用者明確清空的值、支援 `preferred_textures`，並保留未由偏好編輯器管理的 JSON 欄位。該 bridge 不屬於偏好 router 的直接匯入依賴，無需為了掛路由一起替換整套 agent。

### Schema 與相容性

| 表 | 欄位／約束 | 語義 |
|---|---|---|
| `users` | `id uuid`、`deleted_at timestamptz` | session user_id 對應的有效會員；已刪除會員不可讀寫 |
| `user_preferences` | `user_id uuid PRIMARY KEY REFERENCES users(id)` | `ON CONFLICT(user_id)` 需要唯一／主鍵約束 |
| 同上 | `budget_min numeric`、`budget_max numeric` | 編輯最大預算時會清除隱藏的舊最小值 |
| 同上 | `preferences_data jsonb NOT NULL DEFAULT '{}'` | 儲存品牌與質地；保留其他偏好 key |
| 同上 | `updated_at timestamptz NOT NULL DEFAULT now()` | 更新時由 SQL `NOW()` 設定 |

上述結構原已存在於 `database/postgres/migrations/0001_reconstructed_schema.sql`。主工作流程已回報遠端唯讀確認所需欄位皆存在，**不需新增 migration**。欄位存在之外仍需保留原有 `user_id` 主鍵／唯一約束和 FK；不要重跑全份 reconstructed schema 以假設它能升級既有表，`CREATE TABLE IF NOT EXISTS` 不會補缺少欄位。

推薦偏好持久化使用 PostgreSQL，不是 Neo4j。會員資料庫為空時，圖譜資料存在不會自動生成會員偏好或歷史報告。

### 偏好驗收條件

| 條件 | 預期 |
|---|---|
| 未登入 GET/PATCH/DELETE | 401，不讀取其他會員資料 |
| 已登入且會員存在、尚無偏好列 | 200，回傳空偏好；不能誤判服務故障 |
| PATCH 只送一個欄位 | 其他偏好保留；`null`／空陣列表示明確清空 |
| 喜歡與避用同品牌 | 422，包含大小寫／NFKC 正規化後的重疊 |
| 不合法預算／額外 user_id 欄位 | 422，不接受跨帳號指定 |
| DELETE | 只清編輯器管理欄位，保留其他偏好資料 |
| 已登入但會員列已刪除／不存在 | 404，不能建立幽靈會員 |
| 來源／CSRF 不符 | 403，前端不能把它誤說成登入逾時 |
| 寫入後重新讀取 | 值一致，且新偏好可由推薦 context bridge 讀到 |

前端本次已將 401、403、404 分開顯示。`frontend/tests/preferences-transport.mjs` 使用 mock fetch 驗證三種狀態、單次請求、cookie 帶送與不洩漏服務內部訊息；1 個測試通過。沒有重跑已涵蓋偏好 repository 的舊測試，也沒有宣稱實際寫入／跨會員隔離已在線上驗收。

## 全平台功能 → API 契約

`本機來源有`只表示最新版程式有路由，不代表舊遠端版本已部署。驗收時先比較遠端 OpenAPI 的路由／方法，再按本表核對資料和權限；不要一次點遍會觸發模型的按鈕。

| 功能／前端 | 主要 API | 最新來源狀態與驗收重點 |
|---|---|---|
| 登入、登出、會員 session | `/member-auth/*` 代理 → `/api/auth/session`、`password/login`、`logout` | 路由有；需帳號資料、相同 Cookie 主機、CSRF；401/403/503 分開解讀 |
| Google／LINE 登入 | `/api/auth/{provider}/login`、`callback`、onboarding | Google 已由使用者確認成功；LINE 等其他授權另驗，回呼與 Cookie/state 必須保持一致 |
| 註冊與忘記密碼 | `/api/auth/password/register/{request,confirm}`、`recovery/{request,confirm}` | 路由有；需 SMTP 與 challenge 資料表；發信／換密碼是寫入驗收，不能當純健康檢查 |
| 個人檔案 `/profile` | `GET /api/v1/profile`、`PUT /api/user/profile` | 路由有；需有效會員與 user_profiles；檢查重登入後資料保留 |
| 推薦偏好 `/profile` | `GET/PATCH/DELETE /api/user/preferences` | 主流程已部署並確認 schema；無 GPU 依賴，偏好資料持久化仍按上節逐項驗收 |
| 修改帳號／密碼／解除綁定 | `/api/auth/username`、`password/*`、`providers/{provider}` | 路由有；要驗證目前密碼、所有權、最後登入方式保護；不可自動代使用者改憑證 |
| 主對話 `/chat` | `/api/chat/message`、`message/stream`、`jobs/{id}` | 路由有；需 agent／模型、Redis admission；僅 mock 驗證，不自動真實推論 |
| 對話清單／歷史／改名／刪除 | `/api/conversations`、`/{id}`、`/api/chat/history` | 路由有；需會員所有權與持久化 store；本機新對話先是 draft，成功送出才保存 |
| 對話清除 | `POST /api/v1/session/clear` | 路由有；與刪除持久化對話不是同一件事，需分開驗收 |
| 膚況快速紀錄 `/skin-record` | `POST /api/skin-records/frontend` | 路由有；需會員、記錄日期／部位／程度；資料落庫與報告回讀需分別確認 |
| 膚況對話紀錄 | `POST /api/skin-tracking/message` | composition 層組裝；不能只看 API 存在就算 agent 已就緒 |
| 膚況報告／歷史 | `/api/skin-tracking/reports/current`、`/api/skin-records` | 新版有；空庫應顯示無紀錄，不能捏造歷史；實際報告是否呼叫模型取決於組裝設定 |
| 一般／合作推薦 | `reports/recommendations`、`reports/partner-recommendations` | 有 API；需實際產品資料、偏好 context 及可用推薦服務；零筆不等於故障 |
| 三友合作頁 `/tomods` | 簽到狀態＋partner recommendations | API 依賴有；優惠外連與個人推薦分開，不能把固定外連當成推薦結果 |
| 知識地圖 `/knowledge-map` | `POST /api/knowledge/query`、`explain`、`GET /nodes/{id}` | 有 API；圖譜／query 開關、Neo4j、檢索模式都需對齊；圖譜讀取與 LLM 解說分開驗收 |
| 照片分析 `/skin-photo` | `GET/POST /api/skin-photo` | Next 本機代理優先於 rewrite；預設照片服務 8025，8010 SSH 通不代表 8025 已接通；模型忙碌不可再送 |
| 簽到 `/daily-checkin` | `/api/checkin/status`、`POST /api/checkin`、history | 實際 UI 已簽到成功 10P 並禁止重按；跨日與後端併發唯一性仍需分開驗收 |
| 每日內容 | `GET /api/daily-contents` | 路由有；查詢已審查資料，fallback 文案不等於正式內容已補齊 |
| 消費人格測驗 | `/api/quiz/questions`、submit、latest | 路由有；會員／guest 行為分開，結果保存及 profile 同步分開檢查 |
| 首頁天氣 | Next `GET /api/weather` | Next 自有路由，不由 FastAPI 提供；外部天氣逾時及 fallback 需保留 |
| 管理後台 | `/api/admin/{overview,users,gpu,data-health,knowledge}` | 路由有；僅管理員可用。GPU 儀表板不代表可以執行壓測 |
| 內容／商品審查後台 | `/api/admin/daily-contents*`、`product-reviews*` | 路由有；讀取與發布／審查修改需分開，不能任意改正式審核資料 |
| 成本後台 | `/api/admin/costs/{summary,pricing}` | 路由有；需管理員與成本資料表；空成本不等於推論免費 |
| `/products` | 無正式產品 API | **固定虛構示範商品頁**，畫面有標示；正式推薦入口是找產品對話，不能列為正式商品目錄驗收通過 |
| `/skin-consult` | 導向正式 `/chat` | 已移除固定回覆示範，伺服器導向 `/chat?flow=skin_consult&new=1&draft=1` 並保留 message。主流程以實際 HTTP 確認 Next 串流 meta redirect；沒有送模型請求 |

## 已修復與尚需追蹤的程式風險

1. **已修復**報告 timeout 只涵蓋 headers 的缺陷：`lib/skin-tracking-api.ts` 現在透過 `fetch-with-body-deadline.ts` 先在同一個 30 秒期限內讀完 body，再交給原本 JSON 解析；保留 `SkinTrackingApiError(408)` 對應。一般推薦與合作推薦同樣適用。
2. **已修復**帳號與測驗請求未設定逾時：`lib/account-api.ts`、`lib/quiz-api.ts` 共用 15 秒 headers＋body 期限，保留 caller signal、method、payload 與 credentials；不自動重試。共用工具限制非串流回應 2 MiB，超限取消讀取；不套用到 SSE、模型 token 串流或下載。逾時只表示前端停止等待，不保證後端寫入已取消，使用者應先核對結果再決定重送。
3. **已修復** `/skin-consult` 舊示範入口，主流程改為保留 message 並導向唯一正式諮詢流程，已確認實際 HTTP 回應的 Next 串流 meta redirect；不等於後續模型對話已驗收。
4. **已修復**同一膚況 API 模組的寫入入口：`createSkinRecord`、`sendSkinTrackingMessage` 也使用 30 秒 headers＋body 總期限，保留 POST payload 與 credentials，逾時不重送。
5. 上表只覆核明確 API 呼叫及最新版路由，不涵蓋執行時的第三方可用性、實際會員資料復原或真實模型品質。正式發布仍須逐項留下版本、時間與驗收證據。


針對上述 transport 變更的單次隔離測試：

```sh
node --test --test-concurrency=1 --test-timeout=5000 tests/fetch-with-body-deadline.mjs
```

7 項通過：正常完整讀取、headers 卡住、body 卡住、caller 取消與預先取消、過大 body／204、三種報告 timeout 型別、帳號與測驗的請求方法及 payload 保留。真實 fetch 在測試中禁止，未重跑其他已通過無關檢查；整合 typecheck 由主流程統一執行。


追加的膚況寫入檢查只跑新案例，沒有重跑原本 7 項：

```sh
node --test --test-concurrency=1 --test-timeout=5000 \
  --test-name-pattern='skin record and tracking writes' \
  tests/fetch-with-body-deadline.mjs
```

1 項通過，確認兩個 POST 的 payload、Bearer header、credentials、30 秒期限與逾時無 retry。沒有執行真實寫入或推論。

## 主流程完成的遠端驗證

三批修復均已備份並套用。膚況報告模型開關、日期／欄位 422、固定 500 訊息已部署；AUTH_STORAGE_BACKEND 與會員讀取來源均確認為 postgres。真實瀏覽器已確認簽到 10P、報告 0 筆空狀態、基本資料與偏好讀取、測驗題目、A 酸口服／外用地圖渲染。未虛構會員的膚況、偏好或人格答案。完整照片／對話模型、歷史資料復原與異地還原仍未驗收。程式提交 f51493e 的 GitHub Platform validation 已全部成功。
