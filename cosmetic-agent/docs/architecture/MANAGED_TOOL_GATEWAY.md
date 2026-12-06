# 工具管理、格式驗證與故障回報


## Shared retry limit update

Managed calls now share a maximum of two retries per turn, also charged to the
existing four-call budget. There is no automatic retry. See
[retry semantics and scope](TURN_TOOL_CALL_BUDGET.md#shared-retry-limit-2026-12-06).
The original gateway delivery described below remains the basis for permissions,
contracts and HTTP/SSE error handling.

2026-12-06：以 `b2b0ddf` 的 main 為基礎移植五項功能，沒有合併整個 harness 分支。

## 已接入的範圍

| 功能 | 目前行為 |
|---|---|
| 統一工具入口 | 下面七個既有業務呼叫經 `mcp_registry.invoke_tool` |
| 權限 | 靜態 Agent 白名單，未知工具或不允許的 Agent 在 handler 前拒絕 |
| 格式 | 檢查入口 payload 與回傳契約、型別、文字／清單長度、JSON 大小與深度 |
| 追蹤 | 每回合 trace_id，每工具 task_id；安全紀錄與 HTTP、SSE、失敗任務重播一致 |
| 故障回報 | 降級回 HTTP 503 或 SSE error；保留已完成內容，任務標示 failed |

| Agent（由伺服器接入點指定） | 允許的工具 |
|---|---|
| root-orchestrator | member.context、member.preferences、skin.history |
| product-recommendation | product.search、knowledge.safety |
| knowledge-agent | knowledge.query |
| skin-tracking | skin.record |

這是程序內的管理入口，不是可讓外部客戶任意選工具／handler 的 MCP 伺服器。
Agent 身分不能從 HTTP 輸入覆寫；既有登入與資料所有權驗證仍由原 API 負責。
評論工具、獨立 API、底層 SQL／模型 SDK 等尚未全部接入，不宣稱全專案工具已納管。

入口契約涵蓋使用者 ID、查詢、訊息、action 或 purpose 等必要欄位。
既有 intent、記憶物件、callback 等內部 Python 參數不轉為遠端協定，也未在此重新驗證全部欄位。
member.context 保留既有「準備背景、回傳 None」契約，不複製完整會員資料進工具紀錄。
回傳值的檢查副本可處理日期與 Decimal；不修改原來的業務回傳物件。
膚況結果必須有 reply、done、session；尚未完成時必須提供可續接 session。

## 與四次額度共用

管理入口沿用 main 的 `tool_call_budget`，不另設計數器。
每次實際 handler 只扣一次；商品內的安全查詢另扣一次，兩者共用整回合額度。
權限或輸入檢查失敗尚未執行 handler，不扣次數，但本回合記為降級。
失敗重試不會自動執行。第五次在 handler 前攔截；快取命中不再次扣次數。

## 同回合風險結果重用

安全諮詢流程先執行 `knowledge.query`，再搜尋相關商品。若前一步成功且
帶有符合 `knowledge.safety` 契約的結構化 payload，Root 會將檢查結果交給商品流程，
沿用其中的 warnings 與 ingredient_info，不再重複執行 `knowledge.safety`。
商品本身的過敏成分過濾與其他搜尋條件仍照常執行。

- 僅限同一會員、同一對話、同一回合 trace_id，且完整 intent 相同。
- 結果只在程序內傳遞，保存與取用時均複製資料；不建立跨回合快取，也不接受客戶端提供的檢查結果。
- 失敗、降級、缺少結構化 payload 或格式不符的結果不可重用。
- 不符合重用條件時，維持原本 Gate 與安全查詢流程；實際補查仍扣共用額度，超限仍回報降級。
- 重用不額外扣一次工具呼叫；先前已完成的安全諮詢與商品搜尋仍各自計數。
- 未變更四次上限、工具優先順序或歷史查詢策略，因此不保證所有複雜問題都能在額度內完成。

## 故障語意

- 成功結果不改業務內容，額外附上回合 trace_id。
- 失敗附 status、error_code、retryable、trace_id、task_id；已取得內容保留在回傳中。
- 下層即使捕捉錯誤，回合仍保留失敗狀態，不能悄悄算成功。
- 偏好管理入口使用 strict 讀取；資料庫故障不能偽裝成空偏好。沒有膚況歷史仍是合法空結果，資料庫故障則不同。
- 已開始的膚況操作若失敗或回傳不合法，retryable=false，避免呼叫方盲目重送未知結果的寫入；這不代表具備完整寫入冪等性。
- 原有 embedding_unavailable 等知識服務代碼保留；未知例外使用固定公開訊息，不回傳原始例外內容。
- JSON log 加入安全追蹤欄位，不記錄工具 payload 或原始例外文字。既有系統其他 log 不在本次全面稽核範圍。
- 已完成的 Root 回覆 metadata 保存追蹤與失敗欄位；SSE job 保存失敗 payload，重播沿用同一組 ID、不重跑工具。

一般入口 `/api/v1/chat`、`/api/chat/message` 將降級結果回 503。
串流已送出 HTTP headers，故以 SSE `error` 結束，不能再發 `done`。
正式前端已有處理 503／SSE error 的程式，不需改版面；錯誤訊息包含已完成的文字與未完成提示。
錯誤狀態下的商品資料仍保留在 API payload，但目前前端錯誤路徑不顯示商品卡片。

## 驗證方式與限制

離線測試共 73 項通過，包括原四次額度回歸、實際 Root／橋接函式的依賴替身測試、
權限、錯誤輸入／回傳、巢狀計數、失敗不自動重試、HTTP 503、SSE error、任務狀態、重播與資源釋放。
部分整合測試編譯實際函式本體、替換外部依賴，沒有啟動整個模型 app。

```sh
cd cosmetic-agent
PYTHONDONTWRITEBYTECODE=1 PYTHON_DOTENV_DISABLED=1 python -B -m pytest tests/services/test_tool_call_budget.py tests/services/test_managed_tools.py tests/test_managed_tool_routes.py tests/test_chat_routes.py tests/test_chat_stream_cleanup.py tests/test_chat_job_store.py -q -p no:cacheprovider
```

前端現有 `lib/api.ts` 的 5 項離線相容性檢查通過：HTTP 503、SSE error、正常 HTTP、正常 SSE、失敗任務查詢。
測試使用 mock fetch，不送網路請求；需要已安裝的 TypeScript（可用 BLINK_TYPESCRIPT_MODULE 指定本機模組路徑）。

```sh
node cosmetic-agent/tests/frontend_managed_errors.cjs
```

0b6bdd4 這次移植沒有新增 15 秒期限、自動重試／重試額度、工具優先排序、照片流程、外部 MCP／A2A 通訊或其他意圖修正。
沒有修改環境金鑰、資料庫 schema、前端版面或 runtime 啟動設定。
這些結果不代表已完成正式服務部署、GPU 推論、真實登入或完整聊天品質驗收。
