# 甘油、玻尿酸、神經醯胺商品來源補齊紀錄

日期：2026-12-03。狀態：第一批已寫入 Aura 並另開唯讀交易核對；全量尚未完成。

## 範圍與結果

盤點既有商品目錄中連到三種成分的 1,527 個不同 SKU。本次未修改前端、API、既有圖譜主題資料，未啟動模型或重啟服務。

| 項目 | 商品數 |
|---|---:|
| 已補入完整成分與來源 | 229 |
| 其中原本沒有完整成分 | 121 |
| 其中既有完整成分重新核對更新 | 108 |
| 僅保存來源原文、待釐清配方／註記 | 59 |
| 實際寫入商品總數 | 288 |

229 筆完整清單依原目錄分類，涵蓋甘油 20 筆、玻尿酸 174 筆、神經醯胺 61 筆；分類會重疊，不能相加。依新取得的完整原文，92 筆配方包含名稱帶 Ceramide 的成分；保留 NP、AP、EOP 等實際名稱與原文濃度註記。

另新增 174 條精確 `CONTAINS` 關係：甘油 171、Hyaluronic Acid 3。僅在來源成分項目與目錄名稱完全相符、且沒有既存同名關係時新增。未將 Sodium Hyaluronate、Ceramide NP 等衍生／細分類型改名成通用詞，也未刪除或改寫既有關係。本次沒有新增通用 Ceramide 關係。

## 來源與辨識方式

來源為 OLIVE YOUNG 商品頁自己的公開 Ingredients 揭露，屬零售商配方資料，並非療效或醫療審查。例：

- [PHYSIOGEL DMT Intensive Facial Cream，GA210000201](https://global.oliveyoung.com/product/detail?prdtNo=GA210000201)
- [COSRX 商品 GA210000530](https://global.oliveyoung.com/product/detail?prdtNo=GA210000530)

商品頁以公開 `POST /product/description-info` 讀取 `prdtNo`。只接受回傳同 SKU、唯一的 `prdtNotcItemCode=045`、標題為 `Ingredients` 的 `itemCont`，不採用導覽列、熱門成分或商品名稱推斷配方。來源頁 SKU 必須與 `OLIVEYOUNG-GA…` 商品 SKU 一致。

每筆保留來源頁、來源 API 路徑、欄位、SKU、查核時間、原文及 SHA-256。配方可能因市場或改版而不同，本批只反映該次查核取得的零售商揭露。組合包、多段配方、未解釋星號等不直接升級成完整清單。

### 寫入欄位

- 所有 288 筆：`ingredients_disclosure_*` 保存原始揭露及稽核資訊。
- 229 筆單一配方：`ingredients_inci`、`ingredients_source_url`、`ingredients_checked_at`、`ingredients_evidence_level`、`ingredients_source_sha256`、`ingredients_reviewed_by`。
- 59 筆待複核：只新增原文欄位，保留原有完整成分及其來源欄位。
- `ingredients_reviewed_by` 是來源查核流程識別，沒有填寫虛構的人名或 AI 審核者；亦未將資料標成醫療驗證。
- `ingredients_source_revision` 用於交易鎖定與競態檢查。

## 尚待補齊

來源擷取遇到 ReadTimeout 後立即停止，沒有重試。尚有 1,298 筆未在本批完成完整配方核對：

| 原因 | 商品數 | 後續處理 |
|---|---:|---|
| 來源逾時後未擷取 | 1,223 | 網站可用後另開有界批次核對 |
| 缺少對應來源或 SKU 與來源不一致 | 14 | 先修正來源身分，不能套用其他 SKU 配方 |
| 來源缺少唯一明確的 Ingredients 欄位 | 2 | 查商品包裝或品牌原始來源 |
| 已取原文，但多款配方或註記仍需釐清 | 59 | 按品項／規格拆分並人工複核 |

這不表示 1,298 筆全都沒有既有成分，只表示尚未完成這次來源核對。逐項 SKU 與原因見 `data/product_review/ingredient-sources-20261203/pending.json`。

## 驗證與交接

- 8 項離線檢查通過，包含來源 SKU、非配方欄位排除、數字化學名稱、衍生物名稱保留、多配方／星號隔離與篡改拒絕。
- 寫前確認 288 個唯一商品與 3 個唯一目錄成分節點。
- 單一交易鎖定商品後比較完整寫入欄位基線；任何不一致即回滾。
- 寫入後同交易逐欄比較，再由獨立唯讀交易核對已提交欄位與 174 條新增關係。
- 批次：`product-ingredient-sources-20261203`。
- Patch SHA-256：`a995a406b0f28554b56edaf2d0d30118a29a6992f6fb06350cf75bd5ab3bad95`。
- 提交時間：2026-12-03 17:06:32（Asia/Taipei）。
- 更新前欄位、更新後結果、來源回應與收據存於工作區 `ops/archive/product-ingredient-sources-20261203/`；未保存憑證。
- 可移交 patch、統計、待補清單與不含私有路徑的收據在 `data/product_review/ingredient-sources-20261203/`。

`apply_product_source_patch.py` 預設僅唯讀 preflight；寫入須明確帶 patch 指紋、獨立備份位置與 `--apply`。已執行批次拒絕重播。若需復原，先比對當前資料與封存的更新後欄位，僅回復本批欄位並移除封存識別的新增關係；不得覆蓋後續他人更新。
