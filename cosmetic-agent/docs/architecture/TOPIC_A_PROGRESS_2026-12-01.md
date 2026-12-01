# A 圖資料補齊與分工進度

本批為待審核資料，不是正式圖譜匯入或 AI 品質驗收。A 區五個工作包已分配，這次先補直接有原文支持的關係。

本批新增 **6 個節點、14 條候選關係**；引用 8 個來源 ID，對應 6 個不同頁面。
原始主資料與 B 區節點不修改；共用節點透過 ID 引用。來源限制隨 scope_limits 保存到候選邊 attributes，不只寫在說明文件。

## 工作包

| 工作包 | 本批候選關係 | 狀態與剩餘工作 |
|---|---:|---|
| A1 痤瘡與出油 | 7 | 痤瘡與黑頭第一批；出油、毛孔外觀仍待來源與關係設計。 |
| A2 痘後變化與色素 | 6 | 痘印及凹凸痘疤第一批；廣泛色斑分類與更多成分證據仍待補。 |
| A3 日曬與老化 | 0 | 引用 A2 的防曬照護關係；未新增日曬因果、曬後或老化圖。 |
| A4 活性成分 | 1 | 水楊酸使用期間的保濕照護；不是水楊酸本身有保濕功效。其他活性成分待補。 |
| A5 藥品與身分查核 | 0 | 4 筆許可與 3 種成分已整理逐筆交接；許可現況尚未核實，沒有新增藥效或批准。 |

## 首批候選關係圖

本圖只畫本批新增關係；所有線都待審核。共用節點仍由原負責人維護。

```mermaid
flowchart LR
  n0["溫和清潔與不致粉刺保養"]
  n1["痘痘（尋常性痤瘡）"]
  n2["凹陷型痘疤"]
  n3["黑頭粉刺"]
  n4["痘痘後色素沉澱"]
  n5["凸起型痘疤"]
  n6["水楊酸"]
  n7["保濕"]
  n8["防曬"]
  n9["痘疤治療需依類型個別評估"]
  n10["平坦痘印與凹凸痘疤不同"]
  n11["毛孔開口可見深色小點"]
  n12["皮膚表面凹陷"]
  n13["疤痕組織凸起"]
  n14["毛囊被皮脂與老廢角質堵塞"]
  n15["持續或深層痘痘宜尋求評估"]
  n16["避免摳抓或擠壓"]
  n1 -->|"照護方向"| n0
  n1 -->|"使用／判讀注意"| n16
  n1 -->|"使用／判讀注意"| n15
  n1 -->|"形成機制"| n14
  n2 -->|"可能表現"| n12
  n2 -->|"治療評估提醒"| n9
  n3 -->|"使用／判讀注意"| n16
  n3 -->|"常見症狀"| n11
  n3 -->|"形成機制"| n14
  n4 -->|"照護方向"| n8
  n4 -->|"判讀注意"| n10
  n5 -->|"可能表現"| n13
  n5 -->|"治療評估提醒"| n9
  n6 -->|"照護方向"| n7
```

## 新增關係與證據

| 工作包 | 起點 | 關係 | 終點 | 來源 ID |
|---|---|---|---|---|
| A1 | 痘痘（尋常性痤瘡） | `RELEVANT_TO_CARE` | 溫和清潔與不致粉刺保養 | aad-acne-treatment, aad-acne-moisturizer-2026 |
| A1 | 痘痘（尋常性痤瘡） | `REQUIRES_CAUTION` | 避免摳抓或擠壓 | aad-acne-treatment |
| A1 | 痘痘（尋常性痤瘡） | `REQUIRES_CAUTION` | 持續或深層痘痘宜尋求評估 | aad-acne-types-2023, aad-acne-treatment |
| A1 | 痘痘（尋常性痤瘡） | `HAS_TRIGGER` | 毛囊被皮脂與老廢角質堵塞 | aad-acne-types-2023 |
| A2 | 凹陷型痘疤 | `HAS_SYMPTOM` | 皮膚表面凹陷 | aad-atrophic_acne_scars-2026 |
| A2 | 凹陷型痘疤 | `REQUIRES_CAUTION` | 痘疤治療需依類型個別評估 | aad-acne-scars-consultation-treatment |
| A1 | 黑頭粉刺 | `REQUIRES_CAUTION` | 避免摳抓或擠壓 | aad-acne-types-2023, aad-acne-treatment |
| A1 | 黑頭粉刺 | `HAS_SYMPTOM` | 毛孔開口可見深色小點 | aad-acne-types-2023 |
| A1 | 黑頭粉刺 | `HAS_TRIGGER` | 毛囊被皮脂與老廢角質堵塞 | aad-acne-types-2023 |
| A2 | 痘痘後色素沉澱 | `RELEVANT_TO_CARE` | 防曬 | aad-fade-dark-spots-2025 |
| A2 | 痘痘後色素沉澱 | `REQUIRES_CAUTION` | 平坦痘印與凹凸痘疤不同 | aad-post_acne_pigmentation-2026 |
| A2 | 凸起型痘疤 | `HAS_SYMPTOM` | 疤痕組織凸起 | aad-raised_acne_scars-2026 |
| A2 | 凸起型痘疤 | `REQUIRES_CAUTION` | 痘疤治療需依類型個別評估 | aad-acne-scars-consultation-treatment |
| A4 | 水楊酸 | `RELEVANT_TO_CARE` | 保濕 | aad-acne-moisturizer-2026 |

## 來源與範圍

- `aad-acne-moisturizer-2026`：[來源頁面](https://www.aad.org/public/diseases/acne/skin-care/moisturizer)，Moisturizer: Why you may need it if you have acne。
- `aad-acne-scars-consultation-treatment`：[來源頁面](https://www.aad.org/public/diseases/acne/derm-treat/scars/treatment)，Acne scars: Consultation and treatment。
- `aad-acne-treatment`：[來源頁面](https://www.aad.org/public/diseases/acne/skin-care/tips)，Acne: Tips for managing。
- `aad-acne-types-2023`：[來源頁面](https://www.aad.org/public/diseases/acne/diy/types-breakouts/)，How to treat different types of acne。
- `aad-atrophic_acne_scars-2026`：[來源頁面](https://www.aad.org/public/diseases/acne/derm-treat/scars/symptoms/)，Acne scars: Signs and symptoms。
- `aad-fade-dark-spots-2025`：[來源頁面](https://www.aad.org/public/everyday-care/skin-care-secrets/routine/fade-dark-spots)，How to fade dark spots in darker skin tones。
- `aad-post_acne_pigmentation-2026`：[來源頁面](https://www.aad.org/public/diseases/acne/derm-treat/scars/symptoms/)，Acne scars: Signs and symptoms。
- `aad-raised_acne_scars-2026`：[來源頁面](https://www.aad.org/public/diseases/acne/derm-treat/scars/symptoms/)，Acne scars: Signs and symptoms。

痘後色素防曬來源以中至較深膚色為主，並談到可見光；不把 UV 節點當成完整光防護，也未把防曬證據改造成日曬致病因果。痘印與凹凸痘疤保持區別。

## 交付與後續

- 分工契約：`data/knowledge_audits/topic_ownership_2026-12-01.json`，30 主題各分配一次，65 個既有節點各有一個維護者。
- 可審查候選：`data/knowledge_audits/topic_a_enrichment_candidate_2026-12-01.json`。
- Canonical JSON：`data/knowledge_graph/v2/candidates/kg-topic-a-enrichment-20261201.json`，nodes／edges／sources 與現有 schema 相容。
- A5 補件：`data/knowledge_audits/topic_a_drug_handoff_2026-12-01.json`。
- 整合檢查：`data/knowledge_audits/topic_a_integration_2026-12-01.json`。
- 重建入口：`python3 cosmetic-agent/scripts/build_topic_a_candidate.py --write`；只在來源或分工輸入變動時執行。

下一批先補 A1 剩餘照護缺口與 A4 成分證據，再擴 A3。未通過來源核實或審核的項目保留缺口，不直接併入主資料。GPU／模型請求及正式 DB 寫入均為 0。
