# 部署前 CI 修復紀錄（2026-12-01）

`Platform validation` 是部署前檢查，不會部署正式服務。分支 `knowledge/topic-a`
的 [第 8 次檢查](https://github.com/personalfinancialmanagementplatform/cosmetic-agent/actions/runs/46569973469)
因 6 個 pytest 收集錯誤停止，並非畫面上的 Node.js 版本警告導致。

| 問題 | 修復與驗證範圍 |
|---|---|
| `jsonschema` 裝在 runner Python，pytest 卻用後端 venv | 加入 `requirements-full.txt` 與雜湊鎖檔；圖譜腳本統一使用後端 Python；原 79 個套件版本維持不變 |
| 5 支離線測試的同層匯入只支援直接執行 | 區分套件相對匯入與 script 匯入；50 個相關測試通過 |
| 3 支測試永久覆寫 socket，污染後續測試 | 改為範圍內封鎖與自動還原；45 個測試通過，逐項確認測試內禁止網路、結束後還原 |
| 舊分流程式碼字串斷言 | 以 AST 定位實際條件分支及知識代理 wrapper，保留兩條知識回答路徑與優先順序檢查 |
| freshness context 用字串次數判斷 | 使用既有離線 router harness，驗證 3 個入口先完成準備，再傳入同一個 context；包含 SSE 及空 context |
| 商品主要來源被附加來源覆蓋 | 與資料查詢契約一致，優先保留合法 `source_url`，無效網址才使用合法附加來源，保留去重與網址安全檢查 |

修復收集錯誤後的 [第 9 次檢查](https://github.com/personalfinancialmanagementplatform/cosmetic-agent/actions/runs/46570871438)
已跑完後端測試：1,108 項通過、4 項失敗、18 項略過。上表後三項處理這批新揭露的失敗；
最終驗收以 [此分支最新 Actions 結果](https://github.com/personalfinancialmanagementplatform/cosmetic-agent/actions?query=branch%3Aknowledge%2Ftopic-a) 的提交 SHA 為準。
本機僅執行受影響的限時離線檢查；完整建置與整合驗證留在 GitHub Ubuntu runner。
未啟動正式服務、未送模型請求、未改 GPU 設定；CI 成功不代表正式網站或資料庫已完成上線驗收。
