# B4 皮膚炎補充批次：已寫入 Aura

2026-12-02 19:55（Asia/Taipei），使用者要求「去補下一個」，接續 B1 補入 B4 一般衛教資料。目標是既有 Aura Instance01（`d0b78ab0`）的 `neo4j` 資料庫、`BlinkKGv1` 命名空間。

## 結果與範圍

- 新增 5 個節點：異位性皮膚炎、口周皮膚炎，以及「皮疹需專業評估」「口周皮疹處方外用類固醇需醫師確認」「脂漏控制後維持計畫」三個提醒。
- 新增 15 條關係：異位性皮膚炎 5 條、口周皮膚炎 7 條、脂漏性皮膚炎 3 條。使用 HAS_SYMPTOM、RELEVANT_TO_CARE、REQUIRES_CAUTION。
- 8 個既有節點只讀引用：脂漏性皮膚炎、搔癢、可見脫屑、灼熱／刺痛、痘痘樣外觀、保濕、屏障照護、溫和無香精清潔。
- 全部新資料標記 verified/published；關係附證據、定位、限制及 user_visible=true。`reviewed_by=source-check-b4-20261202` 是複核批次代號，`clinical_approval=false`，不是醫療人員簽核。
- 全部既有 BlinkKGv1 節點與其相連關係前後完整比對未變；A 區、B1、原 B4 三條關係均未覆寫。
- 保留三個獨立疾病中心，不以共用症狀合併疾病或反推診斷。不把「灼熱」來源擴大為所有人都有刺痛，也不以痘痘樣外觀推斷一定有膿疱。

## 來源

2026-12-02 逐頁核實以下 AAD 頁面，採摘要而非大量逐字引用，定位與適用限制保存在各條關係：

- [異位性皮膚炎症狀](https://www.aad.org/public/diseases/eczema/types/atopic-dermatitis/symptoms)：搔癢、乾燥鱗屑；外觀隨年齡與膚色不同。
- [異位性皮膚炎照護](https://www.aad.org/public/diseases/eczema/types/atopic-dermatitis/atopic-dermatitis-coping)：保濕與屏障照護方向。
- [異位性皮膚炎診斷與治療](https://www.aad.org/public/diseases/eczema/types/atopic-dermatitis/treatment)：病史、皮膚檢查及個別照護。
- [口周皮膚炎](https://www.aad.org/public/diseases/a-z/perioral-dermatitis)：痘痘樣外觀、搔癢、灼熱、脫屑，溫和無香精清潔及處方外用類固醇調整前先詢問開藥醫師。
- [脂漏性皮膚炎症狀](https://www.aad.org/public/diseases/a-z/seborrheic-dermatitis-symptoms)：灼熱相關表現。
- [脂漏性皮膚炎診斷與治療](https://www.aad.org/public/diseases/a-z/seborrheic-dermatitis-treatment)：專業評估及維持效果的個別計畫。

口周皮膚炎的處方類固醇提醒只適用該情境，不表示所有皮膚炎都禁用類固醇；沒有加入藥品選擇、劑量或自行停藥指令。

## 檔案與驗證

- [內容資料](../../data/knowledge_graph/releases/topic-b-20261202/B4-dermatitis.content.json)
- [正式 patch，含既有節點預期屬性](../../data/knowledge_graph/releases/topic-b-20261202/B4-dermatitis.patch.json)
- [提交與回讀收據](../../data/knowledge_graph/releases/topic-b-20261202/B4-dermatitis.receipt.json)
- [Aura 唯讀驗收與顯示指令](../../data/knowledge_graph/releases/topic-b-20261202/B4-dermatitis.verify.cypher)

沿用 apply_reviewed_knowledge_patch.py 的 validate、validate_reference_identity、node_properties、edge_properties。先完成離線節點／端點／來源／唯一三元組檢查，再讀取 Aura 全部 BlinkKGv1 節點及相連關係。套用前重查完整基線雜湊，單一交易新增 5 節點、15 關係；交易內驗證所有既有資料未變以及新增屬性與 patch 完全一致後提交，另開交易再次回讀核對。

修改前後資料與完整收據存於 `/Users/OWNER/Documents/ChatGPT/bli/ops/archive/b4-aura-20261202T115524Z/`；目錄 0700，檔案 0600，不包含憑證。

此紀錄代表本次基礎症狀／照護／提醒批次已入庫，不代表 B4 已涵蓋所有誘因、藥品或臨床情境。舊「脂漏→舒緩」等待審候選未因此解除待審狀態。沒有執行模型請求、驗證網站顯示或推送 GitHub。
