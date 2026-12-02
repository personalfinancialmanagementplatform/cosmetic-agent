# 平台功能離線驗收補充（2026-12-01）

工作區為 `cosmetic-agent-release-audit` 的 `knowledge/topic-a`。這份文件記錄本輪新增的離線證據；不把 mock 通過視為正式資料、真實模型或瀏覽器全流程已驗收。

## 本輪補修與實際結果

| 項目 | 發現與修復 | 驗證結果 |
|---|---|---|
| 報告隱性模型呼叫 | `SKIN_REPORT_SYNC_LLM` 原先只控制 summary，display note 仍傳入 `self.llm`。兩者現在共用 `enrichment_llm` | 3 個案例通過：未設定／明確關閉均零模型呼叫，明確開啟才呼叫 fake LLM，原始 note 不變 |
| 會員資料所有權 | 補足共享身份解析函式的隔離證據，沒有改授權規則 | 4 項通過：session 優先於 body/query 的 user_id、無 session 拒絕、失效會員不降級 guest、guest 僅接受驗證過的 Cookie |
| 膚況表單輸入 | ISO 日期、程度 1–5、非空部位及狀況在 HTTP 邊界驗證；domain validation 回傳 422 | 4 項通過，其中 10 組錯誤輸入皆 422 且沒有寫入 fake store；合法日期與 owner 映射保留 |
| 例外資訊 | 前端存檔及報告資格查詢不再將內部 exception 拼進 500 回應或日誌；HTTPException 保留原狀態 | 同上測試確認 response/log 不含模擬機密，403 不誤報 500 |

報告原有測試只提供沒有 note 的紀錄，且模型例外會被 enrichment helper 捕捉，無法證明「沒有呼叫」。本輪加入非空 note 以及呼叫次數為零的斷言，避免再次假通過。

### 精確測試入口

- `test/test_skin_tracking_stability.py::test_current_report_does_not_call_llm_by_default`：2 個參數案例。
- `test/test_report_note_display.py::test_unlocked_report_includes_display_note_without_changing_stored_note`：1 個明確 opt-in 案例。
- `tests/test_member_identity_offline.py`：4 項。
- `tests/test_skin_record_input_offline.py`：4 項、含 10 組無效輸入子案例。

本輪合計 11 項通過，沒有啟動 app、GPU 或模型，沒有連線正式資料庫。報告回歸在 30 秒程序上限下執行，封鎖 socket 連線與模型框架匯入，只用 fake store/LLM。關閉 pytest 自動載入插件產生的 asyncio 設定警告不影響這 3 個同步案例。

## 既有證據與驗收邊界

| 功能 | 使用的證據 | 尚不能由此證明的內容 |
|---|---|---|
| 登入／授權 | 本輪先前 OAuth 6 項、CSRF 5 項；本補充新增所有權 4 項 | Google/LINE 授權平台設定、第三方可用性、遺失會員資料復原需獨立證據 |
| 每日簽到 | 已修可信 Origin 設定；既有 service 與 CSRF 回歸，不重跑未變更案例 | 資料庫唯一約束與實際發點需部署端確認；mock 不替代真實資料庫驗收 |
| 個人資料／偏好 | 靜態確認 profile router 注入 `_require_auth_session`；前端偏好回歸由前端工作負責 | 尚未據此宣稱完整個人資料寫入、刷新及回讀已成功 |
| 對話分流 | 沿用 [11/30 修復紀錄](FUNCTION_FIXES_2026-11-30.md) 的 10 項分流、5 項 next_flow 後端回歸，未重跑 | 真實回覆品質、第三方模型及記憶體服務可用性 |
| 膚況紀錄／報告 | 本輪上述 HTTP 邊界與模型 gate 回歸；有效保存使用 fake store | 真實會員的寫入／跨日統計／權限／刪除回讀與顯示仍需部署驗收 |
| 知識圖譜 | 主工作已完成的 alias/category/pipeline 回歸不重跑 | 不代表已驗證語言模型品質或所有主題資料完整度 |

遠端還需確認 `AUTH_STORAGE_BACKEND=postgres` 與預期一致：部分相容 profile/skin store 入口仍保留 `neo4j` 預設分支，而新登入工廠預設 PostgreSQL。這是部署核對項，不能只靠會員登入成功推定所有資料都存到同一處。

## 最小部署範圍

- 報告服務只替換 `build_report_display_notes` 的模型參數，其他計算及資料寫入不動。
- `skin_records.py` 只更新 `FrontendSkinRecord`、`current_skin_report`、`create_skin_record_frontend` 及所需 import。
- 遠端舊檔應先核對 AST、備份原始雜湊、保留 decorators，再替換上述節點；不整份覆蓋舊版路由。編譯檢查不等於正式驗收。

本輪未新增測試資料到正式庫，未執行完整 pytest、負載測試或真實模型呼叫；已通過且無相關變更的檢查沒有重跑。
