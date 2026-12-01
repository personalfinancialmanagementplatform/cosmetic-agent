# 知識圖譜完整資料與顯示契約

盤點日期：2026-12-01。本文件描述工作區程式與 Git 快照，沒有連接正式資料庫、啟動服務或模型。「觀察」是原資料內容，「支援」是程式能力，「建議」是待審核設計；三者不能互換。

**格式驗證已通過**：標準 JSON Schema 2020-12 驗證器核對主資料與兩份獨立候選圖譜，並檢查 ID、端點、來源引用、筆數及來源 hash；詳見 [驗證報告](../../data/knowledge_audits/schema_validation_2026-12-01.json)。格式通過不會把候選改成已批准，也不表示原有醫療宣稱全部重新核實。

## 1. 版本與來源

- 原始快照：[knowledge_map.json](../../data/knowledge_graph/v1/knowledge_map.json)。
- 正規化資料：[knowledge_map.normalized.json](../../data/knowledge_graph/v2/knowledge_map.normalized.json)。
- 結構規格：[knowledge_graph.schema.json](../../data/knowledge_graph/schema/knowledge_graph.schema.json)。
- 顯示目錄：[display_catalog.json](../../data/knowledge_graph/schema/display_catalog.json)。

路徑均相對後端根目錄。v2 是正規化成果；本輪 seed 與 demo 已接上相容讀取（見第 14 節），不代表部署或正式資料庫已切換。JSON schema 驗證結構，不授予醫療主張、正式發布或資料庫寫入權限；display catalog 記錄實作，不自動改變 CSS 或白名單。

## 2. Canonical 儲存格式

| 路徑 | 型態／必要性 | 定義 |
|---|---|---|
| metadata | object，必要 | 保存來源 metadata、來源 hash、轉換資訊；筆數重新計算。 |
| nodes | node[]，必要 | 穩定 ID 的實體集合。 |
| edges | edge[]，必要 | source→target 的有向關係集合。 |
| sources | source[]，必要 | source_ids 的登錄來源。 |
| node.id | string，必要 | 穩定 ID，不以畫面短名代替。 |
| node.type | string，必要 | 實體型別。 |
| node.name | string，必要 | 完整名稱。 |
| node.description | string，可選 | 描述。 |
| node.aliases | string[]，必要 | 已知別名，不代表無條件同義合併。 |
| node.source_ids | string[]，必要 | 引用 source.id。 |
| node.review_status | string，可選 | 節點審核狀態。 |
| node.publication_status | string，可選 | 發布標記，不取代公開 gate。 |
| node.reviewed_at | string，可選 | 原資料審核日期，不從匯出時間推定。 |
| node.attributes | object，必要 | 非 canonical、非空、非同值鏡像欄位。 |
| edge.id | string，必要 | 穩定邊 ID。 |
| edge.source | string，必要 | 起點 node.id。 |
| edge.target | string，必要 | 終點 node.id。 |
| edge.relation | string，必要 | 機器關係代碼。 |
| edge.source_ids | string[]，必要 | 證據來源 ID。 |
| edge.evidence_status | string，可選 | 原證據狀態，不代表本次重新查證。 |
| edge.evidence_reference | string，可選 | 引用摘述／參考。 |
| edge.source_locator | string，可選 | 原文段落／章節定位。 |
| edge.reviewed_at | string，可選 | 審核日期。 |
| edge.attributes | object，必要 | 舊顯示、來源、審計附加資料；保留衝突原值。 |
| source.id | string，必要 | 穩定來源 ID。 |
| source.references | reference[]，必要 | 已還原的連結；未還原時可空，不猜網址。 |
| source.resolution_status | linked / unresolved，必要 | 連結是否還原；linked 不代表醫療證據充分。 |
| reference.url | string，必要 | 原始來源 URL；公開連結只採用 HTTPS、無帳密網址。 |
| reference.title | string，必要 | 標題，必要時明示核對限制。 |
| reference.observed_in | string 或 string[]，可選 | 連結在哪份資料觀察到。 |
| reference.verification_scope | string 或 string[]，可選 | 核對範圍與限制。 |

相同的 legacy 鏡像可以歸一；相異 label、來源欄位不能當重複刪除，應保留 attributes 與原結構位置。原方向、日期與來源不能憑名稱推定。未還原來源或 needs-review 資料可以保存，但不得自動升為 approved／verified／published。

v1 節點 review_status 觀察到 needs-review、verified；publication_status=published；status=active。邊 evidence_status 有 verified、official-regulatory。這些只是原值；active 不證明許可現在有效。TFDA 已能還原資料集入口，但四筆皮爽相關許可現況仍未逐筆核實。

原始 SHA-256：`25a74d14206d79b5c229c70cd714d6724d6847f289b4feac739143e7b0ec2901`。實際 65 節點、67 邊；舊 metadata 卻是 60/61，不能沿用。v2 產出為 65 節點、67 邊、40 來源（34 linked、6 unresolved）。

## 3. 全部 18 種節點與實際顯示

| type | entity_category | 後端中文 | 前端 type 標籤 | 分類（另均可 all） | v1 筆數 | writer label | 色系 |
|---|---|---|---|---|---|---|---|
| SkinConcern | skin_concern | 膚況 | 膚況 | concern | 23 | SkinConcern | 膚況粉 |
| Symptom | symptom | 症狀 | 症狀 | concern | 5 | Symptom | 膚況粉 |
| Trigger | trigger | 誘因 | 誘因 | 僅 all | 5 | Trigger | 外圈紫／中心綠 |
| SafetyWarning | safety_warning | 安全提醒 | 安全提醒 | 僅 all | 7 | SafetyWarning | 外圈紫／中心綠 |
| CareNeed | care_need | 保養需求 | 照護需求 | care | 6 | CareNeed | 照護棕 |
| Function | skincare_function | 保養功能 | 作用 | care | 5 | Function | 作用紫 |
| Ingredient | ingredient | 保養成分 | 成分 | ingredient | 5 | Ingredient | 成分綠 |
| IngredientCategory | ingredient_category | 成分類別 | 成分類別 | ingredient | 0 | 不接受 | 成分綠 |
| DrugActiveIngredient | drug_active_ingredient | 藥品有效成分 | 藥品成分 | drug | 3 | DrugActive | 藥品橘 |
| DrugProduct | drug_product | 藥品／商品名 | 藥品 | drug | 4 | 不接受 | 藥品橘 |
| AliasTerm | alias | 別名／俗名 | 別名 | 僅 all | 2 | 不接受 | 外圈紫／中心綠 |
| ConcernCategory | concern_category | 膚況分類 | 膚況分類 | concern | 0 | 不接受 | 膚況粉 |
| RiskRule | risk_notice | 注意事項 | 風險規則 | 僅 all | 0 | 不接受 | 外圈紫／中心綠 |
| ApprovedIndication | approved_indication | 核准適應症 | 核准適應症 | drug | 0 | 不接受 | 外圈紫／中心綠 |
| Manufacturer | manufacturer | 製造商 | 製造商 | 僅 all | 0 | 不接受 | 外圈紫／中心綠 |
| DrugClass | drug_class | 藥品分類 | 藥物類別 | drug | 0 | 不接受 | 藥品橘 |
| Category | category | 分類 | 分類 | 僅 all | 0 | 不接受 | 外圈紫／中心綠 |
| Product | product | 產品 | 保養品 | 僅 all | 0 | 不接受 | 外圈紫／中心綠 |

分類僅限制中心，不隱藏跨類鄰居。all=全部、ingredient=成分、concern=肌膚狀況、care=照護需求、drug=藥品。分類器另容忍 Concern、Care、Drug、Medication，但沒有對應 view profile。前端另有 ProductCategory→保養品類型、CosmeticProduct→保養品；legacy repository 還有 Regulation，亦非 18 types。未知型別後端 category=unknown、label=其他、profile 空。AliasTerm 不直接歸入單一分類；無符合候選回 422 knowledge_category_mismatch，最多帶 4 候選；按 ID 展開後前端切 all。

## 4. 每型中心 profile（由左至右為優先順序）

| 中心 type | relation 順序 |
|---|---|
| SkinConcern | HAS_SYMPTOM → HAS_TRIGGER → REQUIRES_CAUTION → RELEVANT_TO_CARE → REQUIRES_FUNCTION → RELATED_CONCERN → BELONGS_TO_CATEGORY → SUITABLE_FOR_CONCERN → WARNS_CONCERN → MENTIONS_CONCERN → USE_WITH_CAUTION_FOR → MAY_INCREASE_IRRITATION_WITH |
| Symptom | HAS_SYMPTOM → REQUIRES_CAUTION → NAVIGATES_TO_CONCERN → MENTIONS_CONCERN → RELEVANT_TO_CARE |
| Trigger | HAS_TRIGGER |
| SafetyWarning | REQUIRES_CAUTION |
| CareNeed | REQUIRES_FUNCTION → SUPPORTS_NEED → REQUIRES_CAUTION → NAVIGATES_TO_INGREDIENT → RELEVANT_TO_CARE |
| Function | HAS_FUNCTION → REQUIRES_FUNCTION → NAVIGATES_TO_INGREDIENT |
| Ingredient | HAS_FUNCTION → SUPPORTS_NEED → RELEVANT_TO_CARE → REQUIRES_CAUTION → RELATED_CONCERN → SUITABLE_FOR_CONCERN → APPLIES_TO_RULE → CONFLICTS_WITH → MAY_INCREASE_IRRITATION_WITH → USE_WITH_CAUTION_FOR → NAVIGATES_TO_CONCERN |
| IngredientCategory | BELONGS_TO_CATEGORY → HAS_FUNCTION → SUPPORTS_NEED |
| DrugActiveIngredient | ACTIVE_IN → HAS_FUNCTION → HAS_APPROVED_INDICATION → BELONGS_TO_DRUG_CLASS → MAY_REFER_TO → MENTIONS_CONCERN → USE_WITH_CAUTION_FOR → REQUIRES_CAUTION |
| DrugProduct | ACTIVE_IN → HAS_APPROVED_INDICATION → MANUFACTURED_BY → BELONGS_TO_DRUG_CLASS → MAY_REFER_TO |
| AliasTerm | ALIAS_OF → MAY_REFER_TO |
| ConcernCategory | BELONGS_TO_CATEGORY → NAVIGATES_TO_CONCERN |
| RiskRule | APPLIES_TO_RULE → WARNS_CONCERN → USE_WITH_CAUTION_FOR → MAY_INCREASE_IRRITATION_WITH |
| ApprovedIndication | HAS_APPROVED_INDICATION |
| Manufacturer | MANUFACTURED_BY |
| DrugClass | BELONGS_TO_DRUG_CLASS |
| Category | BELONGS_TO_CATEGORY → CONTAINS → REGULATES_CATEGORY |
| Product | CONTAINS |

Profile 接受入邊與出邊；不是 source/target 型別驗證矩陣。先與 allowed_relations 取交集，排除未知 relation、缺端點或端點未在 nodes 的邊。view 不自行審核證據。排序為 profile 序→evidence 序→出邊優先→ID；evidence 序 reviewed=0、documented=1、source-linked=2、verified=3、derived=4、needs-review=5、ontology-review=6、derived-review=7、unknown=8、其餘=99。official-regulatory 目前為 99，不可當可信度評分。去重鍵是 relation+排序後兩端 ID，折疊鏡像但不改方向；邊數預設 24、限制 1–60。兩跳非中心邊可標 connected；cloud 中心相鄰 gate 會先排除它。

## 5. 26 種關係：方向、群組、公開與寫入差異

| relation | 正向 label | 反向 inverse | group | pipeline/view | cloud | writer |
|---|---|---|---|---|---|---|
| ACTIVE_IN | 有效成分 | 含此有效成分 | 藥品資料 | 是 | 否 | 否 |
| ALIAS_OF | 又稱 | 常見叫法 | 名稱 | 是 | 否 | 否 |
| APPLIES_TO_RULE | 使用注意 | 適用對象 | 注意事項 | 是 | 否 | 否 |
| BELONGS_TO_CATEGORY | 屬於 | 包含 | 分類 | 是 | 否 | 否 |
| BELONGS_TO_DRUG_CLASS | 藥品分類 | 包含藥品 | 藥品資料 | 是 | 否 | 否 |
| CONFLICTS_WITH | 不建議同時使用 | 不建議同時使用 | 搭配注意 | 是 | 否 | 否 |
| CONTAINS | 含有成分 | 可見於產品 | 成分 | 是 | 否 | 否 |
| HAS_APPROVED_INDICATION | 核准適應症 | 核准用於 | 藥品資料 | 是 | 否 | 否 |
| HAS_FUNCTION | 主要作用 | 具有此作用的成分 | 作用 | 是 | 是 | 是 |
| HAS_SYMPTOM | 常見症狀 | 可能相關狀況 | 症狀 | 是 | 是 | 是 |
| HAS_TRIGGER | 常見誘因 | 可能誘發 | 誘因 | 是 | 是 | 是 |
| MANUFACTURED_BY | 製造商 | 生產藥品 | 藥品資料 | 是 | 否 | 否 |
| MAY_INCREASE_IRRITATION_WITH | 可能增加刺激 | 可能增加刺激 | 搭配注意 | 是 | 否 | 否 |
| MAY_REFER_TO | 可能指的是 | 可能叫做 | 名稱 | 是 | 是 | 否 |
| MENTIONS_CONCERN | 涉及膚況 | 相關資料 | 膚況 | 是 | 否 | 否 |
| NAVIGATES_TO_CONCERN | 查看相關膚況 | 可由此名詞找到 | 膚況 | 是 | 否 | 否 |
| NAVIGATES_TO_INGREDIENT | 查看相關成分 | 可由此需求找到 | 成分 | 是 | 否 | 否 |
| REGULATES_CATEGORY | 規範品類 | 受此規範 | 法規 | 是 | 否 | 否 |
| RELATED_CONCERN | 相關膚況 | 相關成分 | 膚況 | 是 | 否 | 否 |
| RELEVANT_TO_CARE | 照護方向 | 適用情境 | 保養方向 | 是 | 是 | 是 |
| REQUIRES_CAUTION | 使用／判讀注意 | 適用於此提醒 | 注意事項 | 是 | 是 | 是 |
| REQUIRES_FUNCTION | 需要的功能 | 對應保養需求 | 保養方向 | 是 | 是 | 是 |
| SUPPORTS_NEED | 可支援需求 | 代表成分 | 保養方向 | 是 | 是 | 是 |
| SUITABLE_FOR_CONCERN | 可能適用 | 可考慮成分 | 膚況 | 是 | 否 | 否 |
| USE_WITH_CAUTION_FOR | 特定膚況慎用 | 需留意成分 | 注意事項 | 是 | 否 | 否 |
| WARNS_CONCERN | 可能影響 | 需留意風險 | 注意事項 | 是 | 否 | 否 |

RELATED_CONCERN 表列靜態預設；runtime 依端點改寫：正向看 target、反向看 source，SkinConcern→相關膚況、Ingredient→相關成分、其餘→相關資料。因此 concern→concern 不能反向顯示為成分。

舊 MAY_CAUSE、SUPPORT_WITH 各 1 邊，不在 view/pipeline/cloud/writer 支援集合。保存至 v2 不等於公開可用。候選遷移分別評估 REQUIRES_CAUTION、RELEVANT_TO_CARE；不能把警告改成功效，也不能把搭配保濕變成原成分具有保濕功效。cloud 8 種同時是 curated repository 查詢集合；只放寬一處仍不夠。legacy repository PUBLIC_RELATIONS=CONFLICTS_WITH/CONTAINS/REGULATES_CATEGORY，REVIEW_REQUIRED_RELATIONS=APPLIES_TO_RULE/WARNS_CONCERN/SUITABLE_FOR_CONCERN，是另一條路徑，不取代 cloud 政策。

## 6. 實際端點矩陣（觀察，不是允許政策）

| source type | relation | target type | 筆數 |
|---|---|---|---|
| AliasTerm | MAY_REFER_TO | DrugActiveIngredient | 2 |
| AliasTerm | MAY_REFER_TO | DrugProduct | 4 |
| CareNeed | REQUIRES_FUNCTION | Function | 2 |
| DrugActiveIngredient | HAS_FUNCTION | Function | 1 |
| DrugActiveIngredient | REQUIRES_CAUTION | SafetyWarning | 1 |
| Ingredient | HAS_FUNCTION | Function | 4 |
| Ingredient | MAY_CAUSE | SafetyWarning | 1 |
| Ingredient | RELEVANT_TO_CARE | CareNeed | 2 |
| Ingredient | REQUIRES_CAUTION | SafetyWarning | 2 |
| Ingredient | SUITABLE_FOR_CONCERN | SkinConcern | 3 |
| Ingredient | SUPPORTS_NEED | CareNeed | 3 |
| Ingredient | SUPPORT_WITH | CareNeed | 1 |
| SkinConcern | HAS_SYMPTOM | Symptom | 10 |
| SkinConcern | HAS_TRIGGER | Trigger | 5 |
| SkinConcern | RELATED_CONCERN | SkinConcern | 13 |
| SkinConcern | RELEVANT_TO_CARE | CareNeed | 8 |
| SkinConcern | REQUIRES_CAUTION | Ingredient | 1 |
| SkinConcern | REQUIRES_CAUTION | SafetyWarning | 2 |
| SkinConcern | REQUIRES_FUNCTION | Function | 1 |
| Symptom | REQUIRES_CAUTION | SafetyWarning | 1 |

以上 20 組是既有資料，不能當全面允許矩陣；沒有某組關係也不能直接宣稱醫療資料缺失。每個節點不必連所有 type。18 條政策差異逐筆紀錄在 data/knowledge_audits/relation_migration_review_2026-12-01.json，均待審核。

## 7. 前端關係 fallback 全表

| key | 前端文字 |
|---|---|
| ALIAS_OF | 又稱 |
| HAS_ALIAS | 別名 |
| HAS_SYMPTOM | 常見症狀 |
| HAS_TRIGGER | 常見誘因 |
| SUPPORTS_NEED | 支援需求 |
| HAS_FUNCTION | 主要作用 |
| REQUIRES_FUNCTION | 需要作用 |
| SUITABLE_FOR | 適用於 |
| MAY_IRRITATE | 可能刺激 |
| INTERACTS_WITH | 搭配注意 |
| ACTIVE_INGREDIENT_OF | 有效成分 |
| ACTIVE_IN | 為有效成分 |
| BELONGS_TO_CATEGORY | 屬於 |
| BELONGS_TO_DRUG_CLASS | 藥物分類 |
| REQUIRES_CAUTION | 使用注意 |
| RELEVANT_TO_CARE | 照護方向 |
| USE_WITH_CAUTION_FOR | 此膚況需謹慎 |
| NAVIGATES_TO_CONCERN | 可探索膚況 |
| NAVIGATES_TO_INGREDIENT | 可探索成分 |
| RELATED_CONCERN | 相關膚況 |
| SUITABLE_FOR_CONCERN | 適合膚況 |
| MAY_REFER_TO | 可能指稱 |
| MANUFACTURED_BY | 製造商 |
| CONTAINS_INGREDIENT | 含有成分 |
| HAS_EVIDENCE | 資料來源 |

edgeLabel 優先 relation_label ?? label ?? relation ?? type，再查表，否則底線改空白。目前不直接讀 display_label_zh/inverse_label_zh；不能把後端具備反向標籤寫成畫面已全面使用。

v1 relation_label 全部觀察值：主要作用、使用前留意、使用方式、使用／判讀注意、可搭配、可支援需求、可用於相關照護、可能出現、可能指的是、可觀察到、常見外觀、常見症狀、常見表現、常見誘因、形成機制、日常照護、注意事項、深層痘痘、照護作用、照護方向、痘痘後可能出現、痘痘程度、痘痘類型、酒糟表現、需要的功能。

## 8. Legacy repository 欄位輸出集合

| type | name 優先序 | description 優先序 | 可輸出 properties 全集合 |
|---|---|---|---|
| Ingredient | name_zh → name_en → normalized_name → mongo_id | benefits → usage_notes → risks → contraindications | aliases, avoid_for, benefits, contraindications, ingredient_type, last_verified_at, mongo_id, name_en, name_zh, normalized_name, risks, source_types, status, suitable_for, usage_notes |
| SkinConcern | name → name_en → normalized_name → mongo_id | description → common_signs | category, common_signs, description, last_verified_at, mongo_id, name, name_en, normalized_name, related_concern_ids, status |
| RiskRule | risk_label → description → mongo_id | description → recommendation → risk_outcomes | conditions, description, mongo_id, priority, recommendation, risk_label, risk_level, risk_outcomes, rule_category, status |
| Regulation | law_name → article → text → mongo_id | text | article, law_name, law_type, mongo_id, text, type |
| Product | name → sku | category → brand | brand, category, is_partner, name, price, priority, sku, source, source_type, source_url |
| Category | name | 無 | name |


## 9. v1 全部觀察欄位字典

歸一位置以第 2 節 canonical 欄位為準；其餘非空非同值鏡像進 attributes。同值鏡像移除，相異值保留；properties 中與頂層衝突的內容保留 attributes.properties，不覆蓋。

### 節點頂層（38 個鍵）

| 欄位 | 觀察型態 | 出現筆數 | 用途 |
|---|---|---|---|
| active_ingredient_text | string | 4 | 有效成分原文，不依俗名推定 |
| aliases | array | 65 | 別名 |
| ambiguity | string | 1 | 歧義說明 |
| approved_indication_text | string | 4 | 原適應症文字，不等於現在核實 |
| benefits | array | 3 | 作用原文 |
| cancellation_status | string | 4 | 原註銷狀態，未即時查核 |
| caveat_zh_tw | string | 2 | 繁中限制／注意事項 |
| description | string | 65 | 描述 |
| display_name | string | 65 | name 舊鏡像；相異值保留 |
| dosage_form | string | 4 | 劑型 |
| drug_category | string | 4 | 原藥品分類 |
| entity_type | string | 65 | type 舊鏡像；相異值保留 |
| evidence_titles | array | 38 | 來源標題陣列 |
| evidence_urls | array | 38 | 來源 URL 陣列 |
| id | string | 65 | 穩定 ID |
| ingredient_type | string | 3 | 成分分類 barrier_support/humectant |
| kg_id | string | 65 | node.id 舊鏡像 |
| knowledge_patch_id | string | 17 | 來源批次 ID |
| last_verified_at | string | 3 | 舊核對日期，不冒充 reviewed_at |
| license_holder | string | 4 | 原許可持有者 |
| license_number | string | 4 | 原許可號，保留前導零 |
| manufacturer | string | 4 | 製造商文字，不自動造節點 |
| manufacturer_country | string | 4 | 製造國別 |
| name | string | 65 | 完整名稱 |
| name_en | string | 17 | 英文名，seed 可用於搜尋 |
| normalized_name | string | 53 | 舊正規名稱 |
| publication_status | string | 38 | 發布狀態 |
| review_status | string | 65 | 節點審核狀態 |
| reviewed_at | string | 38 | 審核日期 |
| risks | array | 3 | 風險原文 |
| short_label | string | 37 | 短標籤，runtime 讀 properties.short_label |
| snapshot_status | string | 4 | 來源快照狀態 |
| source_ids | array | 65 | 來源 ID |
| source_types | array | 3 | 來源分類（educational/medical 等） |
| status | string | 24 | 舊狀態，active 不證明許可有效 |
| suitable_for | array | 3 | 原適用描述，不直接生成批准邊 |
| type | string | 65 | 實體型別 |
| usage_notes | array | 3 | 使用說明原文 |

### 邊頂層（16 個鍵）

| 欄位 | 觀察型態 | 出現筆數 | 用途 |
|---|---|---|---|
| direction | string | 67 | source_to_target 舊標記，端點為主契約 |
| evidence_reference | string | 67 | 引用文字 |
| evidence_status | string | 67 | 證據狀態 |
| evidence_titles | array | 9 | 來源標題陣列 |
| evidence_urls | array | 9 | 來源 URL 陣列 |
| id | string | 67 | 穩定 ID |
| knowledge_patch_id | string | 6 | 來源批次 ID |
| label_zh | string | 67 | 中文標籤，相異文字保存 |
| properties | object | 67 | 舊屬性容器；保留非空非同值鏡像與衝突值 |
| relation | string | 67 | 關係代碼 |
| relation_label | string | 67 | 顯示文字，不能替代 relation |
| reviewed_at | string | 67 | 審核日期 |
| source | string | 67 | 起點 ID；legacy properties.source 也可能為 URL，須看結構 |
| source_ids | array | 67 | 來源 ID |
| source_locator | string | 67 | 原文定位 |
| target | string | 67 | 終點 ID |

### 邊 properties（23 個鍵）

| 欄位 | 觀察型態 | 出現筆數 | 用途 |
|---|---|---|---|
| ambiguity_required | boolean | 4 | 保留歧義旗標 |
| direction | string | 8 | source_to_target 舊標記，端點為主契約 |
| display_group | string | 4 | 顯示群組 |
| display_priority | number | 22 | 顯示優先序 |
| evidence_reference | string | 47 | 引用文字 |
| evidence_status | string | 67 | 證據狀態 |
| evidence_titles | array | 41 | 來源標題陣列 |
| evidence_urls | array | 41 | 來源 URL 陣列 |
| id | string | 21 | 穩定 ID |
| inverse_label_zh_tw | string | 22 | 舊反向繁中 label |
| kg_edge_id | string | 67 | edge.id 舊鏡像 |
| knowledge_patch_id | string | 21 | 來源批次 ID |
| label | string | 13 | 舊標籤 |
| label_zh | string | 8 | 中文標籤，相異文字保存 |
| label_zh_tw | string | 22 | 舊繁中標籤 |
| relation | string | 21 | 關係代碼 |
| relation_label | string | 8 | 顯示文字，不能替代 relation |
| reviewed_at | string | 67 | 審核日期 |
| source | string | 21 | 起點 ID；legacy properties.source 也可能為 URL，須看結構 |
| source_ids | array | 67 | 來源 ID |
| source_locator | string | 47 | 原文定位 |
| target | string | 21 | 終點 ID |
| user_visible | boolean | 22 | 舊可見旗標，不取代公開政策 |

### 原始 metadata（全欄位）

| 欄位 | 型態 | 原值 |
|---|---|---|
| dataset_id | string | "blink-knowledge-map" |
| version | string | "2026-11-01-salicylic-expanded" |
| source | string | "reviewed-public-neo4j-snapshot-plus-aad-curation" |
| exported_at | string | "2026-11-01T10:54:55.009069+00:00" |
| node_count | number | 60 |
| edge_count | number | 61 |

### 其他 legacy 欄位（不是 v1 觀察集合）

| 欄位 | 用途 |
|---|---|
| article | 法規條號 |
| avoid_for | 不適用條件 |
| brand | 品牌 |
| category | 分類文字 |
| common_signs | 常見表徵 |
| conditions | 規則條件 |
| contraindications | 禁忌 |
| is_partner | 合作商品旗標 |
| law_name | 法規名稱 |
| law_type | 法規種類 |
| mongo_id | 舊 MongoDB ID |
| name_zh | 中文名 |
| price | 原價格，非即時報價 |
| priority | 排序權重 |
| recommendation | 規則建議 |
| related_concern_ids | 相關膚況 ID |
| risk_label | 風險名稱 |
| risk_level | 風險分級 |
| risk_outcomes | 風險結果 |
| rule_category | 規則分類 |
| sku | 商品 ID |
| source_type | 來源種類 |
| source_url | 來源 URL |
| text | 法條／文本 |

## 10. 建議端點約束（未批准、未實作）

此表供審查與後續 validator 設計，不能當現行 allowlist。需要個別來源支持，不能由詞名或既有邊推定全部配對成立。

| relation | 候選端點及限制 |
|---|---|
| ACTIVE_IN | DrugActiveIngredient → DrugProduct，核對正反向標籤語意。 |
| ALIAS_OF | AliasTerm → 唯一 canonical 實體；歧義改由 MAY_REFER_TO 表達。 |
| APPLIES_TO_RULE | Ingredient／DrugActiveIngredient → RiskRule，另定義規則作用對象。 |
| BELONGS_TO_CATEGORY | Ingredient → IngredientCategory；SkinConcern → ConcernCategory；Product → Category，分類語意不能混用。 |
| BELONGS_TO_DRUG_CLASS | DrugActiveIngredient／DrugProduct → DrugClass。 |
| CONFLICTS_WITH | Ingredient／DrugActiveIngredient 兩端，須直接交互作用證據。 |
| CONTAINS | Product → Ingredient；藥品另核對 ACTIVE_IN 契約。 |
| HAS_APPROVED_INDICATION | DrugProduct／DrugActiveIngredient → ApprovedIndication，須逐筆核准資料與地區。 |
| HAS_FUNCTION | Ingredient／DrugActiveIngredient → Function；成分類別另審。 |
| HAS_SYMPTOM | SkinConcern → Symptom，症狀不能反推確診。 |
| HAS_TRIGGER | SkinConcern → Trigger，誘因不等於充分原因。 |
| MANUFACTURED_BY | DrugProduct → Manufacturer，需單筆資料。 |
| MAY_INCREASE_IRRITATION_WITH | Ingredient／DrugActiveIngredient 兩端，警告而非功效。 |
| MAY_REFER_TO | AliasTerm → DrugProduct／DrugActiveIngredient 或其他有證據的歧義候選，不任選唯一。 |
| MENTIONS_CONCERN | 資料實體 → SkinConcern；來源 type 尚需定義，不推導治療。 |
| NAVIGATES_TO_CONCERN | Symptom／ConcernCategory／Ingredient → SkinConcern，明示導覽。 |
| NAVIGATES_TO_INGREDIENT | CareNeed／Function → Ingredient，導覽不等於個人適用建議。 |
| REGULATES_CATEGORY | legacy Regulation → Category；先解決 Regulation 不在 18 types 的差異。 |
| RELATED_CONCERN | Ingredient → SkinConcern 與 SkinConcern → SkinConcern 分開語意；現有 13 邊含病灶、程度、後續變化與表現，不能統稱子類。 |
| RELEVANT_TO_CARE | SkinConcern／Ingredient → CareNeed，照護方向不等於療效。 |
| REQUIRES_CAUTION | SkinConcern／Symptom／Ingredient／DrugActiveIngredient／CareNeed → SafetyWarning；現有 SkinConcern → Ingredient 需保留警示方向，不可誤當功效。 |
| REQUIRES_FUNCTION | CareNeed／SkinConcern → Function，不能直接推導指定藥品。 |
| SUPPORTS_NEED | Ingredient → CareNeed，須功效證據，不能從搭配建議推導。 |
| SUITABLE_FOR_CONCERN | Ingredient → SkinConcern，另審核使用範圍、濃度與族群。 |
| USE_WITH_CAUTION_FOR | Ingredient／DrugActiveIngredient → SkinConcern，須具體 caution 條件。 |
| WARNS_CONCERN | RiskRule → SkinConcern，說明規則與風險條件。 |

## 11. Runtime / API 派生欄位

這些欄位不是都要存入 v2；API 會依入口省略部分資訊。

| 物件 | 欄位 | 定義 |
|---|---|---|
| graph | center,nodes,edges | 目前載入子圖，不是全資料庫。 |
| node | entity_category,type_label_zh | view type 映射。 |
| node | properties | 舊 API 附加資料容器；v2 hydrate 將 attributes 轉回相容形狀。 |
| node.personalization | level,reason,matched_context | priority/caution 情境標記，不改證據事實。 |
| edge | source_id,target_id | 端點鏡像。 |
| edge | label_zh,inverse_label_zh,relation_label,direction | 正反向標籤；relation_label 正向；direction=source_to_target。 |
| edge | direction_from_center,display_label_zh,display_group,display_priority | outgoing/incoming/connected；中心入邊的 display_label 用 inverse，其他 forward。 |
| view | profile,center_type,center_type_label_zh,visible_relations,desktop_initial_nodes,mobile_initial_nodes,expandable | profile 類別與允許關係；visible_relations 不保證每種已有邊；8/5 初始 budget。 |
| evidence | edge_ids,statuses,source_ids,references | 圖面證據彙整。 |
| relation_policy | mode,allowed_relations,visible_relations,rejected_edge_count | typed-view-profile 篩選資訊。 |
| resolution | query,canonical_node_id,matched_alias,strategy,interpreted_terms,interpreted_query,input_was_rewritten,query_intent,query_mode,candidate_entities,unresolved_terms,ambiguous,candidates,category | 查詢解析資訊。 |
| candidate_entities[] | id,name,type | 可選候選。 |
| resolution.candidates[] | node_id,name,type,semantic_score,rerank_score | 排序資料，不是證據強度。 |
| expansion | strategy,source_edge_count,filtered_edge_count,empty_reason | node-id；空原因 null/no_relations/no_reviewed_relations/no_visible_relations。 |
| data_source | backend,namespace,policy,seed_required,llm_generated_relations | cloud 為 neo4j/BlinkKGv1/reviewed-cloud-only/false/false，不能假套在 JSON。 |
| groups[] | id,label,edge_count,preview_node_ids,collapsed | seed 群組；preview 最多 5 ID，collapsed=true。 |
| dataset | dataset_id,dataset_version,node_count,edge_count,node_types,mode,available | mode=read-only-seed-overlay/cloud-live-only。 |
| personalization | active,used,priority_node_ids,caution_node_ids | 情境排序與警示摘要。 |
| explanation | explanation,sections,provider,model,fallback,citations | 文字、分段、供應者與引用；依入口另含 focus/personalized/personalization_used，不回寫關係。 |
| explanation.sections[] | title,content | 文字分段。 |
| viewer_context | skin_type,concerns,allergens,recent_issues,worsening_issues,recent_products,recent_record_count | 情境輸入；demo 不讀會員情境。 |
| UI PositionedNode / PhysicsNode | x,y,isCenter,vx,vy | 繪圖位置、速度，不存入 canonical。 |
| UI PositionedEdge | id,source,target,label,evidenceStatus,evidenceReference,sourceIds,sourceLocator,reviewedAt | camelCase 畫面資料；source/target 為 positioned node。 |

傳輸相容別名：node kg_id→id、entity_type→type、display_name→name；edge kg_edge_id→id。前端端點優先 source_id ?? from ?? source、target_id ?? to ?? target；source/target 可為 ID 或 {id}。這不是要求儲存所有同值鏡像。

legacy serializer 字串最多 2,000 字、list/dict 最多 30 項、key 最多 80 字；Regulation 名稱用 law_name +「 · 」+ article。curated node 排除 embedding/vector/kg_migration_id/password/token；edge properties 排除 embedding/vector/kg_migration_id。不是完整機密掃描替代品。

Seed normalize=NFKC+casefold+只保留 alnum，最多 160 字；cloud=NFKC+casefold+去空白，兩者不同。seed 搜尋 name/name_en/normalized_name/aliases；ALIAS_OF 可指向 canonical，MAY_REFER_TO 保留歧義。name 上限 300、description 2,000；seed serializer 的 dataset_version=1.0.0-draft 不是原 metadata.version。BFS depth 1–2、limit 1–120，無方向探索但保留邊方向。

Seed 群組標籤全表：aliases=常見叫法、ambiguity=可能指的是、classification=分類、products=含此有效成分的藥品、manufacturers=製造廠／許可資料、approved_indications=TFDA核准適應症、concerns=對應問題／症狀、ingredients=對應成分、functions=成分類型／功能、drug_classes=藥品分類、risk=風險與注意、other=其他關係。實際分組依 metadata.visualization.groups；v1 沒有此設定。

POST /api/knowledge/query：query 長度 1–160、category 五選一預設 all、depth 1–2 預設 1、limit 1–120 預設 60、explain=false、可帶 viewer_context。POST /api/knowledge/explain：node_id 1–220、focus=overview/cause/care/safety。GET /api/knowledge/nodes/{id}：limit 1–30 預設 18，前端傳 30；只讀 repository+policy+view，零模型。選節點先摘要，解說須明確按鈕。

## 12. 前端名稱、色彩與操作規則

完整名稱使用 name；圖面先讀 properties.short_label，否則去除半形／全形括號並套短名：溫和清潔與不致粉刺保養→溫和清潔；毛囊被皮脂與老廢角質堵塞→毛孔堵塞；膚色或白色（的）小凸起→白色小凸起；避免摳抓或擠壓→避免擠壓；疏通堵塞毛孔→疏通毛孔；去除老廢角質→代謝角質。中心最多 7、外圍最多 5 個 JS UTF-16 code units，超長最後一字換省略號。中心先放、按 ID 去重，缺 id/name 不顯示；「依產品標示使用／依指示／按產品標示」等無資訊名稱會略過。

| CSS 條件 | 節點 gradient（145deg） | 圖例 |
|---|---|---|
| 預設外圈 | #faf5fb → #dccde9 | #d9cce8 |
| ingredient | #eff9f5 → #b8ddcf | #b8ddcf |
| medicine 或 drug | #fff4eb → #efc9ab | #efc9ab |
| concern 或 symptom | #fff2f1 → #e8bbb9 | #e8bbb9 |
| function | #faf3fb → #d7c8e5 | #d7c8e5 |
| care | #fff7ef → #e9cdb6 | #e9cdb6 |
| 預設中心 | #eff9f5 → #b9decf | 無獨立圖例 |

data-kind 為 type 小寫（缺值 entity），依 substring 套色，不讀 entity_category。規則由上往下；DrugActiveIngredient 先匹配 ingredient 再匹配 drug，呈橘色。型別 selector 比 .centerNode specificity 高，已匹配型別的中心仍用型別色。Trigger/SafetyWarning/AliasTerm/RiskRule/ApprovedIndication/Manufacturer/Category/Product 無專色，外圈紫、中心綠。顏色不是證據或療效等級。

文字 #44332d；strong #58443e，中心 strong #5f493d；邊框 1.5px rgba(255,255,255,.94)。外圈/中心直徑 80/116px、字級 12/18px；寬≤700 時 70/100px、11/16px；再加高≤690 時 62/88px、10/14px。外圈限 2 行、中心 3 行。選取 scale=1.06、拖曳 1.04；淡出 opacity=.24、saturate=.62。priority badge #72a997、✦ 白字、halo rgba(112,170,152,.2)；caution badge #c98e5f、! 白字、halo rgba(217,158,107,.24)。這些是個人情境，不是證據審核標記。

關係線統一 1px rgba(105,158,143,.48)，互動 1.25px rgba(112,170,152,.94)，箭頭 rgba(92,154,139,.76)，淡出 opacity=.12。無 relation/evidence 專屬線色；圖面箭頭維持 source→target，因此正向 relation_label 與箭頭一致。關係文字在清單／詳情顯示；若改用中心視角 inverse，必須連同方向語意設計，不能直接替換 label。圖例最多 4 種，小螢幕隱藏。

前端保留 evidence_status=verified/official-regulatory 的邊及其端點與中心；不能取代後端公開門檻。物理圖面總節點 budget 桌面 8、行動 5；其餘已載入關係每頁 6 筆，可選圖面外節點。圖面按無向端點對只畫一線，關係清單保留同端點不同關係。已載入數量不是資料庫全部數量。

物理模擬上限 210 ticks、速度衰減 .86、能量<.18 連續 16 ticks 可停止；尊重 prefers-reduced-motion。查詢與解說共享 gate，同時最多一筆，45 秒總期限含 response body，逾時不補送。人工恢復只解鎖，不自動重發；不是硬體保護或跨頁永久鎖。node-id 展開是獨立有上限讀取。

Demo 僅 /knowledge-map?demo=1 使用固定資料，顯示來源與版本，不呼叫會員／圖譜 API 或模型；hosting analytics 仍可能外連，不承諾瀏覽器零網路。原文連結依 source_ids 還原 HTTPS，未知來源保留 reference/locator，不造網址。候選預覽與正式 demo bundle 分離，TFDA 資料集入口不等於單筆許可現況核實。

## 13. 公開與寫入門檻

Cloud 要求：邊 ID、有效端點、與中心相鄰、8 種 relation 內、evidence_status=verified/official-regulatory、非空 source_ids 字串陣列、有效 ISO 日期 reviewed_at、非空 evidence_reference/source_locator；依 (source,relation,target) 有向去重。現況沒有完整端點 type 配對驗證，也未檢查端點 node.review_status；這是限制，不是放寬建議。沒有 runtime seed fallback。

Writer 要求 patch_id、reviewed_at ISO 日期、review_status=approved、reviewed_by 非空；sources≤20、nodes≤50、edges≤100。來源 HTTPS 無帳密、有 title；ID 修剪後非空且唯一。node.type 限 8 種，name 非空，aliases 如提供須為非空字串陣列，source_ids 非空、唯一且在 patch.sources。節點/邊 review_status 預設 verified，允許 verified/official-regulatory/approved。邊 relation 限 7 種、evidence_status 限前述 2 種，端點在同批 nodes，不重複有向三元組，reference/locator 非空。尚無端點 type 矩陣驗證。

寫入 namespace BlinkKGv1；DrugActiveIngredient 的 Neo4j label=DrugActive，entity_type 保留 canonical type。衍生 knowledge_patch_sha256、reviewed_by、knowledge_patch_id、reviewed_at、kg_id/kg_edge_id、display_name/entity_type、normalized_name、evidence_urls/evidence_titles。既有 ID/patch hash 衝突拒絕覆蓋。既有 closed_comedones_v1 patch 缺新門檻的 review_status/reviewed_by，不能原樣當作目前 writer 可接受。本文未執行寫入。

## 14. 正規化接線與限制

本輪 normalizer 產出 65 nodes/67 edges/40 sources，刪除 427 個 properties 同值鏡像、342 個等值欄位別名、31 個空 optional 欄位與 24 個冗餘 aliases；5 個空 aliases 保留必填 []。255 個 properties-only 欄位搬至 canonical/attributes；9 個相異 label_zh_tw 保留 attributes；不合併兩組跨節點同名。重複衝突 ID、dangling endpoint、不同 ID 卻同有向 triple 直接拒絕；同 key 的 properties 異值保留 attributes.properties，不覆蓋，也不是所有衝突都 fail。

Seed 已支援 schema_version=2.0 hydrate 舊 API shape，demo 已改讀 normalized；v1 作 checksum 基線未改。這不表示已部署或寫入正式 DB。仍須區分 26/8/7 支援差異、端點型別政策、seed/cloud 別名正規化差異與 official-regulatory 的排序問題。

## 15. 實作來源

| 功能 | 路徑（後端根目錄相對） |
|---|---|
| type/relation/profile | app/services/knowledge_graph_view.py |
| pipeline | app/services/knowledge_query_pipeline.py |
| 中心分類 | app/services/knowledge_categories.py |
| cloud 公開 gate | app/repositories/reviewed_cloud_repository.py |
| curated/legacy repository | app/repositories/knowledge_explorer_repository.py |
| seed/hydrate | app/repositories/knowledge_seed_repository.py |
| 小批寫入 | scripts/apply_reviewed_knowledge_patch.py |
| HTTP 參數 | app/api/routes/knowledge_explorer.py |
| 前端 labels/budget | ../frontend/app/knowledge-map/page.tsx |
| 顏色/尺寸 | ../frontend/app/knowledge-map/KnowledgeMap.module.css |
| demo/source links | ../frontend/lib/knowledge-demo.ts |

本文件僅從 AST、JSON、TS/CSS 靜態內容整理，沒有執行模型、DB、服務、build 或測試套件。來源查證、候選審核與正式上線驗收仍有各自獨立範圍。

## 16. JSON schema 完整顯示欄位目錄

以下逐項取自 schema 的 properties 與 x-display-name；attributes 為擴充資料，不是都必填。enum 是結構允許值，不是公開批准值；relation 保留兩種歷史未支援關係。根物件與 node/edge/source/sourceReference 不接受未列頂層欄位；metadata/attributes 可容納附加欄位。

| 路徑 | 型態／ref | 必要性 | 顯示名稱 | 值與限制 |
|---|---|---|---|---|
| edges | #/$defs/edge[] | 必要 | 關係 | — |
| metadata | object | 必要 | 版本與來源資訊 | additionalProperties=true |
| metadata.edge_count | integer | 可選 | 關係數量 | minimum=0 |
| metadata.node_count | integer | 可選 | 節點數量 | minimum=0 |
| metadata.normalization_scope | string | 可選 | 正規化範圍 | minLength=1 |
| metadata.origin_metadata | object | 可選 | 保留的原始版本資訊 | additionalProperties=true |
| metadata.schema_version | string | 必要 | 資料契約版本 | const="2.0" |
| metadata.source_count | integer | 可選 | 來源數量 | minimum=0 |
| metadata.source_path | string | 可選 | 原始資料路徑 | minLength=1 |
| metadata.source_reported_counts | object | 可選 | 原始資料宣告數量 | additionalProperties=true |
| metadata.source_reported_counts.edge_count | integer | 可選 | 關係數量 | minimum=0 |
| metadata.source_reported_counts.node_count | integer | 可選 | 節點數量 | minimum=0 |
| metadata.source_reported_counts.source_count | integer | 可選 | 來源數量 | minimum=0 |
| metadata.source_sha256 | string | 可選 | 原始資料 SHA256 | pattern="^[0-9a-fA-F]{64}$" |
| nodes | #/$defs/node[] | 必要 | 節點 | — |
| sources | #/$defs/source[] | 必要 | 證據來源 | — |
| $defs.edge.attributes | #/$defs/edgeAttributes | 必要 | 完整保留的其他屬性 | — |
| $defs.edge.evidence_reference | string | 可選 | 證據描述 | — |
| $defs.edge.evidence_status | string | 可選 | 證據狀態 | — |
| $defs.edge.id | string | 必要 | 穩定識別碼 | minLength=1 |
| $defs.edge.relation | string | 必要 | 關係型別 | enum=["ACTIVE_IN", "ALIAS_OF", "APPLIES_TO_RULE", "BELONGS_TO_CATEGORY", "BELONGS_TO_DRUG_CLASS", "CONFLICTS_WITH", "CONTAINS", "HAS_APPROVED_INDICATION", "HAS_FUNCTION", "HAS_SYMPTOM", "HAS_TRIGGER", "MANUFACTURED_BY", "MAY_CAUSE", "MAY_INCREASE_IRRITATION_WITH", "MAY_REFER_TO", "MENTIONS_CONCERN", "NAVIGATES_TO_CONCERN", "NAVIGATES_TO_INGREDIENT", "REGULATES_CATEGORY", "RELATED_CONCERN", "RELEVANT_TO_CARE", "REQUIRES_CAUTION", "REQUIRES_FUNCTION", "SUITABLE_FOR_CONCERN", "SUPPORTS_NEED", "SUPPORT_WITH", "USE_WITH_CAUTION_FOR", "WARNS_CONCERN"]; minLength=1 |
| $defs.edge.reviewed_at | string | 可選 | 審核日期 | format="date" |
| $defs.edge.source | string | 必要 | 起點識別碼 | minLength=1 |
| $defs.edge.source_ids | string[] | 必要 | 來源識別碼 | — |
| $defs.edge.source_locator | string | 可選 | 來源定位 | — |
| $defs.edge.target | string | 必要 | 終點識別碼 | minLength=1 |
| $defs.edgeAttributes.ambiguity_required | boolean | 可選 | 需呈現名稱歧義 | — |
| $defs.edgeAttributes.direction | string | 可選 | 方向 | — |
| $defs.edgeAttributes.display_group | string | 可選 | 畫面關係群組 | — |
| $defs.edgeAttributes.display_priority | integer | 可選 | 畫面顯示優先順序 | — |
| $defs.edgeAttributes.evidence_titles | string[] | 可選 | 證據標題 | — |
| $defs.edgeAttributes.evidence_urls | string[] | 可選 | 證據網址 | — |
| $defs.edgeAttributes.inverse_label_zh_tw | string | 可選 | 反向關係繁體中文標籤 | — |
| $defs.edgeAttributes.kg_edge_id | string | 可選 | 原關係識別碼 | — |
| $defs.edgeAttributes.knowledge_patch_id | string | 可選 | 知識修訂批次 | — |
| $defs.edgeAttributes.label | string | 可選 | 原始欄位：label | — |
| $defs.edgeAttributes.label_zh | string | 可選 | 中文標籤 | — |
| $defs.edgeAttributes.label_zh_tw | string | 可選 | 關係繁體中文標籤 | — |
| $defs.edgeAttributes.properties | object | 可選 | 原始巢狀屬性 | additionalProperties=true |
| $defs.edgeAttributes.properties.ambiguity_required | boolean | 可選 | 原始欄位：ambiguity_required | — |
| $defs.edgeAttributes.properties.direction | string | 可選 | 方向 | — |
| $defs.edgeAttributes.properties.display_group | string | 可選 | 原始欄位：display_group | — |
| $defs.edgeAttributes.properties.display_priority | integer | 可選 | 原始欄位：display_priority | — |
| $defs.edgeAttributes.properties.evidence_reference | string | 可選 | 證據描述 | — |
| $defs.edgeAttributes.properties.evidence_status | string | 可選 | 證據狀態 | — |
| $defs.edgeAttributes.properties.evidence_titles | string[] | 可選 | 證據標題 | — |
| $defs.edgeAttributes.properties.evidence_urls | string[] | 可選 | 證據網址 | — |
| $defs.edgeAttributes.properties.id | string | 可選 | 穩定識別碼 | — |
| $defs.edgeAttributes.properties.inverse_label_zh_tw | string | 可選 | 原始欄位：inverse_label_zh_tw | — |
| $defs.edgeAttributes.properties.kg_edge_id | string | 可選 | 原關係識別碼 | — |
| $defs.edgeAttributes.properties.knowledge_patch_id | string | 可選 | 知識修訂批次 | — |
| $defs.edgeAttributes.properties.label | string | 可選 | 原始欄位：label | — |
| $defs.edgeAttributes.properties.label_zh | string | 可選 | 中文標籤 | — |
| $defs.edgeAttributes.properties.label_zh_tw | string | 可選 | 原始欄位：label_zh_tw | — |
| $defs.edgeAttributes.properties.relation | string | 可選 | 關係型別 | — |
| $defs.edgeAttributes.properties.relation_label | string | 可選 | 關係標籤 | — |
| $defs.edgeAttributes.properties.reviewed_at | string | 可選 | 審核日期 | — |
| $defs.edgeAttributes.properties.source | string | 可選 | 起點識別碼 | — |
| $defs.edgeAttributes.properties.source_ids | string[] | 可選 | 來源識別碼 | — |
| $defs.edgeAttributes.properties.source_locator | string | 可選 | 來源定位 | — |
| $defs.edgeAttributes.properties.target | string | 可選 | 終點識別碼 | — |
| $defs.edgeAttributes.properties.user_visible | boolean | 可選 | 原始欄位：user_visible | — |
| $defs.edgeAttributes.relation_label | string | 可選 | 關係標籤 | — |
| $defs.edgeAttributes.user_visible | boolean | 可選 | 原始使用者可見標記 | — |
| $defs.node.aliases | string[] | 必要 | 別名 | — |
| $defs.node.attributes | #/$defs/nodeAttributes | 必要 | 完整保留的其他屬性 | — |
| $defs.node.description | string | 可選 | 說明 | — |
| $defs.node.id | string | 必要 | 穩定識別碼 | minLength=1 |
| $defs.node.name | string | 必要 | 名稱 | minLength=1 |
| $defs.node.publication_status | string | 可選 | 發布狀態 | — |
| $defs.node.review_status | string | 可選 | 審核狀態 | — |
| $defs.node.reviewed_at | string | 可選 | 審核日期 | format="date" |
| $defs.node.source_ids | string[] | 必要 | 來源識別碼 | — |
| $defs.node.type | string | 必要 | 節點型別 | enum=["AliasTerm", "ApprovedIndication", "CareNeed", "Category", "ConcernCategory", "DrugActiveIngredient", "DrugClass", "DrugProduct", "Function", "Ingredient", "IngredientCategory", "Manufacturer", "Product", "RiskRule", "SafetyWarning", "SkinConcern", "Symptom", "Trigger"]; minLength=1 |
| $defs.nodeAttributes.active_ingredient_text | string | 可選 | 有效成分原文 | — |
| $defs.nodeAttributes.ambiguity | string | 可選 | 名稱歧義 | — |
| $defs.nodeAttributes.approved_indication_text | string | 可選 | 核准適應症原文 | — |
| $defs.nodeAttributes.benefits | string[] | 可選 | 原收錄作用 | — |
| $defs.nodeAttributes.cancellation_status | string | 可選 | 註銷狀態 | — |
| $defs.nodeAttributes.caveat_zh_tw | string | 可選 | 中文注意事項 | — |
| $defs.nodeAttributes.display_name | string | 可選 | 原顯示名稱 | — |
| $defs.nodeAttributes.dosage_form | string | 可選 | 劑型 | — |
| $defs.nodeAttributes.drug_category | string | 可選 | 藥品分類 | — |
| $defs.nodeAttributes.entity_type | string | 可選 | 原實體型別 | — |
| $defs.nodeAttributes.evidence_titles | string[] | 可選 | 證據標題 | — |
| $defs.nodeAttributes.evidence_urls | string[] | 可選 | 證據網址 | — |
| $defs.nodeAttributes.ingredient_type | string | 可選 | 成分類型 | — |
| $defs.nodeAttributes.kg_id | string | 可選 | 原圖譜識別碼 | — |
| $defs.nodeAttributes.knowledge_patch_id | string | 可選 | 知識修訂批次 | — |
| $defs.nodeAttributes.last_verified_at | string | 可選 | 最後查核日期 | — |
| $defs.nodeAttributes.license_holder | string | 可選 | 許可證持有者 | — |
| $defs.nodeAttributes.license_number | string | 可選 | 許可證號 | — |
| $defs.nodeAttributes.manufacturer | string | 可選 | 製造商 | — |
| $defs.nodeAttributes.manufacturer_country | string | 可選 | 製造國別 | — |
| $defs.nodeAttributes.name_en | string | 可選 | 英文名稱 | — |
| $defs.nodeAttributes.normalized_name | string | 可選 | 正規化名稱 | — |
| $defs.nodeAttributes.risks | string[] | 可選 | 原收錄風險 | — |
| $defs.nodeAttributes.short_label | string | 可選 | 短標籤 | — |
| $defs.nodeAttributes.snapshot_status | string | 可選 | 原快照狀態 | — |
| $defs.nodeAttributes.source_types | string[] | 可選 | 來源類型 | — |
| $defs.nodeAttributes.status | string | 可選 | 原始狀態 | — |
| $defs.nodeAttributes.suitable_for | string[] | 可選 | 原收錄適用項 | — |
| $defs.nodeAttributes.usage_notes | string[] | 可選 | 使用備註 | — |
| $defs.source.id | string | 必要 | 穩定識別碼 | minLength=1 |
| $defs.source.references | #/$defs/sourceReference[] | 必要 | 來源連結 | — |
| $defs.source.resolution_status | string | 必要 | 來源連結狀態 | enum=["linked", "unresolved"] |
| $defs.sourceReference.observed_in | string / string[] | 可選 | 觀察位置 | — |
| $defs.sourceReference.title | string | 必要 | 來源顯示名稱 | minLength=1 |
| $defs.sourceReference.url | string | 必要 | 網址 | format="uri"; pattern="^https://[^/\\s?#@]+(?:[/?#][^\\s]*)?$"; minLength=1 |
| $defs.sourceReference.verification_scope | string / string[] | 可選 | 查核範圍 | — |

### 本次 v2 metadata 實值

```json
{
  "schema_version": "2.0",
  "source_path": "data/knowledge_graph/v1/knowledge_map.json",
  "source_sha256": "25a74d14206d79b5c229c70cd714d6724d6847f289b4feac739143e7b0ec2901",
  "node_count": 65,
  "edge_count": 67,
  "source_count": 40,
  "normalization_scope": "local-normalized-data-not-live-import-or-approval",
  "origin_metadata": {
    "dataset_id": "blink-knowledge-map",
    "version": "2026-11-01-salicylic-expanded",
    "source": "reviewed-public-neo4j-snapshot-plus-aad-curation",
    "exported_at": "2026-11-01T10:54:55.009069+00:00"
  },
  "source_reported_counts": {
    "node_count": 60,
    "edge_count": 61
  }
}
```

## 17. 維護入口、生成順序與驗證

人工維護資料與來源審查；生成檔由工具重建。不要分別手改主資料、demo bundle 及 schema，避免同一欄位有不同定義。

| 檔案／入口 | 責任 |
|---|---|
| `app/services/knowledge_graph_view.py` | 節點分類、中心 profile、關係正反向與分組的程式依據 |
| `frontend/app/knowledge-map/page.tsx`、`KnowledgeMap.module.css` | 實際前端標籤、顏色與呈現規則；catalog 從這些檔案擷取 |
| `scripts/knowledge_data_sources.py` | 清理工具與 demo 共用的來源目錄；保留來源 ID／URL／審查範圍，不猜測缺失網址 |
| `scripts/normalize_knowledge_data.py` | 正規化主資料與兩批候選、記錄清理事件；衝突 ID／懸空邊拒絕寫出 |
| `scripts/build_knowledge_schema.py` | 從程式與原始欄位產生 JSON Schema 和 display catalog；無 `--write` 時檢查版本漂移 |
| `scripts/build_knowledge_demo.py` | 從 v2 主資料產生固定示範，套用證據隔離；候選僅進入分離預覽 |
| `scripts/validate_knowledge_data.py` | 標準 schema、重複 JSON key、有限值、唯一 ID、端點／來源引用、筆數與來源 hash 檢查 |

從 repository 根目錄執行；只在相關輸入變動後重建及驗證一次：

```sh
python3 cosmetic-agent/scripts/normalize_knowledge_data.py --write
python3 cosmetic-agent/scripts/build_knowledge_schema.py --write
python3 cosmetic-agent/scripts/build_knowledge_demo.py
python3 cosmetic-agent/scripts/validate_knowledge_data.py --write-report
```

前三個工具僅用 Python 標準函式庫及已核對的純資料模組。最後一個需工具依賴 `jsonschema==4.23.0`；本輪只裝於暫存隔離目錄，未改應用 runtime 依賴。CI 已固定此版本並執行離線資料檢查。缺驗證器時會明確失敗，不會假裝通過。工具不會自行安裝依賴、爬資料、讀 `.env` 或啟服務／模型。

資料責任分開：

- `v1/knowledge_map.json`：不可把它當垃圾檔刪除；它是現有審查 hash、來源追溯與回復對照的基線。
- `v2/knowledge_map.normalized.json`：清理後主資料，65 節點、67 關係、40 來源；未知來源仍明示 unresolved。
- `v2/candidates/kg-symptom-enrichment-20261130.json`：4 節點包含 2 個既有中心與 2 個新症狀，4 條待審核關係。
- `v2/candidates/kg-seborrheic-cleansing-20261201.json`：2 個既有節點作上下文，1 條待審核照護關係。
- 原候選與來源審查檔保持不變；正規化不填造審核者、日期或批准狀態。候選未併入主資料。

本輪通過：7 個正規化／候選案例、4 個驗證器防錯案例、標準 JSON Schema 對三份 v2 圖譜的驗證，以及受影響 demo 的來源 hash、三條情境、別名、分類、歧義和 65 個中心檢查。清理前後的公開邊／正反向標籤及原別名查詢結果已逐中心比對一致。schema／catalog 另有獨立契約測試；完整 build、瀏覽器與正式 DB 不在本輪驗收範圍。
