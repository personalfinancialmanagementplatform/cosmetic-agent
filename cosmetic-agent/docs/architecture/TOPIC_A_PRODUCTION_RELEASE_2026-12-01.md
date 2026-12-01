# A 區圖譜正式匯入紀錄：2026-12-01

**已完成正式匯入與匯入後回讀驗證。** 目標為使用者確認的 Aura Instance01（`d0b78ab0`），資料庫 `neo4j`，命名空間 `BlinkKGv1`。這份紀錄取代先前文件中「11 個缺少引用、3 個待審引用、尚未匯入」的待辦狀態；歷史候選與審查紀錄保留。

## 本次成果

| 批次 | 內容 | 新增節點 | 新增關係 | 正式結果 |
| --- | --- | ---: | ---: | --- |
| A0 | 11 個缺少的基線引用節點 | 11 | 0 | applied |
| A1 | 痘痘、黑頭、油光、毛孔 | 9 | 23 | applied |
| A2 | 色素、肝斑、凹陷與凸起痘疤 | 9 | 11 | applied |
| A3 | 日曬、曬傷、外觀老化 | 6 | 10 | applied |
| A4 | Retinol、水楊酸的照護與注意事項 | 4 | 5 | applied |
| A5 | Adapalene、外用 tretinoin 的注意事項 | 3 | 3 | applied |
| **合計** | **六批各執行一次** | **42** | **52** | **回讀一致** |

新增關係包含症狀、誘因、相關照護與注意事項；每筆保存來源 ID、URL、標題、批次與審查範圍。修正候選來源 ID 衝突，補上黑頭不可擠壓的對應來源，收斂痘痘與嚴重程度描述，沒有增加未證實的治療效果。

三個待審引用 `need_hydration`、`need_uv_protection`、`drug_active_tretinoin` 已完成**限定本批關係用途**的官方來源核對，審查結果存於各 patch 的 `existing_node_references[].reference_review`。原節點的全域審查狀態、內容及 B 所有權均未改寫。這不等同批准其所有既有關係，也不代表臨床審查；本批 `clinical_approval=false`，用途為一般衛教。

## 正式驗證結果

- 匯入前：49 個節點、63 條關係；匯入後：91 個節點、115 條關係。
- 全部原始 49 個節點、63 條關係的完整屬性、labels、element ID、端點與方向均保持一致。
- 全部新增 42 個節點、52 條關係與六份回復紀錄逐筆一致，未發現多餘物件、缺漏或重複。
- B 原始資料修改數為 0。A 關係可以引用共用／B 節點，沒有改寫 B 節點或既有關係。
- 實際公開讀取程式的純函式投影保留所有新增關係；每個中心的鄰居類別與關係統計記錄於回讀報告。
- 沒有啟動服務、GPU、模型或真實語言模型解析。正式網站端到端與模型回答正確性不在本次驗證範圍。

證據：[正式回讀報告](../../data/knowledge_audits/topic_a_production_readback_2026-12-01.json)、[來源審查](../../data/knowledge_audits/topic_a_publication_evidence_review_2026-12-01.json)、[六批 patch 與回復紀錄](../../data/knowledge_graph/releases/topic-a-20261201/manifest.json)。

## 備份與回復

匯入前已在 Aura UI 確認 **2026-12-01 15:16 GMT+8 的 On Demand 快照為 Completed**。另保存前後完整 `BlinkKGv1` 屬性匯出於本機；它們不是整個資料庫備份，也未提交 Git。

| 檔案 | SHA256 |
| --- | --- |
| 匯入前完整屬性匯出 | `2df0099b4cc9543b9c08a8395fd176ddf7c1d8cae5cb8e09cc1a1e092bca0c14` |
| 匯入後完整屬性匯出 | `9186aecd8792a078702ba60cf8ec4499295111d42e35305e4243084b48c107b8` |

六份回復紀錄在匯入前產生。若日後確需撤回，先檢查後續資料依賴，再依 **A5 → A4 → A3 → A2 → A1 → A0** 處理。內容漂移、外來關係或數量不符時拒絕整批撤回；不可移除保護硬刪。正式庫沒有為了驗證而執行刪除／還原。

單筆 Aura Cypher 的寫入、筆數斷言位於同一交易。未知結果時不得重送；先回讀核對。UI 的查詢不繼承 Python CLI 的逾時設定，操作時仍須保持單一寫入者，不能把操作約定當作分散式鎖。

隔離 Neo4j 演練已通過：[d787462 專用演練](https://github.com/personalfinancialmanagementplatform/cosmetic-agent/actions/runs/46597305767)，涵蓋提交後撤回、重複匯入拒絕、引用漂移、外來依賴與末端強制失敗的交易回復。相同版本的 [Platform validation](https://github.com/personalfinancialmanagementplatform/cosmetic-agent/actions/runs/46597305642) 亦通過。後續文件／驗證器提交以各自 GitHub checks 為準。

## 維護入口與重現

| 工具 | 責任 |
| --- | --- |
| `prepare_topic_a_release.py` | 固定來源、分工、完整匯出與審查版本，產生六批 patch 與回復紀錄 |
| `apply_reviewed_knowledge_patch.py` | 共用欄位生成、引用身分與審查驗證 |
| `render_reviewed_patch_cypher.py` | 產生 Aura 單一交易 apply／inspect／rollback 查詢 |
| `verify_topic_a_release.py` | 離線逐筆比對正式前後匯出、完整回復紀錄及公開讀取契約 |

從儲存庫根目錄執行以下命令；使用已下載的完整屬性檔案，不會連線、推論或重新匯入：

```sh
python3 cosmetic-agent/scripts/verify_topic_a_release.py BEFORE.json AFTER.json \
  cosmetic-agent/data/knowledge_graph/releases/topic-a-20261201 \
  --after-provenance observed-aura-export --output NEW_READBACK_REPORT.json
```

`observed-aura-export` 僅適用於操作人員確實自目標 Aura 下載的檔案。離線 JSON 無法獨立認證匯出來源。`release-report.json` 保留匯入前準備狀態與原始雜湊；**最新正式狀態讀取 `manifest.json` 與回讀報告**，不要把歷史準備報告的 `production_import_complete=false` 當成目前尚未匯入。

完整欄位、關係及顯示值見 [Schema](KNOWLEDGE_GRAPH_SCHEMA.md)。舊的候選審查 ZIP 保留歷史用途，本次交付另提供正式匯入包，避免混用。

[下載正式匯入完成包](../../../output/knowledge-release-2026-12-01/BLINK_A正式匯入完成包_2026-12-01.zip)，解壓後開啟 `START_HERE.html`，可閱讀六批結果、42 個節點顯示值、52 條關係與來源表。包內附 Schema、審查與回讀報告、六份 patch／回復紀錄、18 份 apply／inspect／rollback Cypher，以及逐檔 SHA256。這些批次已執行，不應再次匯入。
