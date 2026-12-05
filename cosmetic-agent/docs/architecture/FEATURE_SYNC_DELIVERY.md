# 會員、商品與監控修正交付（2026-12-06）

本次從已清理歷史的 main 移入本機已驗收修正，不合併舊工作樹歷史，
不搬移 .env、憑證、資料庫內容或測試帳號資訊。

## 修正內容

- Email 註冊沿用既有 request/confirm API 與 account-api client。送出中立即鎖定，
  防止同一畫面重複寄信；驗證碼與帳號建立在同一 PostgreSQL 交易。
  使用者名稱衝突或寫入失敗不會提前消耗驗證碼。
- 會員重設密碼接回公開忘記密碼使用的 PostgreSQL repository／SMTP mailer。
  驗證碼綁定本人，密碼寫入、消耗驗證碼及撤銷舊 session 在同一交易；
  保留現有 API 路徑與回應欄位。登出逾時只查一次 session，不重送 POST。
- 保留 main 的 localhost Google／LINE popup 與正式站 redirect 行為。
- 商品沿用既有篩選、排序、查詢與歷史快照，只補 Hada-Labo／肌研名稱正規化。
  不借用另一通路的價格或日期、不放寬過敏原／價格等篩選條件。
- Better Stack 日誌從已過濾的資料建立新 record，避免第三方 handler 複製原始 extras。
  OTLP exporter 僅送允許的階段、狀態、時間與關聯資訊，移除 URL、SQL、exception
  events 等 payload；日誌關聯目前 trace/span ID。
- ChatTraceSampler 只對兩個聊天 POST 路由的 SERVER span 覆寫抽樣決策；
  子 span 繼承，其他路由保持既有抽樣率。
- 流量控制核心與 main 已一致，沒有新 API、client、pool、限流或併發參數變更。

## 離線驗證入口

使用 requirements-full.lock 的 Python 3.12 環境，逐項執行：

```sh
python -I cosmetic-agent/scripts/verify_feature_sync_offline.py email
python -I cosmetic-agent/scripts/verify_feature_sync_offline.py products
python -I cosmetic-agent/scripts/verify_feature_sync_offline.py trace-export
python -I cosmetic-agent/scripts/verify_feature_sync_offline.py trace-sampling
npm --prefix frontend run test:email-flows
```

沿用既有離線 guard，清空繼承環境、阻擋 .env 存取、socket、子程序、背景執行緒
與模型框架匯入，每個 Python suite 有 30 秒上限。HTTP 使用 in-memory ASGI，
同步 fake repository 路由 inline 執行，不啟動服務與 lifespan。
CI 已納入這些入口。Postman collection 與原有 API 路徑不變。

本機結果：15 個 Email／密碼情境、8 個商品情境、4 個 exporter 情境、
5 個 trace 抽樣情境、14 個前端情境通過；TypeScript 與修改檔案 lint 通過。
初次移植測試因 ASGI 同步 handler／OTel 預設 resource 偵測嘗試建立執行緒遭 guard
攔截，修正測試 adapter／顯式 resource 後僅重驗受影響的 3+2 項。
這是隔離測試的修正，未放寬網路、GPU、模型或背景執行緒限制。

## 設定與尚未驗收的邊界

- .env.example 提供空白接收憑證與 tracing 開關；不自動改真實 .env。
  OTEL_TRACING_ENABLED 預設 0；啟用後仍需有效 source token／host 或 endpoint。
  診斷期間可設定 OTEL_CHAT_TRACE_SAMPLE_RATE=1.0，其他路由由
  OTEL_TRACE_SAMPLE_RATE 決定。主線有程式不代表正式站已啟用或資料已送達。
- 商品來源／價格修復屬於 Neo4j 資料，會員屬於 PostgreSQL 資料，不隨 Git 搬移。
  Better Stack 告警與正式後端 env 也須另行管理。
- 本機既有單筆商品回答 8.17 秒、註冊與兩種重設已通過的紀錄是歷史證據；
  不把它宣稱為本次 main／正式部署／P95 的新驗收。
- 本次沒有寄信、資料庫連線、模型推論、GPU 設定修改、服務重啟或正式後端部署。
  正式主機與 env 核對延續已交接給帳號管理者的工作。
