# B1／B4 圖譜正式批次準備紀錄

## 最新狀態：B1 補齊批次已寫入 Aura

2026-12-02 19:41（Asia/Taipei）：依使用者「去幫我用」的授權，直接連接既有 Aura Instance01（`d0b78ab0`）的 `neo4j` 資料庫執行 B1 補齊。先以 EXPLAIN 驗證語法，再於單一交易保存修改前的 `BlinkKGv1` 節點及所有相連關係、檢查目標唯一性、寫入、驗證修改範圍後提交，最後另開交易完整回讀。

- 新增 1 個節點：`care_skin_barrier_support`。
- 新增 4 條關係：乾燥脫皮→保濕、乾燥脫皮→溫和無香精清潔、乾燥脫皮→屏障照護、神經醯胺→屏障照護。
- 本批共 9 個節點、10 條關係完成說明、來源與狀態整理，`review_status=verified`、`publication_status=published`；關係另有 `evidence_status=verified`、`user_visible=true`。
- 關係依起點／型別／終點重用，保留原有 `kg_edge_id`。`function_emollient` 改為「柔潤」，避免和封閉鎖水混為同義。
- `reviewed_by=source-check-20261202` 是來源複核批次代號；範圍為 `general-education`，`clinical_approval=false`，不是醫療人員簽核。
- 已核對 AAD 乾燥照護、保濕產品、乾燥治療、面膜成分資料；此次核實的網址與定位寫入 `evidence_urls`、`evidence_titles`、`source_locator`，原來源 ID 保留並增補。
- 回讀得到 `nodes_ok=true`、`relationships_ok=true`。其他 `BlinkKGv1` 節點與相連關係完整前後比對未變，沒有刪除任何資料。
- 尚未驗證網站顯示，沒有執行 GPU／模型請求，也沒有推送 GitHub。

執行檔：[`B1-completion.aura.cypher`](../../data/knowledge_graph/releases/topic-b-20261202/B1-completion.aura.cypher)。驗收檔：[`B1-completion.verify.cypher`](../../data/knowledge_graph/releases/topic-b-20261202/B1-completion.verify.cypher)。摘要收據：[`B1-completion.receipt.json`](../../data/knowledge_graph/releases/topic-b-20261202/B1-completion.receipt.json)。原候選檔保留原始待審狀態作歷史記錄；上述執行檔與收據代表本次實際發布內容。

完整修改前後資料及收據保存在本機 `/Users/OWNER/Documents/ChatGPT/bli/ops/archive/b1-aura-20261202T114104Z/`（目錄 0700，檔案 0600），不包含登入憑證。

## 初次 B1／B4 五條關係準備紀錄（歷史）

2026-12-02：使用者確認將複核後的 B1／B4 五條候選關係整理成正式資料。這次已建立已審核 patch 與回復紀錄，並完成離線驗證；**尚未連接 Aura、匯入資料庫或驗證正式網站**。審查欄位只記錄 `user-confirmed`，不寫入 Codex 或 AI 身分。

目標沿用 [A 區正式匯入](TOPIC_A_PRODUCTION_RELEASE_2026-12-01.md)所記錄的 Aura Instance01，資料庫 `neo4j`，命名空間 `BlinkKGv1`。A 區於 2026-12-01 回讀為 91 節點、115 關係；這是歷史基線，不能視為今天的即時庫狀態。

## 本批內容

| 類別 | ID／內容 | 數量 |
| --- | --- | ---: |
| B1 基線節點 | `concern_dry_flaky_skin`、`care_gentle_fragrance_free_cleansing` | 2 |
| B4 基線節點 | `concern_seborrheic_dermatitis` | 1 |
| B1 症狀節點 | `symptom_visible_flaking`、`symptom_skin_itching` | 2 |
| B1／B4 關係 | 乾燥脫皮與脂漏性皮膚炎各連可見脫屑、搔癢；脂漏性皮膚炎連溫和無香精清潔 | 5 |

三個舊節點在 2026-12-01 的 Aura 版本比較中列為缺少，A0～A5 沒有建立它們；因此本批把五個端點節點與五條關係放在同一個新建批次。正式匯入前仍須重新取得當前 Aura 的完整 `BlinkKGv1` 匯出，確認 ID、關係三元組和批次均未被其他人建立。任何衝突都停止，不覆寫既有資料。

五條關係只表達「可能表現」或「照護方向」。搔癢／脫屑不能反推疾病診斷；溫和無香精清潔的脂漏性皮膚炎關係限青少年與成人，不延伸至嬰兒，也不作治癒承諾。這是一般衛教來源審查，`clinical_approval=false`。

## 來源與檔案

- 乾燥與清潔：[AAD 乾燥肌照護](https://www.aad.org/public/everyday-care/skin-care-basics/dry/dermatologists-tips-relieve-dry-skin)。
- 脂漏性皮膚炎表現：[AAD 症狀頁](https://www.aad.org/public/diseases/a-z/seborrheic-dermatitis-symptoms)。
- 青少年與成人清潔照護：[AAD 自我照護頁](https://www.aad.org/public/diseases/a-z/seborrheic-dermatitis-self-care)。
- 固定批次及來源定位：[`B1-B4.patch.json`](../../data/knowledge_graph/releases/topic-b-20261202/B1-B4.patch.json)。
- 目標、雜湊與回復預期：[`B1-B4.recovery.json`](../../data/knowledge_graph/releases/topic-b-20261202/B1-B4.recovery.json)；檔案清單見 [`manifest.json`](../../data/knowledge_graph/releases/topic-b-20261202/manifest.json)。

原 `v1/knowledge_map.json` 與兩份 `v2/candidates/` 候選保持原樣，用於比對與回復。這次批准僅涵蓋上列五條關係；其他舊關係，尤其既有脂漏性皮膚炎 → 舒緩關係，仍按原審查狀態處理。

## 發布前後驗收

1. 確認 Aura Instance01 目標、目前完整匯出、已完成的快照及單一寫入者時段；再次比對 A 匯入成果，並檢查本批 5 個節點與 5 條關係尚不存在。
2. 以既有 `apply_reviewed_knowledge_patch.py` 預設離線模式和 `recover_reviewed_knowledge_patch.py check` 核對 patch／receipt。只有當前置條件與回復準備都成立，才執行實際匯入。
3. 匯入後完整回讀：檢查 5 個節點、5 條關係、來源、方向、公開讀取投影，以及匯入前所有節點／關係不變。然後才將 manifest 設為 `production_import_complete=true`，並記錄當次完整匯出雜湊與正式網站驗收。

離線驗證已得到 `node_count=5`、`edge_count=5`、`source_count=3`、`applied=false`，回復紀錄檢查為 `validated-offline`。本次資料庫寫入與模型請求均為 0。

## B1 後續補齊資料

同日另整理 [`B1-completion.candidate.json`](../../data/knowledge_graph/releases/topic-b-20261202/B1-completion.candidate.json)：沿用乾燥脫皮、溫和清潔、保濕需求、補水／柔潤功能與甘油／玻尿酸／神經醯胺的既有 ID；新增「皮膚屏障照護」候選節點，列出 10 條待核對關係。其中 8 條已見於本地 v2 正規化資料，另 2 條是乾燥脫皮→屏障照護、神經醯胺→屏障照護。所有關係均附 AAD 來源定位及限制。

這份資料只完成本地資料整理與格式、端點、來源檢查。使用者表示上一批 B1／B4 已在 Aura 執行成功，但本工作區尚無該次回讀；新候選尚未匯入 Aura，也沒有替既有 `needs-review` 節點變更審核狀態。正式匯入前應回讀所有端點的 ID、型別、狀態及 10 條關係是否已有其他寫入者建立，再按現況製作受保護的增量 patch。
