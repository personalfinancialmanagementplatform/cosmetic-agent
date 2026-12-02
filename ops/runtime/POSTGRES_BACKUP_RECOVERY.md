# 會員資料異地備援與還原作業

2026-12-01 現況：目前遠端 `blinkai` 的 `users`、`password_credentials`、`skin_records`、`auth_sessions` 均為 0 筆。使用者確認先前曾有檔案遺失。空庫備份無法找回先前會員與報告；新增備援保護的是之後的資料。歷史資料復原仍須取得事前備份或原始資料來源，不能用建立測試會員冒充復原。

本次新增工具、離線測試與操作流程。**尚未建立雲端資料庫、備份排程、異地儲存或真實還原演練，未上傳任何會員資料。**

## 建議部署

| 層次 | 放置位置 | 用途 | 建議保留政策（待配置） |
|---|---|---|---|
| 正式 PostgreSQL | 獨立於學校 GPU 容器的託管 PostgreSQL | 保存會員、登入憑證、膚況紀錄 | 依正式方案配置 |
| 時間點還原（PITR） | 託管平台備份服務 | 回到誤刪／故障前的時間點 | 先以 7 天為規劃目標，確認方案與費用 |
| 加密邏輯備份 | 不同帳戶或供應商的物件儲存 | 容器、主資料庫或平台帳號故障時可重建 | 7 份日備份、4 份週備份、3 份月備份 |
| 私鑰與應用設定 | 獨立的團隊密碼庫／秘密管理服務 | 解密備份、恢復 OAuth 與應用設定 | 版本保存、管理者交接 |
| 還原演練 | 獨立測試 PostgreSQL | 證明備份能真正還原且包含資料 | 每週一次、每次 DB 大版本升級後 |

可評估 Supabase 等託管 PostgreSQL，但需先確認團隊帳號、費用、地域及 PITR 方案；不可把「提供日備份」當成「已開啟時間點還原」。[Supabase 備份文件](https://supabase.com/docs/guides/platform/backups)

`pg_dump` 是邏輯快照，不能單獨提供 PITR；PostgreSQL 時間點還原依賴基礎備份及連續 WAL 封存。每日快照在最壞情況可能損失接近一天的新資料，PITR 的實際復原點則以設定及最近可用 WAL 為準。[PostgreSQL 官方文件](https://www.postgresql.org/docs/current/continuous-archiving.html)

物件儲存應開啟版本保留／不可變保留，備份寫入憑證不給刪除歷史版本權限；正式應用程式不應持有備份儲存的管理權限。照片檔、Neo4j、OAuth 設定不包含在 PostgreSQL dump，必須各自備份；備份 PostgreSQL 不代表整個平台都已備妥。

## 工具邊界

`postgres-backup.py` 僅使用 Python 標準函式庫與既有 `pg_dump`、`pg_restore`、`psql`、`age` 執行檔。沒有 GPU／模型呼叫，不啟動服務、不自動重試、不安裝工具、不上傳檔案、不自動刪除歷史備份。

- 備份連線由程序環境變數 `DATABASE_URL` 注入，沿用正式 `cosmetic-agent/.env` 的設定；不另建第二份後端 `.env`。不得把連線字串直接寫進命令列、Git、排程日誌或聊天。
- 憑證只傳到子程序環境，不放進 argv；不輸出工具 stderr，以免驅動把連線資訊印出。
- 預設整體工作上限 300 秒、連線逾時 5 秒、鎖等待 5 秒。逾時回傳失敗，不自動補跑。還原後暫存庫清理另有 10 秒上限。
- 產物目錄需為 `0700`，加密檔與 manifest 為 `0600`。明文 dump 只存在權限受限的暫存目錄，成功或失敗均清理；這不等於磁碟安全抹除，因此執行主機也應使用磁碟加密。
- 備份採 custom-format `pg_dump`，再以 **age 公開收件者金鑰**加密；私鑰不要放在備份產生主機或備份儲存桶。
- manifest 記錄加密檔與解密後 dump 的 SHA256，不含資料庫密碼。加密檔與 manifest 是一組，需一起保存。
- manifest 初始明確標示 `restore_verified: false`、`offsite_uploaded: false`。檔案存在、SHA 正確、`pg_restore --list` 成功，都不代表已完成還原演練。
- 本工具不備份叢集角色／全域權限；還原使用 `--no-owner --no-privileges`，正式重建時要由受控遷移／設定管理重建角色與最小權限。

## 建立加密備份

先由維運人員在受保護位置建立並妥善保存 age 私鑰，將對應公開收件者提供給備份程序。備份目的地與收件者尚未設定時，不應把工作回報為「異地備份啟用」。

以下命令只顯示公開收件者與輸出路徑；由受控 runner 注入 `DATABASE_URL`：

```sh
python3 ops/runtime/postgres-backup.py --timeout 300 backup \
  --output-dir /private-backups/blink-postgres \
  --recipient age1REPLACE_WITH_PUBLIC_RECIPIENT
```

若現有 runner 尚未載入 canonical `.env`，可用既有後端 Python 的 `python-dotenv` 在記憶體讀取 `cosmetic-agent/.env`，只將 `DATABASE_URL` 放入備份子程序環境；不得 `echo`、列印完整環境或把 URL 插進 argv。範例中的 `age1REPLACE...` 是占位字串，必須換成有效公開金鑰，否則加密會失敗並回傳非零退出碼。

輸出成功僅代表**本機加密備份**完成。部署異地排程時，還需逐項驗證：

1. 將 `.dump.age` 和同名 `.json` 上傳到已核准的獨立物件儲存。
2. 從該物件儲存下載到不同的驗證機，核對 manifest 中的 SHA256。
3. 使用下節工具執行真正還原。
4. 留存執行時間、備份時間、物件版本、SHA、驗證結果與表筆數。日誌不可包含會員明細、連線字串或私鑰。
5. 監控最後成功備份／異地驗證時間與失敗退出碼；不要只監控排程「有執行」。保留舊的成功版本，失敗產物不得覆蓋它。

## 真正還原驗證

**只使用自有、可信來源的備份與專用測試 PostgreSQL**。PostgreSQL 備份可包含會執行的 SQL，不能把不明來源的 dump 交給正式管理員帳號還原。

測試 PostgreSQL 必須與正式系統隔離；不要以 SSH 轉接正式 PostgreSQL 充當測試服務。工具要求驗證 URL 指向明確 loopback IP（`127.0.0.1`／`::1`）且非 `5432` 埠，例如專用測試容器映射 `55432`。這只是避免誤用的檢查，不會替你建立隔離環境或證明埠後方一定是測試庫。

由 runner 注入 `BACKUP_VERIFY_ADMIN_URL`（權限只限專用測試叢集），私鑰檔案設為 `0600`：

```sh
python3 ops/runtime/postgres-backup.py --timeout 300 verify \
  --archive /private-backups/blink-postgres/EXACT_NAME.dump.age \
  --manifest /private-backups/blink-postgres/EXACT_NAME.json \
  --identity /private-keys/backup-age-identity.txt \
  --minimum-users 1
```

流程為：加密檔雜湊 → 解密後雜湊 → 建立唯一 `blink_restore_verify_<uuid>` 暫存庫 → 單一交易 `pg_restore` → 查詢四張核心表筆數 → 刪除本次建立的暫存庫。沒有 `--clean`、不還原到既有庫，也不修改正式會員資料。

預設會員數至少為 1；本次事故中的空會員庫將回報失敗，不能把「空庫能還原」誤當成歷史會員已復原。全新專案確實允許空庫時，可明確指定 `--minimum-users 0`，並記錄該批備份是空基線。正式演練應提高門檻至已知會員數下限，另加業務資料完整性驗收；四表計數不等於所有功能已驗收。

若暫存庫清理失敗，工具回報 `scratch_database_cleanup_failed:<唯一庫名>`，由維運人員核對後清理該庫；不得以模糊名稱批次刪庫。實際災難復原應還原到新正式實例、核對資料與應用權限、切換連線，保留舊庫作回復用途。

## 離線驗證與尚待辦理

已完成純 mock 測試 8 項，包含不洩露 argv 憑證、加密失敗不留下明文產物、SHA 錯誤阻擋、限制驗證位置、真實還原指令流程、還原失敗清理與空庫門檻。測試以假的 subprocess runner 運作，沒有連資料庫、啟動容器或呼叫模型。

```sh
python3 ops/runtime/test_postgres_backup.py
```

尚待：團隊選定雲端 PostgreSQL／儲存帳戶與方案、建立金鑰及最小權限、設定排程與失敗通知、第一次真實加密備份、從異地下載後的真實隔離還原驗證，以及原有會員資料的歷史備份復原。完成前不得宣稱已具備正式異地備援。
