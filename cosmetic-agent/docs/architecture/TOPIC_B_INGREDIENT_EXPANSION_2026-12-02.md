# B3 成分擴充入庫紀錄

2026-12-02（Asia/Taipei）。已提交至 Aura Instance01（`d0b78ab0`）的 `neo4j` 資料庫，並完成提交後回讀驗證。

## 結果

新增 17 個 Ingredient、3 個 SafetyWarning，共 20 個節點及 55 條關係。未更新或刪除既有資料，既有 BlinkKGv1 節點、標籤、屬性及相連關係均逐項比對未變。寫入後命名空間共 169 個節點、285 條相連關係（含原有 A 區及來源資料）。

依使用者要求，顯示名稱盡量簡短，不在名稱旁加用途說明；正式名稱保留於 `formal_name`、`inci_name` 及別名。沒有可靠常見中文名稱的四種成分保留精確英文名稱，避免混淆不同成分。

| 顯示名稱 | INCI 名稱 |
|---|---|
| 檸檬醛 | `Citral` |
| 香茅醇 | `Citronellol` |
| 香葉醇 | `Geraniol` |
| 丁香酚 | `Eugenol` |
| 香豆素 | `Coumarin` |
| 苯甲醇 | `Benzyl alcohol` |
| 苯甲酸苄酯 | `Benzyl benzoate` |
| 水楊酸苄酯 | `Benzyl salicylate` |
| DMDM hydantoin | `DMDM hydantoin` |
| Diazolidinyl urea | `Diazolidinyl urea` |
| Imidazolidinyl urea | `Imidazolidinyl urea` |
| Bronopol | `Bronopol` |
| Paraben 甲酯 | `Methylparaben` |
| Paraben 乙酯 | `Ethylparaben` |
| Paraben 丙酯 | `Propylparaben` |
| Paraben 丁酯 | `Butylparaben` |
| 苯氧乙醇 | `Phenoxyethanol` |

## 關係與來源範圍

55 條關係連接成分用途、成分標示查核及個別過敏／評估範圍提醒。共用既有 `function_fragrance`、`function_preservation`、`warning_allergen_individual`、`care_ingredient_label_review`，沒有重建共用節點。

來源核對屬一般衛教，`review_scope=general-education`、`clinical_approval=false`；`reviewed_by` 為來源核對批次代號 `source-check-b3-ingredients-expansion-20261202`，不代表醫師簽核。未將可能過敏原一律標成有害，也未新增治療劑量或臺灣法規結論。歷史 NIPH／SCCS 資料僅用於成分身分、用途及有條件評估的說明，不當成現行法規。

- [DermNet — Formaldehyde contact allergy](https://dermnetnz.org/topics/formaldehyde-allergy)
- [DermNet — Contact allergy to parabens](https://dermnetnz.org/topics/allergy-to-parabens)
- [FDA — Allergens in cosmetics](https://www.fda.gov/cosmetics/cosmetic-ingredients/allergens-cosmetics)
- [FDA — Fragrances in cosmetics](https://www.fda.gov/cosmetics/cosmetic-ingredients/fragrances-cosmetics)
- [FDA — Parabens in cosmetics: preservative purpose](https://www.fda.gov/cosmetics/cosmetic-ingredients/parabens-cosmetics)
- [Norwegian Institute of Public Health — Preservatives: undesirable effects (2016)](https://www.fhi.no/en/eh/cosmetic-allergy/preservatives---undesirable-effects/)
- [SCCS/1575/16 — Phenoxyethanol final opinion (2016)](https://health.ec.europa.eu/publications/phenoxyethanol_en)

## 驗證與追溯

- 本機驗證 schema、來源引用、唯一 ID／名稱、關係端點與方向，以及修訂後名稱欄位。
- 寫入前比對整份圖譜基線與候選內容；單一交易、停用自動寫入重試。
- 交易內檢查新增資料與既有資料不變；提交後另開交易回讀逐項核對。
- [資料內容](../../data/knowledge_graph/releases/topic-b-20261202/B3-ingredients-expansion.content.json)
- [核對後 patch](../../data/knowledge_graph/releases/topic-b-20261202/B3-ingredients-expansion.patch.json)
- [實際寫入收據](../../data/knowledge_graph/releases/topic-b-20261202/B3-ingredients-expansion.receipt.json)
- [Aura 唯讀查詢](../../data/knowledge_graph/releases/topic-b-20261202/B3-ingredients-expansion.verify.cypher)

前後快照及交易結果位置見收據 `archive_directory`；回復前須先核對現況，不能直接整庫覆蓋。沒有 GPU／模型請求、服務重啟或 GitHub 推送。網站畫面及快取尚未驗收。
