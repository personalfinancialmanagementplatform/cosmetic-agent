# 現有功能診斷：對話、知識圖譜、膚況辨識

> 11/30 更新：以下保留診斷當時的重現證據。程式修復與 mock 結果已記於 [11/30 修復紀錄](FUNCTION_FIXES_2026-11-30.md)；公開照片入口仍有部署端 403 待解除。

日期：2026-11-29，Asia/Taipei。範圍是以 GitHub main `03f45713c1259005746474fb4b86eef196e2ca39` 建立的修復工作區；本次沒有重新推定線上服務版本。前輪部署修復保留，本輪沒有修改這三項功能的實作。

已確認四項功能問題，另有一項照片入口與代理合約不一致待核對部署。沒有啟動網站、後端、資料庫或模型，沒有 GPU 推論、相機操作或效能壓測。

## 1. 對話：膚況諮詢會改寫使用者訊息與流程指令

優先度：高。來源：`app/api/routes/chat.py` 的 `chat_message` 與串流 `run_agent`。

當 `flow=skin_consult`，API 無條件加上 `__knowledge_consult__:`，但相容 `/api/v1/chat` 入口保留原文。隔離執行原始碼中的 handler，依賴與 agent 全部替換為 fake，共比較三個入口、三種訊息：

| 輸入 | /api/v1/chat 傳給 agent | 前端 message／stream 傳給 agent |
|---|---|---|
| `你好` | `你好` | `__knowledge_consult__:你好` |
| `cycle_skin_tracking` | `cycle_skin_tracking` | `__knowledge_consult__:cycle_skin_tracking` |
| `__knowledge_consult__:保濕是什麼` | 原值 | `__knowledge_consult__:__knowledge_consult__:保濕是什麼` |

`agents/root/orchestrator.py` 先比對 `cycle_` 指令，再處理 `__knowledge_consult__:`；改寫後的 cycle 指令不再以 `cycle_` 開頭，會進知識分流。重複 prefix 也會使交給知識 Agent 的 query 留有內部標記。一般招呼被送進固定知識路徑，可能增加不必要的模型工作。

修復方向：用獨立的 flow/action 傳遞分流資訊，保留訊息原文；一起核對 Root Agent 的狀態切換與明確諮詢處理，不能只刪除 prefix 就宣稱完成。`1115` 的 `6d317b2` 有相關修改，但其 orchestrator 也有與 main 不同的錯誤處理，不能直接整檔覆蓋，尤其要保留 main 的 `KnowledgeServiceUnavailable` 行為。

## 2. 知識圖譜：查詢失敗仍顯示上一筆圖

優先度：中。來源：`frontend/app/knowledge-map/page.tsx` 的 `runQuery` 與 graphPanel。

隔離執行現行 `runQuery`：初始圖為「上一筆主題 A」，改查「新主題 B」，fetch 回傳受控失敗。結果：query 已變為 B、有錯誤訊息，但 graph 仍是 A。畫面會繼續渲染舊中心與關聯，沒有明確標示它屬於上次成功查詢。

修復方向：新查詢開始／失敗時清除舊結果，或明確標示「上一筆結果」，避免使用者把舊圖當成新主題的查詢結果。保留成功但無 edges 時的「關聯資料待補」狀態，不把無資料混成服務故障。

## 3. 知識圖譜：查詢與解說沒有前端總逾時

優先度：高。來源：同檔 `runQuery`、`loadExplanation`。

兩處只有 AbortController，供新操作或離開畫面取消，沒有計時器或 timeout signal。受控永不完成的 fetch mock 下，loading 保持 true，建立的期限計時器數為 0。診斷取得狀態後主動結束 mock，未等待真實連線。

修復方向：讓 fetch 與 response body 共用有上限的總期限；逾時顯示明確失敗、結束 loading，不自動重送。取消前端等待不代表後端推論停止，仍要維持後端工作未結束前不釋放 admission 的保護。

## 4. 膚況辨識：模型忙碌卻顯示可分析

優先度：高。來源：`frontend/app/skin-photo/photoAvailability.ts:classifyPhotoAvailability`。

實際呼叫分類函式：HTTP 200、`{ready:true,busy:true}` 會回傳 `ready`。頁面的可分析條件只檢查 ready 與 checking，因此模型仍處理前一張照片時，介面會允許新分析。現有 `frontend/tests/photo-availability.mjs` 甚至將這個行為寫為預期，因此「舊測試通過」不能排除功能問題。

修復方向：區分 ready 與 busy；busy 時停用送出、保留照片與備註，僅做受限的健康狀態確認，不能自動補送照片。逾時後尤其不能把 ready=true 視為前一筆已結束。

`experiments/skin-vlm/photo_service.py` 仍使用非阻塞鎖拒絕重疊推論，所以本項證據證明的是前端忙碌判斷錯誤與多餘請求風險，**不是 GPU 鎖死根因已被證明**。

## 5. 膚況辨識：跨網域入口與同源代理合約不一致

優先度：上線前必須查清；尚未證明線上故障。

頁面使用 `${API_ORIGIN}/api/skin-photo`，公開網站預設指向 `https://api.blinkai.tw`；這是 main 的 hosted API 更新。此 repo 的照片 handler 位於 Next.js `frontend/app/api/skin-photo/route.ts`，POST 來源檢查要求 Origin 與請求 Host 同源。

使用標準 Request 物件，隔離執行原始 POST handler 的來源檢查：

- URL／Host：`https://api.blinkai.tw/api/skin-photo`／`api.blinkai.tw`
- Origin：`https://www.blinkai.tw`
- 結果：HTTP 403，`{"error":"origin_not_allowed"}`，沒有進入驗證登入或模型呼叫。

頁面又把所有 403 當成 login_required，所以這種來源拒絕會被顯示成「請先登入」，即使使用者已有登入。

實際 `api.blinkai.tw` 是否由另一個照片服務或 gateway 處理，本次沒有連線確認。因此這是 repository 合約的重現，不能直接宣稱正式照片功能目前一定失敗。修復前要確認真正 upstream、CORS、cookie 與路徑映射；不能直接把組員的 hosted API 更新改回去。

## 膚況模型現有能力與弱點

來源：`frontend/public/skin-research/current-metrics.json`，資料更新時間 2026-11-17。這是歷史 80 張驗證資料（64 張皮膚、16 張物件控制），且驗證資料曾用於選擇模型；不是本輪新測結果，也不是獨立、代表性手機照片準確率。

| 外觀特徵 | 精確率 | 召回率 | F1 | 此資料中實際有特徵的命中數 |
|---|---:|---:|---:|---|
| 痘痘樣突起 | 66.7% | 81.1% | 73.2% | 30 / 37 |
| 泛紅 | 75.8% | 56.8% | 64.9% | 25 / 44 |
| 深色痕跡 | 50.0% | 25.0% | 33.3% | 4 / 16 |
| 脫屑 | 70.0% | 50.0% | 58.3% | 7 / 14 |

深色痕跡與脫屑有明顯漏判；不能只看包含負樣本的 Accuracy 而宣稱辨識成熟。文件記錄的 serving model 為官方 Qwen3-VL-4B base、沒有 adapter；實際執行中的版本本次未驗證。

目前功能只承諾四種可見特徵。沒有毛孔、皺紋、凹洞深度、油乾肌、疾病或精準病灶定位的驗收證據。照片結果目前僅提供前往 `/skin-record` 的連結，不會自動帶入或儲存辨識結果；頁面有明確說明「結果尚未存入日記」，因此列為使用流程限制，不列成資料遺失 bug。

## 本次驗證邊界與修復順序

- Python：從 AST 擷取實際 chat handlers，執行 9 個受控呼叫；只用 stdlib 與 fake dependencies，不匯入整個應用。
- 前端：從 TypeScript AST 擷取實際函式，隔離重現舊圖殘留、無期限等待、busy 誤判與跨域 403；fetch 全部由 mock 取代，總診斷有 5 秒停止界限。
- 沒有重跑已通過的部署回歸、完整測試、build 或模型推論。這些不是三項功能完整驗收的替代品。
- 先修對話訊息／指令傳遞、圖譜期限與舊結果顯示、照片 busy 與錯誤分類；再核對照片實際 gateway 合約。
- 模型準確度改善另立資料與品質工作，不為了週三上線臨時反覆推論或再訓練。上線時維持實驗功能與人工確認定位。

本輪完成診斷與重現，以上功能缺陷尚未修復；前輪部署修復的 16 項離線測試通過，不代表這些功能已全部通過驗收。
