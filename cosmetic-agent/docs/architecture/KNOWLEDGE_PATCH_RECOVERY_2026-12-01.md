# 知識圖譜小批匯入與回復

最新狀態：A0～A5 已完成正式匯入與完整回讀比對，詳見 [正式發布紀錄](TOPIC_A_PRODUCTION_RELEASE_2026-12-01.md)。匯入前 15:16 GMT+8 On Demand 快照已完成。本文末段的缺口為工具建立時的歷史狀態，已由正式發布紀錄結案。

待審的既有引用可使用 `reference_review` 記錄本批關係限定的來源審查，必須綁定完整原屬性雜湊、labels、來源與本批 incident edge IDs；不修改原節點的全域審查狀態。Aura UI 匯入使用 `render_reviewed_patch_cypher.py` 產生的單一交易，與 Python CLI 共用屬性／驗證規則，但不繼承 CLI 逾時。

本工具處理「只新增節點／關係」的已審核 patch。既有引用節點不修改、不刪除。
既有節點的欄位修訂、重新分類或審核狀態變更，不能套用這份回復機制，須另作有原值紀錄的遷移。
使用者已確認 Aura `Instance01` 是本專案目標；不再要求另找資料庫管理者來重複確認。

## 每批必須先保存回復紀錄

`recover_reviewed_knowledge_patch.py prepare` 不連資料庫，依實際 writer 的共用屬性產生器建立紀錄，包含：

- 原始已審核 patch 與 SHA256。
- 目標 scheme、host、port、database，避免同一主機不同連接埠被當成同一庫。
- 新節點／新關係的完整預期內容、型別、方向與批次所有權。
- 整份紀錄的 SHA256。這是內容一致性檢查，不是簽章或臨床核准證明。

輸出檔不能覆寫；寫入後 flush/fsync。正式 writer 的 CLI `--apply` 現在要求
`--recovery-receipt`，並核對 patch 雜湊及完整連線目標，才允許開始寫入。
驗證／prepare 預設離線，不讀取 `.env` 或載入資料庫 driver。

以下是操作格式，路徑與主機須換成已核對的值；待審 candidate 不能直接當成 approved patch：

```sh
python3 cosmetic-agent/scripts/recover_reviewed_knowledge_patch.py prepare approved-patch.json \
  --host VERIFIED_AURA_HOST --scheme neo4j+s --port 7687 --database neo4j \
  --output NEW_RECOVERY_RECEIPT.json

# 預設只檢查回復紀錄，不連線。
python3 cosmetic-agent/scripts/recover_reviewed_knowledge_patch.py check NEW_RECOVERY_RECEIPT.json

# 實際匯入前，保存原始備份並核對當前資料版本。
python3 cosmetic-agent/scripts/apply_reviewed_knowledge_patch.py approved-patch.json \
  --apply --acknowledge-patch EXACT_PATCH_ID --recovery-receipt NEW_RECOVERY_RECEIPT.json
```

## 回復時的保護

回復查核會核對完整屬性與 labels，並檢查新節點所有方向、所有型別的關係。
以下任一情況發生，會拒絕整批撤回：

- 節點或關係缺少一部分、重複，或出現不在紀錄中的同批物件。
- 內容、型別、端點或批次所有權被後續修改。
- 後續新增的關係依賴這批節點，包括來自其他 namespace 的關係。
- 實際刪除筆數與預期不同。

所有刪邊、刪節點放在同一個 explicit transaction，最後才 commit，沒有自動重試。
使用一般 `DELETE`，不使用 `DETACH DELETE`；不會為了刪除節點而連帶清除未知關係。
Neo4j 的一般刪除與交易語義依據：[DELETE 文件](https://neo4j.com/docs/cypher-manual/current/clauses/delete/)、
[交易文件](https://neo4j.com/docs/cypher-manual/current/introduction/cypher-neo4j/)。

整批已不存在時回報 `absent`，不再寫入；這不代表其他獨立批次也已還原。
有後續批次引用時，應先依相反順序撤回後續批次，不能解除保護硬刪。

```sh
# 只讀取當前批次，檢查是否可撤回，不刪資料。
python3 cosmetic-agent/scripts/recover_reviewed_knowledge_patch.py check NEW_RECOVERY_RECEIPT.json --read-live

# 僅在確定單一 writer 操作時段，且確實需要撤回時使用。
python3 cosmetic-agent/scripts/recover_reviewed_knowledge_patch.py check NEW_RECOVERY_RECEIPT.json \
  --read-live --execute --acknowledge-patch EXACT_PATCH_ID --exclusive-writer
```

`--exclusive-writer` 是操作人員對已安排時段的確認，不是跨程序鎖，也不是停止其他 writer 的機制。
`recover()` Python API 供受控測試及整合使用；應由上述 CLI 執行正式操作，不繞過目標及操作條件。
連線只讀標準後端 `.env`／環境變數，不要求在聊天輸入密碼；遠端連線要求驗證 TLS。
每個交易限 10 秒、單一連線池、無自動重試，CLI 另有 20 秒上限。
若連線中斷而無法確定 commit 結果，停止後先以 `--read-live` 核對，不自行重送。

## 隔離驗證與正式狀態

本機只執行封鎖 socket 的測試，涵蓋完整撤回、冪等、資料漂移、後續依賴、交易失敗、目標錯誤與離線預設。
GitHub `Knowledge recovery rehearsal` 使用獨立 Neo4j 容器與合成資料，先要求空資料庫，再測試真實提交後撤回。
演練程序只接受 CI 環境、固定 loopback 17687、合成帳密及拋棄式資料確認；不讀正式 `.env`。
容器限 1 CPU、1 GiB，演練限 60 秒；不使用 GPU、不呼叫模型，也不建立 Aura 付費實例。
最終驗證以該提交的 workflow 結果為準；隔離演練成功仍不等於正式庫已執行還原。

`7b08ecd` 的[首次真實 Neo4j 隔離演練已通過](https://github.com/personalfinancialmanagementplatform/cosmetic-agent/actions/runs/46594573065)：
提交後撤回、重複撤回、內容漂移拒絕、外來關係拒絕、只讀檢查不變，五個場景全部完成。
之後補強明示 `:0` 連接埠必須拒絕的邊界；後續提交仍由同一專用 workflow 驗證。

已看到的 Aura 排程快照為 2026-12-01 13:53 GMT+8；實際資料匯入前需再確認備份時點。
先前的公開欄位 JSON 匯出是版本核對資料，不是完整 DB 備份。
正式候選仍須處理 [實際版本差異](AURA_VERSION_AUDIT_2026-12-01.md)：11 個缺少的引用、3 個待審引用及發布狀態。
本次回復工具的實作／演練不會自動批准這些資料或直接匯入正式庫。
