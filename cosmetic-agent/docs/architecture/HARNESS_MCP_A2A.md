# BLINK Harness、MCP 與 A2A 架構

狀態：資料責任邊界已拆分並以最小權限 registry 落地。MCP 目前使用同程序
adapter，保留既有 Python 與 HTTP 介面；授權、工具契約與稽核集中於 registry，
之後可替換為標準 MCP transport。商品推薦→成分風險與 Root→膚況摘要已接入。

```mermaid
flowchart TB
    U[使用者：文字／膚況照片] --> H
    STAFF[授權人員] --> H

    subgraph BLINK[BLINK AI MAS]
      H[Root Agent Harness<br/>任務契約／缺漏追問／Trace／預算熔斷]
      H --> P[商品推薦 Agent]
      H --> K[知識 Agent]
      H --> S[膚況觀察與追蹤 Agent]
      P --> G[輸出護欄<br/>法規詞庫／證據／禁忌成分]
      K --> G
      S --> G
    end

    CARD[GET /.well-known/agent-card.json<br/>A2A skills 宣告] <--> H

    subgraph MCP[MCP 最小權限工具層]
      MP[blink-member-profile<br/>profile.read／preference.read]
      PC[blink-product-catalog<br/>catalog.search]
      PR[blink-product-reviews<br/>review.read]
      KG[blink-knowledge-graph<br/>knowledge.search]
      IP[blink-ingredient-policy<br/>risk.check]
      SH[blink-skin-history<br/>context.read]
      SO[blink-skin-observation<br/>photo.observe]
      SR[blink-skin-records<br/>record.write]
    end

    H -->|授權後 tool call| MCP
    MCP --> DB[(PostgreSQL／Neo4j／GetZep／商品資料／影像模型)]
```

## 確定性規則

- 本機待審版本：Root.process 每回合建立獨立的 ContextVar 預算與 trace；巢狀受管呼叫共用。未部署。
- 每回合最多 4 次受管工具／Agent 呼叫（包含膚況讀取、知識、商品與風險工具）；由 Harness 自動計數，不依賴呼叫者填入累計值。
- 同一工具失敗後再次呼叫視為重試，整回合最多 2 次；Harness 本身不自動重試。數字必須為非負整數，布林不接受。
- 全回合共用 15 秒合作式期限：啟動受管工作及下游模型／embedding IO 前檢查剩餘時間；SDK 自動重試關閉，請求 timeout 不超過剩餘時間。
  同步函式／資料庫或 OS IO 不能安全地在第 15 秒強殺，因此不宣稱 HTTP 回覆硬上限恰為 15 秒。已完成的晚到結果保留並標記 degraded，禁止啟動下一個受管步驟。
- 知識／風險檢查失敗或輸出格式不符，必須標記未完成；Root 回覆保留可用內容並補上提醒。一般聊天 API 回 503，串流送 terminal error，job 不記為 completed。
- Root 知識查詢與商品流程均經 registry，使用現有工具權限；追蹤 ID 於同一回合自動傳遞。caller identity 仍是內部可信程式參數，不是外部 MCP 身分驗證。
- 照片觀察不要求模型虛構 confidence；只提供待確認觀察或重拍。`record.write` 若來源為 photo，必須明確提供 observation_id、confirmed=true 與有限 0..1 的 image_confidence，且至少 0.75，才能執行 handler。模型目前沒有校準信心值，因此本次照片入口不呼叫寫入工具。這是可信內部 adapter 契約，不是外部使用者身分／確認證明。
- 未列於 agent 工具白名單的 MCP 呼叫一律拒絕並記錄，不把 payload 或個資寫入日誌。
- Agent Card 只宣告實際支援的能力；不宣告推播通知，也不宣稱醫療診斷。

## MCP 資料責任與 Agent 白名單

每個 server 只封裝一個資料來源與負責單位；`record.write` 由專屬 server
持有，避免照片觀察或商品推薦取得寫入權限。

| Canonical MCP server | 資料來源 | 負責單位 | 工具 |
|---|---|---|---|
| `blink-member-profile` | PostgreSQL `user_profiles`、`user_preferences`、`quiz_attempts` | Member Profile | `profile.read`、`preference.read` |
| `blink-product-catalog` | Neo4j 商品目錄／已審核商品資料 | Product Catalogue | `catalog.search` |
| `blink-product-reviews` | 已審核商品評論資料 | Product Insights | `review.read` |
| `blink-knowledge-graph` | Neo4j knowledge graph／GraphRAG | Knowledge Engineering | `knowledge.search` |
| `blink-ingredient-policy` | 已審核成分政策與法規證據 | Safety & Compliance | `risk.check` |
| `blink-skin-history` | PostgreSQL `skin_records` | Skin Tracking | `context.read` |
| `blink-skin-observation` | 影像觀察模型 | Vision Safety | `photo.observe` |
| `blink-skin-records` | PostgreSQL `skin_records` | Skin Tracking | `record.write` |

| Agent | Canonical allowlist |
|---|---|
| `root-orchestrator` | `blink-member-profile:profile.read`、`blink-member-profile:preference.read`、`blink-skin-history:context.read` |
| `product-recommendation` | `blink-member-profile:preference.read`、`blink-product-catalog:catalog.search`、`blink-product-reviews:review.read`、`blink-ingredient-policy:risk.check`、`blink-skin-history:context.read` |
| `knowledge-agent` | `blink-knowledge-graph:knowledge.search`、`blink-ingredient-policy:risk.check` |
| `skin-observation` | `blink-skin-history:context.read`、`blink-skin-observation:photo.observe` |
| `skin-tracking` | `blink-skin-history:context.read`、`blink-skin-records:record.write` |

`mcp_registry.py` only accepts canonical IDs in allowlists. It maps the former
`blink-profile`、`blink-product`、`blink-knowledge` and `blink-skin` tool paths
at call time to their canonical destination. This keeps existing in-process
callers working during migration without granting legacy names or broader
permissions to an agent.

## 原始遷移順序與相容性護欄

以下為初始分支計畫；本機待審版本的已實作範圍以「確定性規則」及文末驗證紀錄為準。

1. 建立 canonical server catalog、白名單與舊路徑轉接；不更改公開 HTTP API。
2. 遷移已存在的 A2A 商品→風險檢查至 `blink-ingredient-policy:risk.check`。
3. 遷移 Root 的膚況摘要讀取至 `blink-skin-history:context.read`；保留既有
   `skin_product_bridge` handler 與回傳格式。
4. 逐一將商品目錄／評論、GraphRAG 查詢、照片觀察及膚況寫入的直接 Python
   呼叫移至對應 canonical tool。每一項先以同一 handler 做 shadow 驗證，再移除
   呼叫端的舊路徑。
5. 所有部署端均使用 canonical IDs 後，量測舊別名零使用量，再以獨立版本移除
   aliases；不得在這個階段變更 `api/api_server.py`、Harness policy 或 Agent Card。

Harness 仍包覆每次 MCP call，故 handoff、retry、timeout、payload byte limit 與
圖片信心門檻均維持原值。Agent Card 的 URL、skills、capabilities 與 metadata
未變更；MCP catalog 不會成為新的公開 HTTP endpoint。

## A2A Agent Card

公開發現端點：`GET /.well-known/agent-card.json`。

正式環境可設定 `A2A_PUBLIC_URL=https://api.blinkai.tw` 與
`A2A_AGENT_VERSION=<release>`；未設定時由目前請求網址產生，方便本機與測試環境使用。

## 本機照片接線（待審，未部署）

- GET /api/skin-photo 回模型健康狀態；POST 沿用正式登入驗證、跨站 middleware 與每分鐘 4 次限流。
- POST 限 JSON body 5 MiB、解碼影像 3 MiB、note 500 字；圖片另外驗證大小，Harness metadata 只記大小，不記圖片。
- 只允許連接 localhost/127.0.0.1:8025，不轉送 cookies、不跟隨 redirect。既有模型服務 /analyze 不需修改或重啟。
- 照片結果僅供觀察：requires_user_confirmation=true、eligible_for_auto_save=false，不寫膚況資料庫，不從缺少信心值推論為已確認。
- 模型未就緒／超時／不合法結果回 503，忙碌回 429。已用公開樣本實測橋接；這不代表臨床辨識品質驗證，也未接入 user-confirmed 寫入流程。


## 本機工具契約補齊（2026-12-06，未提交／未部署）

九項工具均有輸入與輸出 schema；輸入拒絕未知欄位、空白／零寬文字、錯誤型別、NaN/Infinity、超長字串。總輸入上限 64 KiB，輸出 2 MiB，巢狀深度 16。輸出驗證在 Harness handler 內執行，失敗記為 mcp_output_validation_error，可被回合失敗統計捕捉。既有 PostgreSQL context.read 的日期只以 ISO 形式驗證，不修改內部 date 物件。

| 工具 | 必要輸入 | 回傳契約 | 接入狀態 |
|---|---|---|---|
| profile.read | user_id；可選本人資料問題 question | 封閉的最小 profile；可選確定性 answer | Root 每輪綁定登入者讀取；不寫入 |
| preference.read | user_id | preferences、disliked_ingredients、封閉 context（預算／質地等） | Root 商品／auto 回合讀取；同回合重用，下一回合重新讀取 |
| catalog.search | query；可選 limit 1–50 | products 物件陣列；warnings 等既有欄位 | Root 商品流程已使用 |
| review.read | product_id；可選 limit 1–50 | product_id、reviews（summary/source_url） | 尚未遷移實際 handler |
| knowledge.search | query；可選 skin_type | status；成功需 reply 或 payload | Root 知識流程已使用 |
| risk.check | query；可選 skin_type | status/payload，或既有風險旗標格式 | 商品風險流程已使用 |
| context.read | user_id；可選 purpose/period_days | null 或 concern_hints/risk_flags 等摘要 | Root 膚況摘要已使用 |
| photo.observe | image_size_bytes、note_length | 合法 observation/quality、needs_confirmation 或 needs_retake、強制待確認且不可自動儲存 | 新本機照片橋接已使用 |
| record.write | user_id、confirmed=true、source、idempotency_key、record（issue/zone/severity；可帶 record_date） | record_id、written=true | 本機新增 write_confirmed_skin_record adapter；尚未將整個追蹤流程遷入 registry |

未遷移工具的 envelope 是本機 adapter 契約；接入時應明確轉換來源資料，不能直接把舊任意 dict 視為合法輸出。既有商品／知識複合結果保留擴充欄位，但仍受 JSON、深度及大小檢查；尚未將所有 evidence 子欄位定成封閉 schema。profile.read 現已授予 Root，由綁定登入主體的 adapter 執行；其他 Agent 不新增此權限。

照片公共結果採欄位白名單。拒絕 invalid_model_output、可自動儲存、缺少確認旗標、狀態與 image_scope 矛盾、非皮膚／品質不符卻包含觀察、未知標籤或缺少限制說明；不可覆寫危險旗標後當成功。照片服務 URL 仍固定 loopback 8025。

驗證：新增契約與照片中介層測試涵蓋九工具、寫入前確認／信心值、跨站拒絕、第五次照片請求 429、限流服務失敗 503、照片與其他 API 不同 body 上限。模型端不重啟；測試臨時 SSH forward 結束已移除。

真實請求（本機 TestClient → 新後端 route → SSH → 既有 8025）：1×1 合成圖回 needs_retake，零觀察；既有 CC-BY-4.0 公開樣本約 5.99 秒回 needs_confirmation，2 個觀察，eligible_for_auto_save=false。使用已核對 SHA256 的既有公開測試樣本，非私人影像；不是模型準確率評估。登入使用測試 session dependency，並未以真實 OAuth 帳號跑瀏覽器端到端登入。

工具規格收緊後，真實 Root.process「敏感肌找乳液，會刺激嗎？」約 9.25 秒、「找乳液」約 3.39 秒，均成功。這兩筆是流程回歸，並非回覆時間統計保證。15 秒合作式期限的限制維持前述說明。


## 膚況重送與 Google 登入修正（本機待審）

- `record.write` 必須提供同次操作保持不變的 `idempotency_key`，使用 `write_confirmed_skin_record` adapter 傳入已驗證欄位。實際使用者驗證仍由 API／呼叫端負責，不能接受模型自行指定他人的 user_id。
- 既有追蹤確認卡也會保存 write_key 與 record_date；每個草稿使用不同索引。相同確認重送、批次後半失敗後重送，會使用同一個資料庫紀錄 ID。舊 session 缺少編號時重新顯示確認卡，不直接寫入。
- PostgreSQL 以既有 skin_records.id 主鍵 + ON CONFLICT 仲裁；Neo4j 以既有 SkinRecord.record_id 唯一約束 + MERGE 仲裁。資料與關聯在同一交易完成。保留首次寫入指紋，同一編號改內容回 RecordWriteConflict，不覆寫原資料；不同使用者或新確認編號不會互相去重。
- 唯一約束是必要前提，Neo4j 部署必須由既有 init_schema 建立／核對。本輪沒有連線或修改資料庫 schema。防重複保護隨紀錄存在；刪除紀錄後沒有另外保留永久 tombstone。未帶操作編號的舊直接 CRUD 呼叫仍是新增語意，不宣稱所有 HTTP 寫入都已具備冪等性。
- save_skin_record 增加 written=true，保留原有呈現欄位，輸出契約可接受；寫入後若報表資格讀取失敗，仍回已儲存並標記 eligibility.available=false，不把已完成寫入誤報失敗。
- Google 普通登入清除舊 link cookie；帳號綁定仍須登入。代理轉址保留 mode 與經白名單驗證的本機 return_origin，本機 127.0.0.1/IPv6 入口先轉到 localhost，返回 localhost:3000，使 state/session cookie 主機一致。未放寬 OAuth state 或返回網址白名單。
- 本機 return cookie 使用現有本機安全設定，正式 HTTPS 維持 Secure + HttpOnly。前端樣式沒有更動。
- 測試以真實 router／repository／agent 搭配假的外部服務及交易 fixture 執行；模擬重送、交易回滾、並行呼叫、批次部分成功、一般登入／綁定與 Cookie 行為。這不是實際 PostgreSQL／Aura 並行測試，也不是瀏覽器完成 Google 授權的端到端驗證。


### 真實本機驗收發現的表單入口（2026-12-06）

`/api/skin-records/frontend` 原本沒有使用前端已傳送的 session_id，因此對話確認的修正沒有涵蓋表單。本機 PostgreSQL + 真實前後端測得相同表單兩次均 200 並新增兩筆。現將 session_id、原始部位與表單內容組成固定操作鍵，交給同一儲存防重複機制；同一表單內容重送沿用紀錄，不同部位／內容維持獨立新增。未改前端畫面或原始碼。沒有 session_id 的舊客戶端仍是一般新增語意；新的獨立填寫應使用新的 session_id。

完整後端啟動另發現目前本機 FastAPI 不提供 app.add_event_handler。監控啟停事件改用專案既有的 app.router.on_startup/on_shutdown 清單，未改模型或正式環境。


## 本機登入故障、錯誤追蹤與膚況管理補齊（2026-12-06，未提交）

- 登入狀態查詢、會員資料查詢及 auth 路由的非預期服務故障統一 503，保留文字 detail，附 error_code=auth_unavailable、retryable、trace_id/task_id、Retry-After；缺登入／過期仍 401，近期登入要求仍 403。Google callback 非預期失敗使用 oauth_callback_unavailable，不輸出原始例外／憑證，也不建立成功登入 cookie。
- Harness 普通例外、輸入／輸出驗證、權限／工具不存在、預算拒絕均附追蹤編號；保留原例外型別。巢狀錯誤保留最內層 task_id，日誌只寫固定訊息與型別、識別碼，不記 payload 或例外內容。Root／串流／照片的錯誤回覆保留編號，JSON logger 保留 trace_id/task_id。
- SkinTrackingAgent.handle 共用 Root 回合預算，獨立 HTTP 呼叫建立新回合。語意抽取／評估、紀錄查詢／修改／刪除採內部受管工作；確認新增經 record.write registry。內部讀寫保留原 repository 權限邏輯，不冒充新增公開 MCP 工具。模型 IO timeout 不超過剩餘時間且關閉 SDK 自動重試。
- 確認多筆紀錄超限／中途故障時，保存 completed_writes 與原操作鍵，回傳已完成資料及可繼續的確認狀態。下回合跳過已完成項目，只補剩下的紀錄；資料庫冪等性仍保護重送舊狀態。HTTP 503 明確回傳 degraded，而不刪草稿。原表單／CRUD／報告 service 也由受管內部工作執行；同一 HTTP handler 共用預算。
- 15 秒仍是合作式期限，不能在期限當下強殺同步資料庫或 OS 工作；完成的寫入不因逾時被宣稱撤銷。Session store 仍是原有開發期記憶體儲存，不宣稱跨程序／重啟可保留全部未完成草稿。
- 遠端唯讀版本核對因無可用 SSH 授權失敗，未改遠端文件、未執行正式 status 或重啟；本輪驗收限定本機修復分支。


## 2026-12-06 最後一輪本機驗收補充

照片實際前端 server route 已改經 8010 的 harness 橋接，不再直連 8025；保留現有畫面與來源／限流／body 限制。上傳公開樣本與內建 sample 各約 6.2 秒，均回傳 trace/task ID，不寫入膚況。新增 sample 契約不把未使用的圖片送到模型。

本輪 302 項後端回歸通過；商品去重、接續比較與無香精證據限制、知識 SSE、膚況 CRUD/權限、真實照片路徑已驗收。會員／偏好／評論工具的未接入狀態維持前述紀錄；不能宣稱九項工具均已接入。15 秒是合作式期限，實際 15.056 秒慢 handler 回 degraded 並阻止下一次呼叫。完整證據位於工作區 outputs/harness-final-acceptance/ACCEPTANCE.md。所有改動未提交、未合併、未部署。


## 會員／偏好接入驗收（2026-12-06，本機未提交）

- `MemberReadTools` 的 subject 由 Root 的已驗證 API/session user_id 綁定，不接受模型更換對象；無外部 MCP 存取端點。測試帶另一個 user_id，仍只讀登入者本人資料。
- PostgreSQL repository 使用 `SET TRANSACTION READ ONLY`，statement timeout 不超過本輪剩餘時間／3 秒；連線仍沿用既有 5 秒上限，所以 15 秒仍是合作式期限。
- 一般 profile 只有膚質、過敏／避開成分、消費人格；姓名、Email、生日及身體狀態不送進一般 profile 或模型背景。只有既有確定性「查自己的資料」問題才讀個人欄位並產生 answer，不呼叫模型猜資料。測驗結果只讀取，不鏡像寫回 profile。
- 偏好從 user_preferences 讀取，即使沒有 user_profiles 列仍可讀；只取白名單欄位。Root 不再呼叫會 INSERT user_analysis_profiles 的 refresh，既有明確行為事件紀錄仍獨立保留。
- 同回合偏好快照可重用，下一回合重新建立，更新立即生效。讀取失敗會有安全 trace/degraded；不使用空白條件繼續推薦。
- 會員＋偏好預留商品和風險共四次額度；可選的近期膚況只在有餘額時讀取。未讀會記錄 `skin_history:call_budget`，不宣稱用了近期膚況。
- 安全問題原本先 knowledge.search、商品內又 risk.check，實測新增會員工具後會形成第五次。現在先 risk.check 取得完整回答與警告，再在同 query、skin_type、trace 的商品處理中重用該結果，不跨回合／會員重用，不提高四次上限；失敗仍標記 degraded。
- 321 項離線測試通過；真實本機 HTTP 會員查詢 1.96～2.90 秒、商品 8.04 秒；前端 SSE 5.24 秒正常 done。安全＋商品重測 10.18 秒，記錄到 profile.read、preference.read、risk.check、catalog.search 四項，HTTP 200。
- 真實測試比對會員、偏好、分析表無意外更新；臨時會員及聊天已清除。本輪未改前端、未重啟正式或模型服務。商品評論來源、照片接續寫入等不在本輪變更範圍。
- 完整證據：工作區 `outputs/harness-member-tools/ACCEPTANCE.md`、`verification.json`、`live-results.json`、`risk-retest.json`、`stream-results.json`。


## 固定候選交接補齊（2026-12-06，未提交／未合併）

- 膚況 runtime 使用既有 REDIS_URL 保存 owner＋session 的草稿、確認 write_key 與部分完成狀態；包含 Root 對話與專用 HTTP 流程。TTL 預設一小時，可跨後端重啟，非跨 Redis 資料遺失保證。無 Redis 的測試／開發 adapter 仍為記憶體；配置 Redis 卻故障時不降級為空草稿。
- 同一膚況對話以 Redis lock 序列化，完成收據可回覆重送確認。資料庫已存但草稿回存失敗時，保留原確認 key，重試不會再次新增。鎖與 Redis 本身仍有網路／TTL 限制，不宣稱分散式 exactly-once。
- 舊 POST /api/skin-records 接受 Idempotency-Key 或 body idempotency_key；缺少回 428。同 key 改內容回 409，不可重試；同 key、同內容回同一 record_id。/frontend 沿用 session_id 的表單規則，也接受明確 header；兩者皆缺少回 428。這是舊 API 的相容性變更，需更新不帶識別碼的呼叫端。
- PostgreSQL 連線與 statement/lock timeout 依本回合剩餘時間設定；逾時後不再開新連線。同步工作仍無法保證硬性第 15 秒終止。已完成寫入但後續逾時的 HTTP 回覆保留 written/record_id，另標 write_status=committed、retryable=false，避免把已儲存誤報成未儲存。
- Neo4j 實際唯一約束已唯讀核對；用唯一臨時 owner 的三次併發寫入只產生一筆，同 key 改內容拒絕。測試沒有改 schema，完成已清理。未增加刪除後的永久操作墓碑。
- 本機實測：專用對話與 Root 草稿均跨後端重啟續接；雙重確認僅新增一筆、他人無法讀草稿；安全＋商品 8.707 秒成功。336 項離線測試通過。交接比較工具三題 ON/OFF 六次均成功（約 5.7–9.1 秒），不是效能統計結論。
- scripts/harness_acceptance_compare.py 僅在 CLI 程序內切換可信 handler 直接呼叫（OFF），不新增公開 bypass endpoint、不影響正在運行的後端。兩組共用候選商品／會員與寫入修正；不等同於比較歷史 main。
- 評論來源、照片確認後接續寫入、外部 MCP/A2A transport、模型準確率、多人大量負載與正式部署均未因此完成。四次額度下近期膚況可省略的政策維持；若要求硬 15 秒或每回合必讀全部資料，仍需另行設計。
- 固定來源及測試清單保存在工作區 outputs/harness-handoff；僅提供 source overlay，不包含 .git、.env、帳密或資料庫內容。前端沿用前輪照片 server proxy 修正，本輪未改前端。
