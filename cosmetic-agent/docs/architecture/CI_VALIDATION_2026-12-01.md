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

## Vercel 模型專案誤觸發（2026-12-01）

`d826275` 的 Vercel `skin-vlm` 預覽失敗於 `PYTHON_ENTRYPOINT_NOT_FOUND`。
這是建置入口錯誤，尚未執行照片分析，與 pytest 收集錯誤是不同事件。

已在 Vercel 儀表板核對兩個獨立專案：

| 專案 | Root Directory | Framework Preset | 本次處理 |
|---|---|---|---|
| `skin-vlm` | `experiments/skin-vlm` | Python | Ignored Build Step 由 `Automatic` 改成 `Don’t build anything`（`exit 0`），已儲存並重新載入確認 |
| `blink-ai-frontend` | `frontend` | Next.js | 維持既有設定，Node.js 24.x，沒有切換網站或正式網域 |

照片模型依賴學校 GPU、持久模型路徑與自訂 HTTP server，應由 `ops/runtime`
管理。Vercel 提示的 `photo_service:Handler` 只是候選入口；匯入它不會執行
`__main__` 中的模型初始化，也不能取代原本的 GPU 執行環境，因此沒有新增該入口。

本次修正停用不適用的 Vercel 模型自動建置，並非把模型部署到 Vercel，
亦不代表正式照片 API、登入、403 或推論品質已驗收。未送模型請求、未重新啟動服務。
舊失敗紀錄與已寄出的通知不會變成成功；後續 Git 觸發應由忽略步驟略過。

設定位置：[skin-vlm Build and Deployment](https://vercel.com/cosmetic-agent/skin-vlm/settings/build-and-deployment)。
這是 Vercel 儀表板設定，不會隨 Git checkout 還原。若未來真的要重啟此專案部署，
先確認新的非 GPU 部署架構與入口，再將 Ignored Build Step 改回 `Automatic`；
不要對目前的模型目錄直接按 Redeploy 或加入 Python 候選入口。
