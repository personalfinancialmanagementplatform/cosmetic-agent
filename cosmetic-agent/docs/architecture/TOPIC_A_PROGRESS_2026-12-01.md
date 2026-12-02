# A 圖資料補齊與分工進度

本批為待審核資料，不是正式圖譜匯入或 AI 品質驗收。A 區五個工作包已分配，這次先補直接有原文支持的關係。

本批新增 **31 個節點、52 條候選關係**；引用 23 個來源 ID，對應 21 個不同頁面。
原始主資料與 B 區節點不修改；共用節點透過 ID 引用。來源限制隨 scope_limits 保存到候選邊 attributes，不只寫在說明文件。

## 工作包

| 工作包 | 本批候選關係 | 狀態與剩餘工作 |
|---|---:|---|
| A1 痤瘡與出油 | 23 | 已補痘痘表現、出油與毛孔外觀照護；毛孔改善療效及嚴重度分級仍留缺口。 |
| A2 痘後變化與色素 | 11 | 已補痘印、凹凸痘疤、肝斑外觀與光防護；其他色斑分類及治療證據仍待補。 |
| A3 日曬與老化 | 10 | 已補曬傷與老化外觀照護，另有直接成因段落支持過量日曬 UV 與曬傷；不把一般老化等同光老化。 |
| A4 活性成分 | 5 | 已補視黃醇適用性／孕期提醒與外用水楊酸接觸／使用範圍限制；更新功效疑義仍保留。 |
| A5 藥品與身分查核 | 3 | 已補外用 Tretinoin／Adapalene 個別使用注意；4 筆藥證已取得官方匯出快照，逐欄差異與更新提案另存，未批准正式匯入。 |

## 分主題候選關係圖

各圖只畫候選關係；所有線都待審核。共用節點以同一 ID 引用，仍由原負責人維護。

### A1 痤瘡與出油

```mermaid
flowchart LR
  n0["溫和清潔與不致粉刺保養"]
  n1["結節型痘痘"]
  n2["發炎性丘疹"]
  n3["膿疱型痘痘"]
  n4["痘痘（尋常性痤瘡）"]
  n5["囊腫型痘痘"]
  n6["肌膚出油與油光"]
  n7["黑頭粉刺"]
  n8["嚴重痘痘"]
  n9["臉部毛孔明顯"]
  n10["保濕"]
  n11["防曬"]
  n12["毛孔開口可見深色小點"]
  n13["深層痘痘壓痛或疼痛"]
  n14["紅色偏硬的小凸起"]
  n15["皮膚表面油亮"]
  n16["痘痘中央可見黃白色膿頭"]
  n17["毛囊被皮脂與老廢角質堵塞"]
  n18["持續或深層痘痘宜尋求評估"]
  n19["避免摳抓或擠壓"]
  n20["毛孔照護去角質前先評估適用性"]
  n4 -->|"照護方向"| n0
  n4 -->|"使用／判讀注意"| n19
  n4 -->|"使用／判讀注意"| n18
  n4 -->|"形成機制"| n17
  n5 -->|"常見表現"| n13
  n5 -->|"判讀／照護提醒"| n18
  n1 -->|"常見表現"| n13
  n1 -->|"判讀／照護提醒"| n18
  n6 -->|"照護方向"| n0
  n6 -->|"照護方向"| n10
  n6 -->|"常見表現"| n15
  n6 -->|"照護方向"| n11
  n7 -->|"使用／判讀注意"| n19
  n7 -->|"常見症狀"| n12
  n7 -->|"形成機制"| n17
  n2 -->|"常見表現"| n14
  n3 -->|"判讀／照護提醒"| n19
  n3 -->|"常見表現"| n16
  n8 -->|"專業評估提醒"| n18
  n9 -->|"去角質適用性提醒"| n20
  n9 -->|"照護方向"| n0
  n9 -->|"避免摳抓擠壓"| n19
  n9 -->|"照護方向"| n11
```

### A2 痘後變化與色素

```mermaid
flowchart LR
  n0["肝斑照護需考慮日光可見光防護"]
  n1["凹陷型痘疤"]
  n2["肝斑"]
  n3["痘痘後色素沉澱"]
  n4["凸起型痘疤"]
  n5["防曬"]
  n6["痘疤治療需依類型個別評估"]
  n7["平坦痘印與凹凸痘疤不同"]
  n8["皮膚表面凹陷"]
  n9["痘痘消退處的平坦色素印記"]
  n10["比原膚色深的斑片或斑點"]
  n11["疤痕組織凸起"]
  n12["色斑外觀相似，需評估辨別"]
  n1 -->|"可能表現"| n8
  n1 -->|"治療評估提醒"| n6
  n2 -->|"判讀提醒"| n12
  n2 -->|"可能表現"| n10
  n2 -->|"照護方向"| n5
  n2 -->|"日光可見光防護"| n0
  n3 -->|"可能表現"| n9
  n3 -->|"照護方向"| n5
  n3 -->|"判讀注意"| n7
  n4 -->|"可能表現"| n11
  n4 -->|"治療評估提醒"| n6
```

### A3 日曬與老化

```mermaid
flowchart LR
  n0["曬傷後溫和降溫"]
  n1["肌膚老化表現"]
  n2["曬傷"]
  n3["保濕"]
  n4["防曬"]
  n5["灼熱或刺痛"]
  n6["肌膚可見細紋與皺紋"]
  n7["日曬"]
  n8["曬傷水泡勿自行挑破"]
  n9["曬傷惡化或伴全身不適宜就醫"]
  n1 -->|"照護方向"| n3
  n1 -->|"照護方向"| n4
  n1 -->|"可能表現"| n6
  n2 -->|"照護方向"| n0
  n2 -->|"照護方向"| n3
  n2 -->|"照護方向"| n4
  n2 -->|"注意事項"| n8
  n2 -->|"注意事項"| n9
  n2 -->|"過量日曬紫外線暴露"| n7
  n2 -->|"可能表現"| n5
```

### A4 活性成分

```mermaid
flowchart LR
  n0["使用視黃醇前評估適用性"]
  n1["視黃醇"]
  n2["水楊酸"]
  n3["保濕"]
  n4["懷孕期間避免含視黃醇產品"]
  n5["外用水楊酸避免接觸眼鼻口"]
  n6["水楊酸大面積使用或覆蓋需醫師指示"]
  n1 -->|"使用前適用性評估"| n0
  n1 -->|"孕期避用提醒"| n4
  n2 -->|"照護方向"| n3
  n2 -->|"避免眼鼻口接觸"| n5
  n2 -->|"使用範圍與覆蓋限制"| n6
```

### A5 藥品與身分查核

```mermaid
flowchart LR
  n0["阿達帕林（Adapalene）"]
  n1["外用 A 酸（Tretinoin）"]
  n2["外用 Adapalene 避免用於曬傷、破損或濕疹部位"]
  n3["外用 Tretinoin 避免用於曬傷或濕疹部位"]
  n4["外用 Tretinoin 合併其他外用藥前先諮詢"]
  n0 -->|"外用部位限制"| n2
  n1 -->|"外用部位限制"| n3
  n1 -->|"合併外用藥前諮詢"| n4
```

## 新增關係與證據

| 工作包 | 起點 | 關係 | 終點 | 來源 ID |
|---|---|---|---|---|
| A1 | 痘痘（尋常性痤瘡） | `RELEVANT_TO_CARE` | 溫和清潔與不致粉刺保養 | aad-acne-treatment, aad-acne-moisturizer-2026 |
| A1 | 痘痘（尋常性痤瘡） | `REQUIRES_CAUTION` | 避免摳抓或擠壓 | aad-acne-treatment |
| A1 | 痘痘（尋常性痤瘡） | `REQUIRES_CAUTION` | 持續或深層痘痘宜尋求評估 | aad-acne-types-2023, aad-acne-treatment |
| A1 | 痘痘（尋常性痤瘡） | `HAS_TRIGGER` | 毛囊被皮脂與老廢角質堵塞 | aad-acne-types-2023 |
| A5 | 阿達帕林（Adapalene） | `REQUIRES_CAUTION` | 外用 Adapalene 避免用於曬傷、破損或濕疹部位 | medlineplus-adapalene |
| A3 | 肌膚老化表現 | `RELEVANT_TO_CARE` | 保濕 | aad-premature-skin-aging-prevention-2026 |
| A3 | 肌膚老化表現 | `RELEVANT_TO_CARE` | 防曬 | aad-premature-skin-aging-prevention-2026 |
| A3 | 肌膚老化表現 | `HAS_SYMPTOM` | 肌膚可見細紋與皺紋 | aad-premature-skin-aging-prevention-2026 |
| A2 | 凹陷型痘疤 | `HAS_SYMPTOM` | 皮膚表面凹陷 | aad-atrophic_acne_scars-2026 |
| A2 | 凹陷型痘疤 | `REQUIRES_CAUTION` | 痘疤治療需依類型個別評估 | aad-acne-scars-consultation-treatment |
| A1 | 囊腫型痘痘 | `HAS_SYMPTOM` | 深層痘痘壓痛或疼痛 | aad-acne-signs-symptoms-2026 |
| A1 | 囊腫型痘痘 | `REQUIRES_CAUTION` | 持續或深層痘痘宜尋求評估 | aad-acne-types-2023 |
| A2 | 肝斑 | `REQUIRES_CAUTION` | 色斑外觀相似，需評估辨別 | aad-melasma-diagnosis-treatment-2026 |
| A2 | 肝斑 | `HAS_SYMPTOM` | 比原膚色深的斑片或斑點 | aad-melasma-symptoms-2026 |
| A2 | 肝斑 | `RELEVANT_TO_CARE` | 防曬 | aad-melasma-diagnosis-treatment-2026 |
| A2 | 肝斑 | `RELEVANT_TO_CARE` | 肝斑照護需考慮日光可見光防護 | aad-melasma-self-care-news-2023 |
| A1 | 結節型痘痘 | `HAS_SYMPTOM` | 深層痘痘壓痛或疼痛 | aad-acne-signs-symptoms-2026 |
| A1 | 結節型痘痘 | `REQUIRES_CAUTION` | 持續或深層痘痘宜尋求評估 | aad-acne-types-2023 |
| A1 | 肌膚出油與油光 | `RELEVANT_TO_CARE` | 溫和清潔與不致粉刺保養 | aad-oily-skin-care-2024 |
| A1 | 肌膚出油與油光 | `RELEVANT_TO_CARE` | 保濕 | aad-oily-skin-care-2024 |
| A1 | 肌膚出油與油光 | `HAS_SYMPTOM` | 皮膚表面油亮 | aad-oily-skin-care-2024 |
| A1 | 肌膚出油與油光 | `RELEVANT_TO_CARE` | 防曬 | aad-oily-skin-care-2024 |
| A1 | 黑頭粉刺 | `REQUIRES_CAUTION` | 避免摳抓或擠壓 | aad-acne-types-2023, aad-acne-treatment |
| A1 | 黑頭粉刺 | `HAS_SYMPTOM` | 毛孔開口可見深色小點 | aad-acne-types-2023 |
| A1 | 黑頭粉刺 | `HAS_TRIGGER` | 毛囊被皮脂與老廢角質堵塞 | aad-acne-types-2023 |
| A1 | 發炎性丘疹 | `HAS_SYMPTOM` | 紅色偏硬的小凸起 | aad-acne-types-2023 |
| A2 | 痘痘後色素沉澱 | `HAS_SYMPTOM` | 痘痘消退處的平坦色素印記 | aad-post_acne_pigmentation-2026 |
| A2 | 痘痘後色素沉澱 | `RELEVANT_TO_CARE` | 防曬 | aad-fade-dark-spots-2025 |
| A2 | 痘痘後色素沉澱 | `REQUIRES_CAUTION` | 平坦痘印與凹凸痘疤不同 | aad-post_acne_pigmentation-2026 |
| A1 | 膿疱型痘痘 | `REQUIRES_CAUTION` | 避免摳抓或擠壓 | aad-acne-types-2023 |
| A1 | 膿疱型痘痘 | `HAS_SYMPTOM` | 痘痘中央可見黃白色膿頭 | aad-acne-types-2023 |
| A2 | 凸起型痘疤 | `HAS_SYMPTOM` | 疤痕組織凸起 | aad-raised_acne_scars-2026 |
| A2 | 凸起型痘疤 | `REQUIRES_CAUTION` | 痘疤治療需依類型個別評估 | aad-acne-scars-consultation-treatment |
| A4 | 視黃醇 | `RELEVANT_TO_CARE` | 使用視黃醇前評估適用性 | aad-retinoid-retinol |
| A4 | 視黃醇 | `REQUIRES_CAUTION` | 懷孕期間避免含視黃醇產品 | aad-pregnancy-skin-care-2026 |
| A4 | 水楊酸 | `RELEVANT_TO_CARE` | 保濕 | aad-acne-moisturizer-2026 |
| A4 | 水楊酸 | `REQUIRES_CAUTION` | 外用水楊酸避免接觸眼鼻口 | medlineplus-salicylic |
| A4 | 水楊酸 | `REQUIRES_CAUTION` | 水楊酸大面積使用或覆蓋需醫師指示 | medlineplus-salicylic |
| A1 | 嚴重痘痘 | `REQUIRES_CAUTION` | 持續或深層痘痘宜尋求評估 | aad-severe-acne-assessment-2026 |
| A3 | 曬傷 | `RELEVANT_TO_CARE` | 曬傷後溫和降溫 | aad-sunburn-care-2026 |
| A3 | 曬傷 | `RELEVANT_TO_CARE` | 保濕 | aad-sunburn-care-2026 |
| A3 | 曬傷 | `RELEVANT_TO_CARE` | 防曬 | aad-sunburn-care-2026 |
| A3 | 曬傷 | `REQUIRES_CAUTION` | 曬傷水泡勿自行挑破 | aad-sunburn-care-2026 |
| A3 | 曬傷 | `REQUIRES_CAUTION` | 曬傷惡化或伴全身不適宜就醫 | aad-sunburn-worsening-signs-2026 |
| A3 | 曬傷 | `HAS_TRIGGER` | 日曬 | aad-sunburn-care-2026 |
| A3 | 曬傷 | `HAS_SYMPTOM` | 灼熱或刺痛 | aad-sunburn-care-2026 |
| A5 | 外用 A 酸（Tretinoin） | `REQUIRES_CAUTION` | 外用 Tretinoin 避免用於曬傷或濕疹部位 | medlineplus-tretinoin-topical |
| A5 | 外用 A 酸（Tretinoin） | `REQUIRES_CAUTION` | 外用 Tretinoin 合併其他外用藥前先諮詢 | medlineplus-tretinoin-topical |
| A1 | 臉部毛孔明顯 | `REQUIRES_CAUTION` | 毛孔照護去角質前先評估適用性 | aad-visible-pores-care-2026 |
| A1 | 臉部毛孔明顯 | `RELEVANT_TO_CARE` | 溫和清潔與不致粉刺保養 | aad-visible-pores-care-2026 |
| A1 | 臉部毛孔明顯 | `REQUIRES_CAUTION` | 避免摳抓或擠壓 | aad-visible-pores-care-2026 |
| A1 | 臉部毛孔明顯 | `RELEVANT_TO_CARE` | 防曬 | aad-visible-pores-care-2026 |

## 來源與範圍

- `aad-acne-moisturizer-2026`：[來源頁面](https://www.aad.org/public/diseases/acne/skin-care/moisturizer)，Moisturizer: Why you may need it if you have acne。
- `aad-acne-scars-consultation-treatment`：[來源頁面](https://www.aad.org/public/diseases/acne/derm-treat/scars/treatment)，Acne scars: Consultation and treatment。
- `aad-acne-signs-symptoms-2026`：[來源頁面](https://www.aad.org/public/diseases/acne/really-acne/symptoms)，Acne: Signs and symptoms。
- `aad-acne-treatment`：[來源頁面](https://www.aad.org/public/diseases/acne/skin-care/tips)，Acne: Tips for managing。
- `aad-acne-types-2023`：[來源頁面](https://www.aad.org/public/diseases/acne/diy/types-breakouts/)，How to treat different types of acne。
- `aad-atrophic_acne_scars-2026`：[來源頁面](https://www.aad.org/public/diseases/acne/derm-treat/scars/symptoms/)，Acne scars: Signs and symptoms。
- `aad-fade-dark-spots-2025`：[來源頁面](https://www.aad.org/public/everyday-care/skin-care-secrets/routine/fade-dark-spots)，How to fade dark spots in darker skin tones。
- `aad-melasma-diagnosis-treatment-2026`：[來源頁面](https://www.aad.org/public/diseases/a-z/melasma-treatment)，Melasma: Diagnosis and treatment。
- `aad-melasma-self-care-news-2023`：[來源頁面](https://www.aad.org/news/make-melasma-less-noticeable)，How to make melasma less noticeable。
- `aad-melasma-symptoms-2026`：[來源頁面](https://www.aad.org/public/diseases/a-z/melasma-symptoms)，Melasma: Signs and symptoms。
- `aad-oily-skin-care-2024`：[來源頁面](https://www.aad.org/public/everyday-care/skin-care-basics/dry/oily-skin)，How to control oily skin。
- `aad-post_acne_pigmentation-2026`：[來源頁面](https://www.aad.org/public/diseases/acne/derm-treat/scars/symptoms/)，Acne scars: Signs and symptoms。
- `aad-pregnancy-skin-care-2026`：[來源頁面](https://www.aad.org/public/everyday-care/skin-care-secrets/routine/pregnancy-skin-care)，Dermatologist-approved pregnancy skin care。
- `aad-premature-skin-aging-prevention-2026`：[來源頁面](https://www.aad.org/public/everyday-care/skin-care-secrets/anti-aging/reduce-premature-aging-skin)，11 ways to reduce premature skin aging。
- `aad-raised_acne_scars-2026`：[來源頁面](https://www.aad.org/public/diseases/acne/derm-treat/scars/symptoms/)，Acne scars: Signs and symptoms。
- `aad-retinoid-retinol`：[來源頁面](https://www.aad.org/public/everyday-care/skin-care-secrets/anti-aging/retinoid-retinol/)，Retinoid or retinol?。
- `aad-severe-acne-assessment-2026`：[來源頁面](https://www.aad.org/public/diseases/acne/derm-treat/severe-acne)，What can clear severe acne?。
- `aad-sunburn-care-2026`：[來源頁面](https://www.aad.org/public/everyday-care/injured-skin/burns/treat-sunburn)，How to treat sunburn。
- `aad-sunburn-worsening-signs-2026`：[來源頁面](https://www.aad.org/news/how-to-treat-a-sunburn)，How to treat a sunburn。
- `aad-visible-pores-care-2026`：[來源頁面](https://www.aad.org/public/everyday-care/skin-care-secrets/face/treat-large-pores)，What can treat large facial pores?。
- `medlineplus-adapalene`：[來源頁面](https://medlineplus.gov/druginfo/meds/a604001.html)，Adapalene: MedlinePlus Drug Information。
- `medlineplus-salicylic`：[來源頁面](https://medlineplus.gov/druginfo/meds/a607072.html)，Salicylic Acid Topical。
- `medlineplus-tretinoin-topical`：[來源頁面](https://medlineplus.gov/druginfo/meds/a682437.html)，Tretinoin Topical: MedlinePlus Drug Information。

痘後色素防曬來源以中至較深膚色為主，並談到可見光；不把 UV 節點當成完整光防護，也未把防曬證據改造成日曬致病因果。痘印與凹凸痘疤保持區別。

新增外觀節點不作自動診斷；老化保濕不代表逆齡；retinoids／tretinoin 的作用不能直接套給 retinol。每條關係的適用限制均保存在 scope_limits。

## 尚待補件

- **既有水楊酸疏通毛孔、去角質、適用粉刺與刺激警告**：已有有向關係，本輪不重複新增，也不藉候選擴大 SUITABLE_FOR_CONCERN 的公開政策。
- **既有閉鎖粉刺症狀、照護、堵塞與勿摳擠關係**：已有對應 triple，本輪保留原 ID。
- **水楊酸診斷、濃度、疊擦、孕期與兒童指示**：超出三個來源及本輪 A1/A4 資料範圍，不推導。
- **皮脂堵塞作為全部痤瘡的唯一原因**：來源只支持本次限定的粉刺形成範圍，不建立排他因果。
- **B 區既有症狀與照護定義**：僅引用既有 ID，不修改描述、來源或批准狀態。
- **脂漏與視黃醇證據 hold、既有症狀候選**：已盤點；與本批 triple 不同，不解除 hold 或合併未審候選。
- **痘後色素沉澱 HAS_TRIGGER 日曬**：防護及可見光相關色斑證據不直接等於日曬形成痘後色沉的普遍原因；本輪不建立因果邊。
- **新增日曬節點或重建防曬需求**：已有 trigger_sunlight 與 need_uv_protection；本輪沒有必要新增。
- **成分適用或痘疤醫療處置**：不從一般衛教擴充成分適用、不加入處置參數；須另行審核。
- **痘疤與痤瘡 RELATED_CONCERN**：v1 已有兩種痘疤各自指向 concern_acne_vulgaris，禁止重複新增。
- **嚴重痘痘程度分級**：未建立經核實的嚴重度量表；不把痘痘數量或照片外觀自動當成分級。
- **一般老化與光老化的因果界線**：已直接核實並新增曬傷的過量日曬 UV 關係。一般老化同時涵蓋自然老化，不能直接等同光老化；保留一般老化中心，不新增日曬造成所有老化的因果邊。
- **光老化專屬診斷中心與色素斑分類**：本批使用一般肌膚老化表現，未完成各種色素斑、日光性角化或其他病灶鑑別來源核對，不由外觀自動分類。
- **防曬係數、用量、補擦頻率與特殊人群規則**：本批不建立個人化產品操作與兒童等特殊人群規則；須補相應官方來源與適用範圍審核。
- **曬傷藥物、嚴重程度及急診分流**：原文部分提及用藥與水泡程度，但本批未核對個別禁忌、交互作用或完整分流條件，不新增藥物推薦、分級推斷與安全保證。
- **維 A 類及其他抗老成分療效**：屬 A4 分工且本批來源不構成產品／成分療效審核，不交叉新增。
- **視黃醇促進表層更新、膠原、疤痕改善及固定使用頻率**：AAD 歷史文章多處描述 tretinoin 或 retinoids 類別，不能整套轉為 retinol 證據；既有 retinol-has-function-surface-renewal hold 不解除。
- **視黃醇防曬關係與既有 MAY_CAUSE、SUPPORT_WITH 遷移**：這次不以 retinoids 類別段落直接新增 retinol 防曬關係，也不以新關係型別重複既有刺激或保濕邊；需另行審核。
- **水楊酸疊擦與孕期濃度安全界線**：本批未建立配方、劑型、濃度與暴露條件的完整證據；不把 MedlinePlus 所列 tretinoin 推成 retinol 的全面禁配，也不將 AAD 孕期高濃度提醒反推低濃度一律安全。
- **已存在的水楊酸與視黃醇照護關係**：既有疏通、去角質、乾燥刺激、破損皮膚、循序使用及保濕候選關係不重補；B 區保濕清潔圖不重做。
- **毛孔改善效果與適用性**：已核實官方照護來源；尚無本專案療效、永久縮孔或個別適用性的驗收，不新增此類宣稱。
- **其他色斑分類與藥物治療**：本批只補肝斑外觀與照護，未核實其他色斑分類及治療適用性，不混用痘印或藥品資料。
- **藥品身分與台灣許可現況**：本批僅補具名外用藥的使用注意，沒有核實台灣個別商品藥證，不變更既有許可交接或原資料審核狀態。
- **維 A 類成分與用藥途徑**：視黃醇、外用 Tretinoin、口服 Isotretinoin 及 Adapalene 維持獨立身分；不補同義映射、互換關係或把口服 Tretinoin 頁面資料併入外用節點。
- **嚴重痘痘分級與直接照護**：本批僅補專業評估提醒，未建立嚴重度量表或用藥流程；不為湊齊表現、照護、提醒三類而新增無直接來源支持的關係。

## 交付與後續

- 分工契約：`data/knowledge_audits/topic_ownership_2026-12-01.json`，30 主題各分配一次，65 個既有節點各有一個維護者。
- 可審查候選：`data/knowledge_audits/topic_a_enrichment_candidate_2026-12-01.json`。
- Canonical JSON：`data/knowledge_graph/v2/candidates/kg-topic-a-enrichment-20261201.json`，nodes／edges／sources 與現有 schema 相容。
- A5 補件：`data/knowledge_audits/topic_a_drug_handoff_2026-12-01.json`。
- A5 官方快照逐筆查核：`data/knowledge_audits/topic_a_license_records_2026-12-01.json`；舊交接表保留歷史狀態，以新報告核對本次資料。
- 整合檢查：`data/knowledge_audits/topic_a_integration_2026-12-01.json`。
- 重建入口：`python3 cosmetic-agent/scripts/build_topic_a_candidate.py --write`；只在來源或分工輸入變動時執行。

下一批依上方補件清單核實其他色斑、藥品許可與成分證據；B 區維持已交付的分工。未通過來源核實或審核的項目保留缺口，不直接併入主資料。GPU／模型請求及正式 DB 寫入均為 0。
