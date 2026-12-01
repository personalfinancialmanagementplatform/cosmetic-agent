# 2026-12-01 平台故障診斷與修復

## 已確認的現場狀態

| 範圍 | 證據 | 結論 |
|---|---|---|
| 學校容器 | AMD_115_V1 / goodagents 顯示運行中，JupyterLab 可用 | 容器未關閉 |
| SSH | 管理台新埠 31276；舊埠 30892 拒絕連線 | 外部連接埠已變更 |
| 本機後端隧道 | 127.0.0.1:8010 有 SSH listener，OpenAPI 回傳 BLINK AI MAS API | 隧道已通，不能因此宣稱所有功能正常 |
| 部署來源 | 遠端 APP_RELEASE=fresh-restore-2026-11-15，原始碼 SHA 與本機不同 | 遠端是較早的恢復版本；不能整份覆寫 api_server.py |
| 會員登入 | 接通後 POST password/login 回傳 401 | 已不是原先的 503 連線問題 |
| 會員資料 | 登入修復前，遠端 PostgreSQL blinkai 四表 users / password_credentials / skin_records / auth_sessions 均為 0 筆（之後使用者已成功登入，不能當作目前筆數） | 舊帳號與報告需歷史備份復原；使用者確認曾有檔案遺失 |
| Google OAuth | localhost:8010 起始登入，redirect_uri 卻為 127.0.0.1:8010 | 已統一起點與 callback 為 localhost:8010；使用者已確認 Google 等登入成功 |
| LINE OAuth | 由 localhost 前端代理設定 state，callback 為 127.0.0.1:8010 | 已統一起點與回呼主機；未另外代使用者重做授權 |
| 圖譜 | KNOWLEDGE_GRAPH_ENABLED=0、KNOWLEDGE_QUERY_PIPELINE_ENABLED=0；API 回傳 404 | 已啟用 graph-only；痘痘、玻尿酸、保濕與 A 酸查詢均已回傳 200 |
| 圖譜資料庫 | 遠端 Neo4j hostname 與已確認 Aura 實例相同 | 本次不重新匯入、不變更 B 區 |
| 照片服務 | 遠端監聽盤點沒有 8025，本機照片代理預設指向本機 8025 | 照片推論接線尚未就緒；不自動啟動模型 |
| 每日簽到 | 遠端來源 allowlist 缺少 localhost:3000，登入後寫入 403；另缺兩張 PNG | 已精確補來源並保留 CSRF；實際 UI 簽到成功 10P，今日按鈕禁重按；圖示改 SVG |
| 推薦偏好 | 本機前端呼叫 /api/user/preferences，遠端 OpenAPI 無此路由 | 已核對必要欄位並部署路由；不需 migration。未登入 GET 正確回 401，已登入寫入尚待 UI 驗收 |

## 本機已完成的修復

1. `KNOWLEDGE_QUERY_RETRIEVAL_MODE=graph-only`：只查名稱／別名與正式已審關係，不建立 embedding、reranker 或查詢 LLM client。未知名稱明確回報未解析，不自動啟動模型。原 semantic 模式保留；恢復模型模式需另行驗收。
2. Google / LINE 共用本機 OAuth origin helper：設定必須是相同 loopback hostname；callback 與設定 state 的登入起點一致。正式網站仍走正式 origin；不降低 Secure Cookie 或 CSRF 防護。
3. SSH 管理工具的新預設埠為 31276，支援 `MI300X_SSH_PORT`，重建後仍須以管理台核對。沒有啟動此工具或模型服務。
4. 每日簽到圖示改成內嵌 SVG，不再請求遺失的 PNG。
5. 新增加密 PostgreSQL 備份與隔離還原驗證工具，詳見 [異地備援作業](../../../ops/runtime/POSTGRES_BACKUP_RECOVERY.md)。工具完成不等於雲端備份已啟用。

6. CSRF middleware 抽成純函式，保留 Cookie／來源政策並增加穩定錯誤碼；不信任任意 forwarded headers。
7. A 酸別名在藥物分類依已審 MAY_REFER_TO 關係判定，保留外用／口服兩種可能，不能替使用者選藥。
8. 舊 `/skin-consult` 模板頁導向正式 `/chat?flow=skin_consult`，保留傳入訊息；移除無後端的假回覆。

## 驗證

- 圖譜 pipeline / route：初次 21 項通過；新增別名分類後 pipeline／alias／category 共 30 項、3 子測試通過。模型 client 以 mock 阻擋。
- 來源保護：5 項隔離測試；可信來源通過、惡意來源與偽造 forwarded headers 仍拒絕。
- 推薦偏好：6 項路由／repository mock 測試通過；前端 401／403／404 分流 1 項 mock 通過。
- OAuth：6 項隔離測試通過。
- 備份工具：8 項 mock 測試通過；未操作實際資料庫。
- SSH 管理工具：14 項 offline 測試通過。
- 前端 `npm run typecheck` 通過。
- 使用者確認 OAuth 登入成功；實際已登入瀏覽器完成一次每日簽到（10P）。未執行 GPU 推論、壓測或模型重啟；照片完整流程尚未驗收。
- 真實唯讀圖譜：痘痘 5 節點／4 邊、玻尿酸 3／2、保濕 11／10；A 酸修正後 200、3／2、ambiguous=true。無解說模型呼叫。

- 帳號／測驗／報告完整回應期限：8 項新 mock 案例通過，保留取消、無重送。最後整合前端 typecheck 通過。
- 報告模型禁用、會員所有權、表單／錯誤邊界：11 項新離線測試通過，含 10 組無效輸入子案例；詳見 [離線功能稽核](OFFLINE_FUNCTION_AUDIT_2026-12-01.md)。
- 舊諮詢入口已確認回傳 Next.js 串流 redirect meta，導向正式對話流程，未發送模型請求。

## 遠端部署與回復

部署包只包含圖譜依賴模組、新 OAuth helper 與針對兩個 OAuth 函式／登入前導區塊的 AST 修補，不整份替換舊 api_server.py。準備工具位於 `output/platform-repair-2026-12-01/apply_repair.py`。

工具預設只做 prepare／編譯與清單核對，`--apply` 才在遠端 `ops/archive/platform-repair-20261201` 保存原始檔及 `.env` 後原子替換；備份目錄 0700、備份檔 0600。此備份含設定機密，只可留在受控主機，不可上傳 Git。工具不啟動或停止任何服務；套用後須使用既有 backend manager 做一次受控重新載入。

已部署設定：圖譜開啟、graph-only、Neo4j reviewed source、LLM 查詢關閉、解說 provider=off、查詢並行上限 1；LOCAL_API_ORIGIN=http://localhost:8010、LOCAL_FRONTEND_ORIGIN=http://localhost:3000。解說 off 會使用既有固定圖譜說明，不宣稱為 AI 生成。

第一批已套用 14 檔並由既有 controller 重啟 API 一次。第二批包含 CSRF、偏好路由、A 酸分類與精確來源設定，共 7 檔，備份於 `ops/archive/session-repair-20261201`，部署工具為 `output/platform-repair-2026-12-01/apply_session_repair.py`；同樣保留可回復原檔，不含 DB 寫入。第二批 API PID 36673，單次受控重啟，未操作模型程序。

兩份來源設定保留 `https://blinkai.tw,https://www.blinkai.tw`，僅追加 `http://localhost:3000`。不自動信任任意 loopback 埠或外部來源。修復包 SHA256：`1bc508963665846e9ce9725390b1c85e2ab68a1cfc4c207bc98ad1c534f6399a`。

## 正式上線尚未完成

- 確認／復原歷史會員資料來源，或明確記錄從空基線重新開始；不得把測試帳號冒充恢復。
- 選定獨立託管 PostgreSQL、PITR 方案、異地加密儲存與金鑰保管；完成第一次異地下載還原演練。
- 圖譜四類別基本查詢與 Google 登入已通過；更多複雜語句與真實 LLM 解說仍未驗收。
- 推薦偏好部署及 PostgreSQL schema 核對已完成；會員偏好寫入、清除的真實 UI 流程仍待驗收。
- 照片模型現有服務／接線與正式 API 網域恢復；GPU 測試需明確範圍、一次請求、有逾時、無自動重試。

本次資料讀取與診斷不代表整個平台已達正式上線驗收標準。

完整功能/API 清單見 [功能驗收表](PLATFORM_FUNCTION_ACCEPTANCE_2026-12-01.md)。

## 第三批：已套用並完成非模型頁面驗證

發現 `SkinRecordService.current_report` 雖計算 `enrichment_llm`，卻仍把 `self.llm` 傳入顯示說明 helper。已改為傳入 `enrichment_llm`，補上有 note 且明確檢查呼叫次數為 0 的測試；原本只丟例外的假模型會被 helper 吞掉，不能證明沒呼叫。

另修正前端膚況表單 ISO 日期、非空部位／狀況、程度 1～5 的 422 驗證，並避免存檔／資格查詢錯誤向使用者暴露內部例外內容。既有會員 401／403 維持原狀。

第三批只以 AST 更換報告內的一處引數、表單 schema 與兩個 route 函式；不整份覆寫遠端模組。部署包 `blink-report-repair-20261201.tar.gz` SHA256 為 `b169e0cd4b7bcf4079912b2bb8ccbfed65aeb5195eb73b532dbfe2c308e34ec7`。工具會先確認 `AUTH_STORAGE_BACKEND=postgres`，不擅自切換資料儲存，並固定 `SKIN_REPORT_SYNC_LLM=0`。已在暫存假檔案樹驗證套用、編譯及原樣回復，沒有匯入 app 或連資料庫。

遠端 preflight 確認 AUTH_STORAGE_BACKEND 與 BLINKAI_IDENTITY_READ_STORE 均為 postgres，原 SKIN_REPORT_SYNC_LLM 未設定；未切換資料庫。已備份並套用 3 檔至 ops/archive/report-repair-20261201，再由既有 controller 單次重新載入 API，PID 37241。設定明確固定 SKIN_REPORT_SYNC_LLM=0，顯示說明與報告生成都使用受開關控制的 enrichment_llm。

瀏覽器真實會員驗證：膚況報告成功載入並顯示 0 筆；基本資料／推薦偏好成功載入；人格測驗顯示第 1/5 題；知識地圖藥品分類 A 酸成功顯示口服與外用兩個關聯節點。未填造膚況紀錄、偏好或人格答案，故不把這些寫入流程算成真實使用者驗收通過。

## GitHub 驗證

程式提交 f51493e18202c0763635878538234b188964d375 已推送 knowledge/topic-a；[Platform validation](https://github.com/personalfinancialmanagementplatform/cosmetic-agent/actions/runs/46634969778) 全部成功，包含離線後端、前端建置、CPU 檢查與 mock-agent 測試，沒有執行學校 GPU 推論。後續僅補部署證據文件，無須重跑未變更程式的檢查。

## 照片推論準備：尚未送出真實請求

使用者已允許嘗試推論，本輪範圍限定為復用已就緒且不忙碌的遠端照片服務，以既有公開樣本送出一次請求、不並行、不自動重試。服務未啟動、失敗或逾時即停止；不以本輪驗證自行啟動／重啟模型。前端請求期限為 90 秒，模型生成的 `max_time=60` 不代表硬性取消 GPU 工作，逾時後不得補送。

本機程序盤點發現目前 SSH 僅轉送 8010，8025 沒有 listener，不能把後端連通視為照片連通。遠端即時程序／健康狀態仍待 JupyterLab 查核；尚未執行推論，也未修改現有 SSH 或遠端模型程序。

來源修正：`experiments/skin-vlm/photo_service.py` 原本在暖機失敗或輸出無效時最多進行兩次真實推論，現改為一次即停止並標示 failed。三項相關 mock 測試通過，涵蓋成功、無效輸出／缺少公開樣本、生成例外，明確檢查呼叫次數；測試期間阻擋 torch／transformers／vllm 匯入與 socket 連線，總期限 30 秒。此修正尚未套用遠端實際 serving source，不宣稱遠端已具備相同保護。
