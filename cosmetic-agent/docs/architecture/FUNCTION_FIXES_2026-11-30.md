# 2026-11-30 現有功能修復結果

工作區：`/Users/qiao/cosmetic-agent-release-audit`，分支 `codex/production-hardening-20261128`。本輪再次核對 GitHub refs，main 仍是 `03f45713c1259005746474fb4b86eef196e2ca39`，1115 仍是 `6d317b25416a36c8bbd6e7674394c9f84111f6bd`。原工作區修改保留，未直接覆蓋 main 或整包合併 1115。

## 已完成的程式修復

| 問題 | 修復後行為 | 主要位置 |
|---|---|---|
| 諮詢改寫訊息／指令 | message、stream 與相容入口傳遞原文，flow/action 分開處理；保留舊快捷訊息 | `app/api/routes/chat.py` |
| 多輪狀態攔截切換 | 招呼、未完成句與明確切換優先於舊的等待狀態；諮詢可離開舊商品／記錄流程；保留結構化 503/SSE 失敗 | `agents/root/orchestrator.py` |
| 切換成功仍顯示舊 route | agent 明確回傳的 route 優先，不再被原請求 flow 覆蓋 | chat routes |
| 切換後下一句回到網址原模式 | 後端確認的流程作為下一輪 flow，按會話保存；紀錄完成／取消／失敗回 auto，clarify／emergency 不當作 domain flow | chat page、`frontend/lib/chat-request-flow.ts`、Root `next_flow` 契約 |
| 知識圖譜失敗殘留舊圖 | 換題載入中可保留舊圖，但節點不可點；失敗即清圖，成功且無關係則保留新主題並說明資料待補 | `frontend/app/knowledge-map/page.tsx` |
| 知識查詢／解說卡住 | 45 秒總期限涵蓋 headers 與成功／錯誤 JSON body；取消、換分類與晚到結果受隔離，逾時清 loading、不自動重送 | `frontend/lib/knowledge-request-deadline.ts` |
| 照片 busy 誤當 ready | ready=true 且 busy=true 顯示忙碌，送出前預檢忙碌會阻擋 POST；狀態恢復不會自動送照片 | photoAvailability、skin-photo page |
| 403 誤稱未登入 | 401、origin_not_allowed、一般 access_denied 分開顯示；逾時告知伺服器可能仍在處理 | skin-photo page／route |
| hosted 照片來源合約 | 保留 API 網域與 host-only cookie 流程，補精準 HTTPS origin allowlist、credentialed CORS 與無模型 OPTIONS；錯誤回應也保留合法來源 CORS | `frontend/lib/photo-origin-policy.ts`、`frontend/app/api/skin-photo/route.ts` |

原有模型代理的大小上限、時間上限、禁止 redirect、登入驗證與不轉送 cookie 到模型服務等限制保留。程式取消等待不是 GPU 硬體保護，也不能證明上游推論已取消。

## 已完成的驗證

- 對話：10 項隔離回歸通過，API 部分包含三種入口的 9 組文字子案例；測試執行實際 AST 方法與 fake dependencies，不匯入完整應用／模型／DB。
- 跨回合補修：新增前端 7 項、後端 5 項隔離測試通過，包含下一句、刷新、會話隔離、完成／取消／失敗回 auto，以及 JSON／SSE 傳遞 next_flow。原先 10 項未重跑。
- 跨回合 helper 嚴格 TypeScript 檢查、chat 頁面與回應型別語法檢查通過；這不是完整應用的 typecheck。
- 知識圖譜：15 項隔離測試通過，包括 headers/body 卡住、舊圖清除、晚到結果、取消與 timeout。helper 嚴格 TypeScript 與頁面語法檢查通過。
- 照片：10 組實際代理函式 mock 測試通過；更新後的 photo-availability 回歸通過。含正式跨域 OPTIONS、來源拒絕、401/403、busy、無自動重試及卡住的回應 body；沒有 socket/server。
- 照片 policy／availability 嚴格 TypeScript 與頁面／route 語法通過。
- 整合 source-contracts 離線檢查通過；不連外、不啟服務。
- 已通過且無相關修改的前輪 16 項部署回歸沒有重跑。完整 frontend build、完整 backend suite、線上登入／推論未執行。

驗證主要在本機 Node v25.8.1 與既有離線 Python 3.12 環境完成；專案 Node 固定 v24.15.0 的 CI／正式建置仍須在發布前確認。CI 已加入本輪指定回歸入口，本輪沒有推送或觸發 CI。

之後只有相關修改時才重跑對應項目：

```bash
# 後端純 mock；不讀正式設定或啟動應用
cosmetic-agent/.venv/bin/python cosmetic-agent/tests/test_chat_flow_regression_offline.py
cosmetic-agent/.venv/bin/python cosmetic-agent/tests/test_chat_next_flow_offline.py

# 前端依賴已依鎖檔準備後；只執行本輪四個受限 mock 檔
npm --prefix frontend run test:feature-fixes
```

## 尚未完成的正式接線

本輪僅做一次無照片／cookie 的公開 OPTIONS，0.32 秒得到 Cloudflare HTTP 403，沒有 CORS allow headers。不能確認是 edge／Access／WAF 還是 origin；沒有反覆探測，也沒有發 POST。

這台電腦沒有正式 3000／8010 監聽程序，未找到可核對的實際 ingress 設定。程式來源合約已修正，但公開網址的 403 **尚未在線上解除**；需要實際管理主機／設定位置才能套用與核對。

交付：[照片路由與外部阻塞說明](../../../ops/runtime/PHOTO_ROUTING_HANDOFF_2026-11-30.md)、[ingress 規則範例](../../../ops/runtime/photo-ingress.example.yml)。範例未套用，不包含 tunnel credentials，不應覆蓋既有完整設定。

## 下一階段資料工作

已完成 Git 快照的離線盤點，並準備 [知識圖譜補資料執行計畫](KNOWLEDGE_ENRICHMENT_PLAN_2026-11-30.md) 與 [機器可讀盤點](KNOWLEDGE_SNAPSHOT_AUDIT_2026-11-30.json)。先固定正式資料版本，再排缺口、核實來源、人工審查、小批 patch、離線驗收、可回復匯入；不在本輪匯入或生成 embedding。
