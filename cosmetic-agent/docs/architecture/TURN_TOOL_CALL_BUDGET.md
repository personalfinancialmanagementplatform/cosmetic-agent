# 整回合共用工具呼叫額度

## 2026-12-07：次數限制預設關閉

`TOOL_CALL_LIMITS_ENABLED=0`（預設）關閉每輪 4 次工具呼叫與 2 次失敗重試上限。
這不是模型 SDK 推論次數限制。工具白名單、輸入驗證、追蹤編號、錯誤紀錄與既有逾時仍保留，
也不新增自動重試。設為 `1` 可恢復以下歷史限制行為。



## Shared retry limit (2026-12-06)

The current main budget allows at most two retries across a turn. A call to a
previously failed managed tool counts as a retry, whether the failure was an
exception, invalid output, or a returned error/degraded envelope. Retries also
consume the existing four-call budget; no automatic retries are introduced.
Success clears that tool's failed marker but does not refund spent retry slots.
Nested agents and copied thread contexts share the same counters and lock.
The next turn starts fresh. Input/permission rejection before execution consumes
neither a call nor a retry. A blocked retry raises `tool_retry_limit_exceeded`
before running the handler; existing trace and HTTP/SSE failure handling apply.
Write failures remain unsafe to repeat unless the existing response says otherwise.
This limit does not make writes idempotent and does not manage SDK-internal retries.

Product adapter import failure retains catalogue results as degraded with an
explicit missing-risk-check warning. Unused clarification/copywriting imports
are removed. The candidate Agent Card settings cleanup is not included: main
has no Agent Card implementation. No 15-second deadline, history-skipping policy,
photo flow, or conflict-driven automatic product search is introduced here.

這是移植到 `main` 的獨立呼叫次數限制，不是合併整個 Harness 分支。

## 一回合與上限

一次 `RootAgentOrchestrator.process()` 是一回合，例如使用者送出一則訊息。
使用者接著回覆確認，是下一回合。每回合最多執行四次受管理的業務呼叫；
第五次在執行 handler 前拋出 `ToolCallLimitExceeded`。

`app/services/tool_call_budget.py` 使用 ContextVar 保存回合物件；轉交其他
Agent、進入巢狀 context 都共用同一個物件，不能用新的 context 重設次數。
新的獨立回合重新計數；正常完成或例外離開時都還原 ContextVar。
複製 context 到執行緒時共用計數鎖。手動建立的新執行緒需明確傳遞 context；
不傳遞 context 的呼叫不受這個回合管理。

## 已接入的呼叫邊界

| 名稱 | 既有程式入口 |
|---|---|
| member.context | Root 載入會員背景 `_prepare_profile_context` |
| member.preferences | Root 的偏好預載與必要時重新載入 |
| skin.history | `get_skin_context` 的快取 miss loader |
| product.search | Root 呼叫商品 Agent／A2A 商品包裝層 |
| knowledge.query | Root 呼叫知識 Agent |
| knowledge.safety | 商品 A2A 層呼叫知識安全補強 |
| skin.record | Root 呼叫膚況紀錄 Agent，包括蒐集與確認階段 |

成功、失敗的實際 handler 呼叫都消耗一次；被攔下的第五次不執行。
既有膚況歷史快取命中不會再次扣次數。商品 Agent 轉交知識安全補強，
會另外消耗一次，兩者共用 Root 的額度。

這不是所有 SQL、模型 SDK、網路請求的計數器。意圖解析、回覆文字生成、
對話持久化、遙測、認證與獨立 API 不納入此次業務呼叫上限。
底層 `call_managed_tool` 單獨使用時仍需顯式建立回合。正式接入點改經
`invoke_tool` 驗證權限與格式；它在獨立呼叫時建立回合，在 Root 內共用既有回合。

## 達上限的行為

- 回傳 `status: degraded`、`error_code: tool_call_limit_exceeded`、`retryable: true`。
- 回覆明確說明部分查詢／檢查尚未完成，提示縮小需求；不自動重試。
- 商品已查到、但後續安全補強達上限時，保留商品與警告，不能視為檢查通過。
- 膚況 Agent 尚未獲准執行時不清空草稿，也不執行寫入。
- Root 在寫入對話回覆前附加未完成提示；即使下層捕捉例外也仍標示降級。
- 管理入口加入後，降級結果回 HTTP 503；串流發送 SSE `error`，不發 `done`。
  結果保留已完成資料和追蹤編號，詳見 [工具管理與故障回報](MANAGED_TOOL_GATEWAY.md)。

例如會員、偏好、膚況歷史、商品搜尋已用四次，接著的知識安全補強會被
攔下。此次沒有加入工具優先排序或自動略過歷史，因此複雜請求可能得到
部分結果；不能因為有商品卡片就判定所有檢查都完成。

## 範圍與驗證

呼叫額度本身不提供 15 秒期限、自動重試或 MCP／A2A 外部協定；
工具白名單與格式檢查由後續的管理入口提供。此計數功能未帶入
照片流程、前端版面或測試分支的其他意圖修正。沒有變更資料庫 schema。

離線驗證（2026-12-06）：

```sh
cd cosmetic-agent
PYTHONDONTWRITEBYTECODE=1 PYTHON_DOTENV_DISABLED=1 python -B -m pytest tests/services/test_tool_call_budget.py -q -p no:cacheprovider
```

首次提交的 17 項通過：第五次攔截、巢狀共用、下一回合重設、失敗清理、並行回合隔離、
複製 context 的競爭限制，以及實際 Root／知識／膚況／A2A／快取函式的
mock 整合。整合測試編譯實際函式本體並替換依賴，不 import 整個 app，
不連 GPU、模型或資料庫。這不是完整聊天品質、部署或線上 readiness 驗收。
