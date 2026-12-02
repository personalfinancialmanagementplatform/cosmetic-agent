# A 區資料交付與匯入準備

更新日：2026-12-01。這份文件說明候選資料、工程驗證及正式匯入之間的界線。
本次沒有 GPU／模型請求、正式資料庫寫入或服務重啟。

## 先看哪個檔案

| 用途 | 檔案／入口 |
|---|---|
| 按主題閱讀中心、關係、相鄰節點與來源 | 解壓 `output/knowledge-graph-2026-12-01/BLINK_A圖譜審查包_2026-12-01.zip`，開啟 `START_HERE.html` |
| 節點、關係欄位與顯示值 | [完整 Schema](KNOWLEDGE_GRAPH_SCHEMA.md)，以及 `data/knowledge_graph/schema/display_catalog.json` |
| 主題分工與關係圖 | [A 區進度](TOPIC_A_PROGRESS_2026-12-01.md) |
| 可重建的候選原始資料 | `data/knowledge_audits/topic_a_enrichment_candidate_2026-12-01.json` |
| 正規化候選圖 | `data/knowledge_graph/v2/candidates/kg-topic-a-enrichment-20261201.json` |
| 五批順序、依賴與版本雜湊 | `data/knowledge_audits/topic_a_review_plan_2026-12-01.json` |
| 四筆官方藥證快照與逐欄差異 | `data/knowledge_audits/topic_a_license_records_2026-12-01.json` |

上述資料位於 Git 儲存庫的 `cosmetic-agent/` 後端目錄內；`output/` 位於儲存庫根目錄。
正式 Neo4j 的內容不能單憑 Git 檔案推定。候選尚未加入正式 demo bundle，網站不會因推送這批資料而自動發布待審內容。

## 本批交付

新增 31 個候選節點、52 條關係，引用 21 個基線節點；23 個來源 ID 對應 21 個頁面。
所有新資料仍為 `needs-review`，不填寫虛構的審查人或臨床核准。
B 區由隊友維護，A 只透過既有 ID 引用共用節點。

| 順序 | 工作包 | 本批新建節點 | 關係 | 來源 |
|---|---|---:|---:|---:|
| 1 | A1 痘痘、出油與毛孔 | 9 | 23 | 7 |
| 2 | A2 色素、痘印與疤痕 | 9 | 11 | 8 |
| 3 | A3 日曬與老化外觀 | 6 | 10 | 3 |
| 4 | A4 成分使用注意 | 4 | 5 | 4 |
| 5 | A5 藥品成分使用注意 | 3 | 3 | 2 |

每批遵守來源最多 20、最多 50 個新節點與 100 條關係；共用節點只在首次使用的批次建立。
這是審查計畫，並非可直接送入 writer 的已核准 patch。

### 中心與周遭關係

中心的類型決定可解釋的鄰居：膚況中心連到表現、誘因、照護需求與注意事項；成分中心連到適用限制及照護需求。
例如曬傷的 `HAS_TRIGGER` 明確表示「過量日曬紫外線暴露」，不延伸成任何日照都造成傷害。
肝斑與痘後色素印記分開；外用 Tretinoin、Adapalene 與口服 Isotretinoin 不混為同一藥物。
反向展開可找相關中心，但不能由一個症狀反推確診。

排除既有 evidence holds 後，基線加候選的離線審查投影有 96 個節點、117 條關係、5 個連通分量。
其中 4 個分量含 A 區節點。唯一零度數的 A 節點是 `function_support_surface_skin_renewal`，原因是既有功效關係仍在 hold。
獨立藥名歧義／商品群沒有為了視覺連通而補上沒有證據的關係。
這些數量描述整體審查投影，不表示全部都是新資料或已上線內容。

### A5 官方資料的限制

使用 TFDA 官方完整 CSV 匯出 ZIP，完整掃描 72,146 筆資料後，四個許可證完整字號各唯一對應。
報告保留來源網址、下載檔雜湊、原文日期、欄位差異與檢查日期。
原始約 10 MB ZIP 未放入 Git；交付包只保存必要的公開欄位及可追溯資訊。
匯出資料的註銷欄空白不能證明藥證當下有效或商品仍在販售。
DrugProduct 欄位更新與 A5 的三條成分注意關係分開審查，不會直接改寫主資料。

## 修復既有節點引用

舊 writer 要求關係兩端都放在 `nodes`，卻又拒絕覆寫既有節點，導致新增關係引用基線節點時無法匯入。
新增 optional `existing_node_references`，將讀取前置條件與新增節點分開：

```json
{
  "existing_node_references": [
    {
      "id": "existing_node_id",
      "type": "SkinConcern",
      "expected_properties": {
        "name": "與已審核匯出一致的名稱",
        "review_status": "verified",
        "publication_status": "published"
      }
    }
  ]
}
```

此片段只展示格式，不能單獨匯入。完整 patch 仍須有來源、關係證據、審查人、審查日期及核准狀態。
引用 ID 必須唯一、與新節點不重疊、確實被關係使用。
writer 在同一交易的第一筆寫入前核對 namespace、型別標籤、唯一身分與指定屬性；引用節點不進入 `MERGE/SET`。
缺失、歧義、型別或屬性漂移會中止；draft 不能當成已核准引用。
舊格式仍支援，來源上限沒有提高。

離線 preview 會核對固定快照、拒絕合併覆寫既有新節點，並保留引用原值。
preview 對完整內容相同的新節點可視為不變，但不能證明正式 DB 的 patch 所有權符合 writer 條件。
正式 writer 另檢查 `knowledge_patch_id`／`knowledge_patch_sha256`，因此 preview 成功不代表可跳過 live 前置核對。
記憶體 before/after 回復測試不等於正式 DB 已提交交易的回復機制。

## 進正式 demo 前的順序

1. **資料審查**：逐條核對 HTML 中的來源、定位、限制與顯示文字；記錄真實審查人和決定。不將「找到來源」直接改成「臨床批准」。
2. **核對正式版本**：確認 Neo4j 目標與現行版本後，以既有有上限的公開匯出工具取得快照；比對 Git 基線及共用節點。不能猜測正式資料與 Git 完全相同。
3. **建立已審核 patch**：依 A1→A5 順序，只納入通過審查的資料，引用已存在或前批已提交的節點。DrugProduct 更新另列。
4. **先驗證回復**：在可還原環境建立並演練已提交批次的復原流程；目前尚無 live rollback 實作與驗收，不直接上正式庫試錯。
5. **單批匯入與讀回**：安排單一 writer 時段，核對每批數量、來源、方向和版本，再決定下一批；並行 writer 的競爭風險尚未消除。
6. **發布 demo**：由核准快照重建 demo bundle，再驗證分類展開與 API 回應。真實 LLM／GPU 品質驗收另依 GPU 指引指定位置、單次請求及停止條件。

目前已完成來源與格式整理、分批計畫、引用工具修復及隔離測試；尚未完成真人資料審查、正式版本對齊、live rollback 或真實模型驗收。
這些狀態不能用 CI 綠燈或 Vercel 建置成功代替。
