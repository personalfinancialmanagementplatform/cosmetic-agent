# 知識圖譜資料、展開與解析：2026-11-30 執行紀錄

本文件保留 11 月 30 日的稽核與驗證紀錄。分類篩選、節點展開、模型請求限制與示範模式已於後續修改；目前狀態及操作方式見 [12 月 1 日示範交付與驗收紀錄](KNOWLEDGE_DEMO_READINESS_2026-12-01.md)。下文「介面能力」描述為當時發現的問題，不代表仍未處理。

## 資料現在在哪裡

**資料在本機，也已包含在核對過的 GitHub main 版本。** `git ls-tree HEAD` 與 `git ls-tree origin/main` 的快照及閉鎖性粉刺 patch blob 完全一致。可以直接查看 [GitHub 圖譜快照](https://github.com/personalfinancialmanagementplatform/cosmetic-agent/blob/03f45713c1259005746474fb4b86eef196e2ca39/cosmetic-agent/data/knowledge_graph/v1/knowledge_map.json)；不是因為找不到資料而停工。下面區分的是這份快照與正式站即時資料庫。

| 位置 | 內容與用途 | 本輪可確認的程度 |
|---|---|---|
| 正式程式預設的 Neo4j / `BlinkKGv1` 命名空間 | 知識地圖的已審核雲端圖譜；`KnowledgeExplorerService` 預設 `neo4j-reviewed`，不以本機 JSON 偷補正式查詢 | 已確認程式路徑，未確認目前部署使用哪個 instance/database 或實際筆數 |
| `cosmetic-agent/data/knowledge_graph/v1/knowledge_map.json` | Git 中的唯讀快照，65 節點、67 關係、10 類型；JSON 模式可透過 `KNOWLEDGE_MAP_JSON_PATH` 指定 | 可完整離線盤點。不是正式即時資料；metadata 的 60/61 已過時，尚未覆蓋原檔 |
| `cosmetic-agent/data/knowledge_patches/closed_comedones_v1.json` | 原先整理的閉鎖性粉刺來源、節點與關係 patch | 檔案存在不代表已寫入正式庫；舊檔缺本輪要求的人工審核者／頂層批准紀錄，不自動補造 |
| `cosmetic-agent/data/knowledge_audits/` | 本輪基線、中心展開盤點、來源複核、候選資料 | 稽核／待審核產物，不被正式程式讀作知識來源 |

原工作區為 `/Users/qiao/cosmetic-agent`，本輪修改保留在 `/Users/qiao/cosmetic-agent-release-audit`，兩者都含版本控制中的快照。兩個工作區的 **canonical `cosmetic-agent/.env` 都不存在**，目前程序也沒有 `NEO4J_*`／`KNOWLEDGE_*` 設定。

原工作區根目錄的舊 `.env` 有一個 `neo4j+s` Aura endpoint；這只能證明舊設定指向雲端，不能證明是目前正式站。依專案設定規則，本輪沒有用它連線、搬移憑證或改寫正式資料。未把帳密或完整 endpoint 放進報告。

因此，「固定正式資料版本」目前完成的是 [Git 快照的 checksum 基線](../../data/knowledge_audits/baseline_2026-11-30.json)；正式庫版本仍待部署位置確認。基線分開保存原始檔案 SHA256 與 canonical JSON SHA256，後者供 patch preview 使用，兩者不能混用。正式匯出需限制在公開 `BlinkKGv1`，排除會員、照片、個人紀錄及對話節點，不啟動 embedding 或解說模型。

## 中心點與周圍關係的設計

這是「有直接證據時允許出現的關係」，不是要求每個中心都塞滿所有類型。沒有資料要表達未知；同一症狀可能連多個膚況，關係不等於診斷、適用性或購買推薦。

| 中心類型 | 優先顯示的周圍節點 | 語意邊界 |
|---|---|---|
| 膚況 `SkinConcern` | 可能症狀、誘因、照護需求、功能方向、提醒；有證據的相關膚況 | 適用條件不同時不混為同一疾病；有作用方向不等於可以直接開藥 |
| 症狀 `Symptom` | 由 `HAS_SYMPTOM` 反向連回可能相關膚況；已記錄的判讀提醒 | 「泛紅→酒糟」只能讀成可能相關，不能顯示「確診酒糟」 |
| 誘因 `Trigger` | 由 `HAS_TRIGGER` 反向連回已記錄的膚況 | 某人的誘因不代表所有人都有相同反應 |
| 照護需求 `CareNeed` | 相關膚況、支援成分、作用功能與提醒 | 成分支援保濕不等於治療造成乾燥的疾病 |
| 功能 `Function` | 具有此作用的成分／藥物，以及需要此功能的需求／膚況 | 共用功能是二跳路徑，不能自動生成「成分治療膚況」的直連 |
| 成分 `Ingredient` | 作用、支援需求、使用注意；有直接證據才連相關膚況 | 保養成分、藥用有效成分與實際商品配方分開 |
| 藥用成分 `DrugActiveIngredient` | 已核實藥品、核准用途、藥物類別、別名與提醒 | 不因同屬維 A 類就把口服、外用、濃度與風險互換 |
| 藥品 `DrugProduct` | 名稱歧義、有效成分、許可資料／核准適應症／製造商 | 舊許可或相似品名不能證明現行販售與適用性；TFDA 資訊另核對 |
| 別名 `AliasTerm` | 同義詞或多個候選實體 | `MAY_REFER_TO` 是待釐清候選，不能任選第一筆當唯一答案 |
| 提醒 `SafetyWarning` | 反向顯示這項提醒適用的已記錄實體 | 缺提醒不代表安全；不能將提醒節點當功效節點 |

「第一圈」應呈現中心的直接關係；「第二圈」保留原有路徑與方向。只允許資料中的節點／邊，模型無權補畫邊。中心類型的 profile、雲端審核白名單、query pipeline、前端可見數量是四層不同限制，盤點會分別列出，不能混稱成資料缺失。

## 已查證的缺口與第一批資料

1. **程式遮蔽**：原 profile 會漏掉膚況的功能、成分的注意事項、藥品的別名；節點上限邊界也會產生缺端點的邊。這些優先修程式。
2. **schema 不一致**：對快照套用雲端政策時，會額外排除 16 條 pipeline 原本可見的邊（13 條 `RELATED_CONCERN`、3 條 `SUITABLE_FOR_CONCERN`），使 13 個膚況中心只剩中心點。另有 `MAY_CAUSE`／`SUPPORT_WITH` 連 pipeline 也不支援。這是離線投影結果，非對正式庫的實測；先保留差異與必要的語意遷移審查，不全面放寬。
3. **資料缺口**：脂漏性皮膚炎目前只有照護方向連結，缺少已能從來源核對的症狀邊；乾燥脫皮也可建立症狀層，讓共同症狀能呈現多個候選。
4. **證據精度**：症狀頁不自動支持特定照護建議；描述 retinoid 類別或 tretinoin 的段落不能不加審查地套成 retinol 的特定作用。
5. **介面能力**：目前分類按鈕切換範例與提示，不是伺服器類型篩選；畫布預設僅顯示桌面 8／手機 5 個節點，點擊是解說而非重新以該節點展開。不能把這些現況說成已驗證完整多層探索。這一輪不增加未經驗收的新功能。

第一批候選為 **2 個症狀節點、4 條 HAS_SYMPTOM 關係**：乾燥脫皮與脂漏性皮膚炎各自連到可見脫屑、搔癢。已有明確來源定位，仍保留 `needs-review`，沒有偽造人工批准或匯入正式庫。公開說明直接支持這些可能表現：[AAD 乾燥照護](https://www.aad.org/public/everyday-care/skin-care-basics/dry/dermatologists-tips-relieve-dry-skin)、[AAD 脂漏症狀](https://www.aad.org/public/diseases/a-z/seborrheic-dermatitis-symptoms)。

候選別名不直接搶走現有「脫屑→乾燥脫皮」的解析；該歧義要在 live baseline 上審查。詳見 [候選資料](../../data/knowledge_audits/symptom_enrichment_candidate_2026-11-30.json) 與 [8 個來源的逐項複核](../../data/knowledge_audits/source_review_2026-11-30.json)。來源複核不是全部 67 條邊都已重新驗證，也不是醫療專業簽核。

已建立 [25 項機器可讀待辦](../../data/knowledge_audits/knowledge_gap_backlog_2026-11-30.json)：18 條政策不一致邊逐筆列出 ID、兩端、關係與驗收條件，另有來源精度、資料候選、metadata、正式版本、真模型品質及介面能力待辦。完整 [中心與關聯矩陣](../../data/knowledge_audits/knowledge_neighborhood.json) 可用 `python cosmetic-agent/scripts/audit_knowledge_neighborhood.py` 在相關程式／資料變動後重新產生；不連 DB 或模型。

## 分層驗收與持續驗證方式

本輪新增 **89 項隔離測試通過**：中心／鄰居 29、前端真實純函式 15、解析／解說／路由 35、小批 patch 與回復 10。另以隔離 harness 執行 7 項受影響的既有 provider 測試通過。修正途中僅重驗失敗或受修改影響的項目；不是反覆跑全套。所有測試使用 fake dependencies／socket 封鎖或純函式抽取，不啟動應用、DB 或模型。

直接 `/api/knowledge/explain` 也已套用公開證據篩選與中心 view profile，prompt、cache 與引用取同一份投影；沒有合格邊時回 `no_reviewed_relations`，不呼叫模型、不以未審核描述充當解說。JSON 全圖可能保留更多邊，並不代表那些邊可用於公開解說。合法引用 ID 不等於逐句醫療語意已驗證，回應 metadata 已明確區分。

- **資料層**：固定 checksum、ID、節點類型、端點、方向、來源定位與審核狀態；每次資料改動只測受影響中心與相鄰節點。
- **展開層**：以現有 10 類型逐個中心驗證直接鄰居、反向標籤、二跳路徑、各層 policy、限量邊界；不可出現端點遺失或模型新增關係。
- **解析層**：真實 parser 配 mock 模型輸出，測有效／無效 JSON、錯型別、歧義、比較語意、未知類別、虛構 node／edge ID、空回覆及明確錯誤。
- **解說層**：檢查引用與 context 中實體是否一致；ID 合法只能證明引用範圍，不能證明每句話都由來源支持。實際模型的正確率與語意支持率仍需另做受限驗證。
- **變更與回復層**：批准 patch 才可預覽；核對 baseline、before-image、重複套用與回復。DB writer 在單一 transaction 內完成，失敗不允許留下半批；離線演練不冒充真實 DB rollback 已驗收。
- **資源限制**：只有資料／程式改變或檢查失敗才重跑相應檢查；不設定無限測試循環。模型工作與 CPU mock 分開，禁止併發、多次載入與自動重試。

真實模型尚未呼叫：需先取得正式服務位置、部署版本、provider/model、既有工作狀態。第一筆僅選一個解析案例、一筆請求、併發 1、無自動重試、有總期限；圖譜查詢可能同時觸發 interpreter、embedding、reranker、explainer，不能拿「一個 HTTP query」冒充「一次模型請求」。逾時後停止，未確認上游結束前不補送。完成這一筆後才依既定上限決定後續，不直接跑整套題庫。

目前未做正式 DB 讀寫、真實模型推論、服務啟停、push 或部署。正式 baseline 與真實模型驗收尚未完成。

## 小批資料的實際操作入口

僅在資料與來源已完成審核後，建立包含 `review_status=approved`、`reviewed_by`、`reviewed_at` 的正式 patch；候選檔目前故意不符合匯入契約。以下預覽只操作記憶體並建立新的 review bundle，不寫入原快照或 DB：

```bash
python cosmetic-agent/scripts/preview_reviewed_knowledge_patch.py BASELINE --hash-only
python cosmetic-agent/scripts/preview_reviewed_knowledge_patch.py BASELINE APPROVED_PATCH --baseline-sha256 HASH --output NEW_REVIEW_BUNDLE.json
```

`HASH` 使用第一步的 canonical JSON hash。工具會驗證 apply、同批重送不變、rollback 回到完整 before-image；如果 baseline 已漂移或有人改過 bundle，會拒絕繼續。現有 DB writer 仍拒絕覆寫其他 patch 擁有的節點，所以候選中涉及既有中心的增補還需要正式版本對照與專用 migration review，不能把離線預覽當作可直接在線上執行的遷移。

CI 已接上這批純 mock 檢查；本輪未推送，因此尚未跑 CI／完整 build。檢查入口與最新結果分別保存在測試檔及本文件，後續有相關變更才執行受影響項目。
