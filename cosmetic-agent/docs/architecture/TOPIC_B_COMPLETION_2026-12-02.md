# B1–B5 一般衛教基礎資料：Aura 補齊紀錄

2026-12-02（Asia/Taipei）。使用者要求「全部都幫我新增完」，範圍為既定 B1–B5 分工。四批均已提交至既有 Aura Instance01（`d0b78ab0`）、資料庫 `neo4j`、`BlinkKGv1` 命名空間，並在提交後另開交易回讀驗證。

## 本次結果

| 批次 | 新節點 | 新關係 | 更新節點 | 更新關係 |
|---|---:|---:|---:|---:|
| B2 酒糟、泛紅與眼部提醒 | 6 | 9 | 3 | 12 |
| B3 接觸皮膚炎、敏感與成分 | 19 | 37 | 0 | 0 |
| B5 清潔、產品反應與使用順序 | 13 | 22 | 0 | 0 |
| B1／B4 保濕與皮膚炎補充 | 9 | 23 | 0 | 0 |
| **合計** | **47** | **91** | **3** | **12** |

以上不重複計算先前完成的 B1、B4 批次。本次圖譜命名空間由 102 節點／139 條相連關係變為 149 節點／230 條相連關係；其中包含原有 A 區及證據來源節點，不能稱為全都是 B 資料。

更新的三個節點為 `concern_rosacea`、`concern_facial_redness`、`need_soothing`。十二條更新關係依既有起點／關係型別／終點辨識，保留原 `kg_edge_id`。其餘既有節點、標籤與相連關係逐項完整比對未變，沒有刪除資料。

## 分工涵蓋

| 工作包 | 原主題編號 | 已涵蓋內容 |
|---|---|---|
| B1 乾燥與保濕 | 4、17、26 | 乾燥、脫屑、搔癢、保濕與屏障需求；甘油、玻尿酸、神經醯胺、礦脂、Dimethicone；補水、柔潤、鎖水的區別與使用限制。 |
| B2 酒糟與泛紅 | 5、11 | 泛紅、灼熱、微血管、痘痘樣表現；日曬、熱、飲酒、辛辣、壓力、冷風的個人差異；保濕、溫和清潔、誘因紀錄及眼部就醫提醒。 |
| B3 接觸刺激與過敏 | 6、7、21、28 | 刺激性與過敏性接觸皮膚炎獨立中心、敏感肌描述、症狀、原因辨識與貼膚測試；香精／防腐接觸情境、正式成分名與配方用途。 |
| B4 其他皮膚炎 | 8、9、10 | 異位性、脂漏性、口周皮膚炎各自獨立；共用症狀、個人誘因、照護方向、維持計畫及用藥／原因不確定性提醒。 |
| B5 清潔與使用情境 | 18、22、23 | 溫和清潔、睡前卸妝、產品使用後不適、接觸時間紀錄、局部試用、逐一引入產品、一般步驟與多產品疊擦的刺激提醒。 |

「涵蓋」指上述分工已具可連接的基礎衛教資料，不代表所有疾病、成分、過敏原或個人治療情境都已收錄。

## 證據與語意邊界

- 每個新／更新項目保存來源 ID、網址與標題；每條關係另有來源定位、簡述與適用限制。完整來源登錄在各批 `sources`，網址亦保存於 Aura 項目的 `evidence_urls`。
- 新／更新資料為 `verified`／`published`，關係為 `evidence_status=verified`、`user_visible=true`。這是來源核對後的一般衛教發布狀態，不是個別診斷或醫師簽核。
- `reviewed_by` 使用 `source-check-…-20261202` 複核批次代號，不冒用人的姓名；`review_scope=general-education`、`clinical_approval=false`。
- 敏感肌作為自述膚況入口；刺激不等於過敏。居家產品試用不能取代醫療貼膚測試。香精和防腐成分不因列為可能過敏原就一律判為有害。
- 配方防腐是保護產品免受微生物污染，不是治療皮膚感染。對礦脂等封閉型成分的提醒不表示單一成分必然致痘。
- 一般保養順序以個別產品標示與醫囑為優先；沒有建立缺乏證據的「所有酸類／維 A 成分不可搭配」規則。

主要來源為 AAD、FDA、NHS 與 DermNet 的原始衛教頁，2026-12-02 逐頁核對。代表性來源：

- [AAD 酒糟照護](https://www.aad.org/public/diseases/rosacea/triggers/tips)、[酒糟誘因](https://www.aad.org/public/diseases/rosacea/triggers/find)。
- [AAD 接觸皮膚炎原因](https://www.aad.org/public/diseases/eczema/types/contact-dermatitis/causes)、[診斷與治療](https://www.aad.org/public/diseases/eczema/types/contact-dermatitis/treatment)。
- [FDA 化粧品過敏原](https://www.fda.gov/cosmetics/cosmetic-ingredients/allergens-cosmetics)、[香精資訊](https://www.fda.gov/cosmetics/cosmetic-ingredients/fragrances-cosmetics)。
- [AAD 產品試用](https://www.aad.org/public/everyday-care/skin-care-secrets/prevent-skin-problems/test-skin-care-products)、[使用順序](https://www.aad.org/public/everyday-care/skin-care-basics/care/apply-skin-care-certain-order)。
- [DermNet 敏感肌](https://dermnetnz.org/topics/sensitive-skin)、[保濕作用與限制](https://dermnetnz.org/topics/emollients-and-moisturisers)。
- [NHS 酒糟眼部警訊](https://www.nhs.uk/conditions/rosacea/)。

## 保留的邊界與後續事項

1. A 負責的 `need_uv_protection` 仍維持原待審狀態；既有「酒糟→防曬」關係沒有在這次 B 更新中升級，也沒有新增第二個防曬節點。這是跨組共用資料待審，不影響本次其他 B 資料的入庫。
2. 舊候選「脂漏→舒緩」未因這次擴充而自動批准。使用已核實的清潔、誘因紀錄及維持照護方向，不補造無來源的成分療效。
3. 香精與防腐成分是正式名稱的示例資料，不是完整過敏原名錄；FDA 的美國標示說明不當作臺灣法規結論。
4. 未添加處方藥劑量、停藥指令、臨床診斷、所有成分的完整搭配矩陣。
5. 本次已驗收 Aura 實際資料；未另行驗收網站畫面、快取或模型回答，也沒有發送 GPU／模型請求、重啟服務或推送 GitHub。

## 可追溯檔案

所有交付位於 `cosmetic-agent/data/knowledge_graph/releases/topic-b-20261202/`：

| 批次前綴 | 檔案 |
|---|---|
| `B2-rosacea` | `.content.json`、`.patch.json`、`.receipt.json` |
| `B3-contact-sensitive` | `.content.json`、`.patch.json`、`.receipt.json` |
| `B5-product-routine` | `.content.json`、`.patch.json`、`.receipt.json` |
| `B1-B4-supplement` | `.content.json`、`.patch.json`、`.receipt.json` |

- [本次完整收據與離線核對摘要](../../data/knowledge_graph/releases/topic-b-20261202/B-all-completion.receipt.json)
- [Aura 唯讀驗收與圖形查詢](../../data/knowledge_graph/releases/topic-b-20261202/B-all-completion.verify.cypher)
- [先前 B1 入庫紀錄](TOPIC_B_B1_B4_RELEASE_2026-12-02.md)
- [先前 B4 入庫紀錄](TOPIC_B_B4_RELEASE_2026-12-02.md)

每批使用 canonical writer 的格式驗證與屬性序列化，另執行端點型別／方向檢查。離線模擬通過正常前後比對、非預期修改拒絕及重複套用拒絕。實際寫入為單一明確交易，禁用自動寫入重試；寫入前整份基線雜湊須匹配，交易內核對所有允許變更，提交後再次讀取核對。四批前後雜湊連續相接。

修改前後快照、交易內結果與收據位於本機 `ops/archive/<批次>-aura-<時間>/`，目錄 0700、檔案 0600；完整路徑見各 receipt。快照只包含 BlinkKGv1 節點與相連關係，不包含 `.env` 或登入憑證。回復需先比對現況仍與該批 after 相符，才可針對記錄的新增與更新項目逆向處理；不可直接重跑舊 patch 或整庫覆蓋。

## 後續擴充

[B3 成分擴充](TOPIC_B_INGREDIENT_EXPANSION_2026-12-02.md)另新增 17 種成分、3 個提醒及 55 條關係，已完成 Aura 回讀；不包含在本紀錄原有四批統計內。
