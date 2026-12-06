# 學校照片服務首次導入排空保護：維護步驟

**同日後續更新：首次接管及legacy回退程式已補齊，17項新增離線檢查通過。本文保留原先缺口盤點；執行介面及已完成狀態以 [PHOTO_BOOTSTRAP_USAGE.md](PHOTO_BOOTSTRAP_USAGE.md) 為準。外部入口仍未暫停，學校服務未套用。**

日期：2026-12-06。**狀態：計畫完成，首次接管仍有缺口，禁止直接執行切換。** 本次只閱讀原始碼、既有紀錄及 OpenSSH 官方說明，保存文件；沒有讀取線上程序、送健康／照片請求、修改轉送、重啟、模型／GPU操作或重跑測試。

## 1. 維護範圍與建議

只處理學校 `127.0.0.1:8025` 的照片服務，保留聊天／embedding 8002、FastAPI、Redis、其他模型及 GPU 設定。不是重開整台學校容器，也不是執行 start-all。

建議完成下面缺口後，在**同一個維護窗口**使用完整 protocol2 來源及已安裝的修補環境，只啟動候選一次並沿用唯一一次暖機驗收。避免先讓舊環境載入一次新服務，再換環境重載第二次。這是建議方案，不是本次授權；失敗時至多一次舊模型恢復及其暖機也須事先納入範圍。

既有28個離線情境只證明「原服務已具備protocol2」時的維護流程。首次從不支援排空的舊程式接管、以及退回該舊程式，尚未實作／驗收，不能把原流程當成可直接執行的首次部署入口。

## 2. 已確認的接線與限制

| 項目 | 原始碼／既有證據 | 維護含義 |
| --- | --- | --- |
| 網站照片入口 | `frontend/app/api/skin-photo/route.ts` 的 GET／POST／OPTIONS `/api/skin-photo`；模型端為 `/health`／`/analyze` | 沿用這組入口，不新增平行照片 API。 |
| 身分驗證 | Next照片代理先向FastAPI `/api/auth/session`查詢，再讀body、呼叫照片服務 | 只停照片轉送即可讓其他會員／聊天路由保留。 |
| 模型位址 | PHOTO_MODEL_BASE_URL 在模組載入時讀取，只允許loopback，預設8025 | 改.env不會即時停止既有程序的照片呼叫。 |
| 目前照片限流 | PhotoRequestGate是單Node程序的名額／頻率限制 | 沒有動態維護開關、跨程序排空狀態或管理API，不能把限流當維護。 |
| 功能旗標 | ENABLE_PHOTO_MODEL用在部分啟動及轉送腳本；照片POST本身不讀此旗標 | 把旗標改0不是即時關閉入口。 |
| 正式網域路由 | 既有正式env稽核仍未確認api.blinkai.tw的實際origin與照片path接線；photo-ingress.example.yml明註未部署 | Cloudflare正確設定位置／管理者仍待原交接確認，不能假定這台Mac就是正式後端。 |
| Mac照片轉送 | 過往紀錄為已認證SSH master上的8025 forward；socket路徑曾有不同版本 | 維護當下需讀實際master/PID/argv/forward/socket，不能直接照貼舊路徑。 |
| 學校舊服務 | 最近既有快照為single-warm-v4，未提供protocol2 | 本次沒有再次查主機，不把快照PID當作今天可直接發訊號的目標。 |
| 新控制器 | begin要求protocol2；source_binding要求photo_admission.py；rollback也要求protocol2 health及nonce | 原始舊版不符合，首次接管與legacy回退都不能直接沿用。 |

原模型快照：來源 `/mnt/goodagents/blink-runtime/src/qwen-photo-serving-20261204-single-warm-v4`，舊環境 `/mnt/goodagents/blink-runtime/envs/qwen3-vl-photo-secure-t213-r71`；候選環境加尾碼 `-filelock433`。模型路徑及8025保留。PID62136／start_ticks9293940僅是既有快照，操作前重新核對。

## 3. 怎麼暫停照片入口

### A. 網站入口：在真正接收照片的主機／閘道設定精準維護

1. 先確認所有實際入口：公開API、同源 `/api/skin-photo`、localhost、其他組員的前端主機。
2. 若現有入口閘道支援獨立路徑維護，暫停照片POST並回既有503格式；保留其他API及原有登入／CORS。要有明確的原設定備份、規則ID及撤回方法。這項能力目前未核實，不能直接套example或關掉整站。
3. 正式Cloudflare的規則只能覆蓋經過它的請求，不能取代本機／學校直接呼叫的阻擋。
4. 如果沒有這種既有閘道，不臨時假造 PHOTO_MAINTENANCE 環境變數。可先採B的照片專用傳輸封鎖；若還要求友善維護提示，再於既有Next照片路由補動態維護設定，另外安排必要的前端套用，不用新增API。

### B. 照片專用傳輸：只暫停已核對的8025轉送

OpenSSH提供對既有master的 `-O cancel`（指定forward）及 `-O forward`（恢復forward）；不使用 `-O exit`、Ctrl+C或重開整條SSH。[OpenSSH官方說明](https://man.openbsd.org/ssh.1#O)

操作規格（**未執行，也不是可直接貼的完整命令**）：

- 對每個已確認的呼叫主機，沿用其已認證、身分及權限核對過的ControlMaster，只取消原本指向學校8025的精確 `-L` 規格，保留8002及其他轉送。
- 控制客戶端需維持既有mux_args的防呆原則：不允許新登入fallback、不關閉host key檢查，不自動重試；socket消失就停止。不要直接執行整支mi300x-tunnel工具代替，它的遠端診斷會呼叫amd-smi／rocminfo。
- 若forward不屬於可控制的master、規格不明、另一程序仍佔用本機8025，就停止，不以kill SSH或改port代替。
- 取消forward不算排空證明。既有連線／已送入模型的工作可能仍在；即使連線中斷或客戶端逾時，也不能認定推論停止。
- 未來恢復時只補回原本存在且由此次取消的照片forward，不能順便啟動另一條SSH或其他模型服務。

這會讓經該轉送的Next照片入口收到上游不可用，沿用既有503；目前UI會顯示不可用，而不是新增的「維護中」畫面。尚在登入或body讀取的請求晚些送到照片upstream也無法建立新的連線。網站上的定期GET健康檢查不是照片推論，但同樣會看到不可用。

### C. 必須補齊的旁路與自動恢復盤點

- 所有其他電腦的SSH照片forward、學校容器內直接 `/analyze` 的腳本／Notebook／排程、其他代理，都必須列入並暫停送新照片。
- 核對有沒有會自動補回forward或自動重啟照片服務的守護／排程。維護期間必須避免它們重新打開入口；未經核對不停止任何程序。
- 若無法完整掌握呼叫者，請學校管理者提供能阻止新照片連線、保留管理核對能力及既有工作的暫時入口管制，先核對實際權限與復原方法。不假設容器root具有防火牆管理權，也不在未盤點的情況下寫iptables/nft規則。
- **無法證明所有新請求路徑被關閉就不進入停止模型階段。** 只關瀏覽器按鈕、只封公開網域或只看busy=false都不足夠。

## 4. 首次維護的階段與放行條件

以下僅是順序及驗收條件。首次接管入口未完成前，不給一鍵執行腳本，不手填maintenance phase或假造runtime-ready讓現有控制器通過。

| 階段 | 動作 | 放行條件／失敗時處理 |
| --- | --- | --- |
| 0 準備 | 完成第6節缺口；核對當下主機、掛載、來源、模型、Python、identity、listener及唯一操作人 | 不用既有快照PID發訊號；不知道就不維護。 |
| 1 保存回退資料 | 保存原active原文與雜湊、原identity、已部署controller/source清單、舊runtime-ready、候選安裝與CPU證據、照片forward清單及外部維護設定 | 權限受控，只存必要設定；不輸出.env、cookie、金鑰或上傳圖片。 |
| 2 暫停入口 | 執行第3節已核對的方法，包含所有旁路；保存關閉證據與維護時間 | 不動8002、FastAPI、Redis或其他GPU服務。取消失敗、有人自動補回入口即停止。 |
| 3 確認排空 | 在入口保持關閉下，核對學校8025已接收的連線／請求結束、已知原程序健康且busy=false | 舊版沒有admission lease，必須結合外部封鎖與連線／請求證據。管理health連線應分辨並結束。最多預先約定180秒等待；到期停止，不當成推論已結束，不送測試照片。 |
| 4 準備完整新版本 | 放入新的版本目錄：photo_service、photo_admission、原模型核心、投影修補、下載驗證程式、原已驗證公開暖機圖與授權；controller/helper相鄰部署 | 不覆寫原運行來源或venv；沿用已安裝候選，不重裝／重測45套件。核對新檔與既有證據，學校NFS鎖行為須另有針對性證據。可在維護前完成此階段以減少停機。 |
| 5 首次正常停止 | 由待完成的首次接管分支，沿用canonical控制鎖、完整PID身分及pidfd，持久記錄後只送一次SIGTERM | 確認舊PID已消失及8025已釋放。逾時不強制kill、不再送、不啟動候選。 |
| 6 單次候選啟動 | 外部入口仍關閉，新服務首次啟動前也須由受管流程寫入blocked維護狀態；使用已安裝新Python＋完整protocol2來源 | 先記錄嘗試，再執行既有單次GPU probe／模型載入／公開樣本暖機；此階段需明確GPU工作授權，不能視為本次可執行。 |
| 7 驗收及啟用 | 核對當次PID/nonce/8025、protocol2、model_ready、failed=false、warmup_complete、idle及maintenance；產生schema2證據、更新active | 重用同一次暖機結果，不另送一張照片。不確定就維持維護；不要把新服務的維護檔暫時刪掉來測。 |
| 8 恢復 | 受管resume通過後，先在外部入口仍封鎖下保存完成證據，再精確恢復本次取消的照片forward及入口規則 | 恢復後只核對配置與必要狀態；新的使用者照片功能驗收是另外一次授權，不順便重跑登入、聊天或照片測試。 |

180秒等待是控制端等待預算，不是GPU工作必定結束的保證。未來probe本身及模型readiness各有原本的上限，不能把整個停機窗口承諾為180秒。

## 5. 首次部署失敗時怎麼回退

**外部入口阻擋要保留到成功切換或舊版確認恢復。** 舊版不認新維護旗標，尤其不能因寫了blocked=true就以為舊模型不接收照片。

| 失敗點 | 回退規格 |
| --- | --- |
| 還沒停止舊服務 | 不重啟模型。核對原程序及入口恢復條件後，只撤回此次外部維護／forward變更；保存取消紀錄。 |
| 舊服務已停、候選尚未啟動 | 有原PID消失／埠空閒證據及明確回退授權，才由首次接管分支使用保存的舊source、Python、模型參數恢復一次。 |
| 候選程序已建立且終態明確 | 驗證本交易nonce、PID/命令/port；依已備妥的清理規則最多一次SIGTERM，確認退出後才恢復舊版。 |
| 候選啟動結果不明、無identity、busy、health無回應、OOM或逾時 | 維持入口封鎖、停止新增操作並交由管理者確認。沒有listener不代表沒有載入模型；不能直接啟動舊版造成雙開。 |
| 恢復舊版成功 | 用新PID/start ticks及原source/參數核對；確認舊版原有ready/failed/warmup_complete/busy契約。另存明確標為legacy回退的當次證據，不偽稱protocol2／nonce已驗證。只恢復原active內容，不恢復舊PID。 |
| 舊版也恢復失敗 | 保持維護，記錄一次回退已嘗試，不在新舊版本間循環重啟。 |

目前 `Lifecycle.rollback()` 會對舊版要求不存在的protocol2欄位，而且舊source缺photo_admission.py。因此第5節是**待實作的legacy回退規格**，不是現有rollback可直接執行的承諾。不得直接import低階launch/stop或手改state繞過它。

## 6. 還缺什麼，誰處理

| 缺口 | 負責範圍 | 下一步；不是本次已完成事項 |
| --- | --- | --- |
| 真正正式照片origin／路徑規則 | 先前已交接的Cloudflare／部署管理者 | 回覆照片路由實際主機、入口規則位置、能否只暫停照片；不需要傳金鑰。 |
| 完整呼叫端與forward／自動恢復清單 | 維護操作者＋使用該模型的組員；必要時學校管理者 | 唯讀盤點每個8025入口、直連客戶端與守護程式。若無完整隔離，不能安排停模型。 |
| 首次接管與legacy回退分支 | 專案程式維護者 | 沿用現有controller/identity/控制鎖與交易記錄，增加外部排空證據及一次性bootstrap，不新增平行API或另一套啟動器。只為新增分支寫必要離線檢查，舊28項不重跑。 |
| 首次部署與校方條件 | 維護操作者／學校管理者 | 新來源與相鄰controller/helper正式路徑、NFS排他鎖條件、可用pidfd、主機驅動套件對照；既有六項CPU驗收不能代替。 |
| 可實際切換的授權窗口 | 使用者／服務負責人 | 明確包含照片入口暫停、一次停止、一次候選啟動及暖機、失敗時最多一次舊版恢復及暖機。不包含全平台重啟或GPU設定修改。 |

補充：`start-mi300x-models.sh` 的照片分支仍用 `start --source/--python --wait 600`，與新controller的prepare階段／180秒限制不相容。首次維護不得走這支全模型腳本；也要確認沒有守護者使用它。若未來需要保留總啟動器，應另外修其照片呼叫契約，不直接放寬新控制器防護。

## 7. 接續順序與本次紀錄

先取得既有正式部署交接結果，盤點實際照片入口；同時可離線準備首次接管／legacy回退分支及精確的維護控制，不需要GPU。兩者補齊後，才安排部署與單次暖機窗口。

本次只新增這份維護文件與結果紀錄；沒有修改應用程式、env、入口規則、forward、active pointer或identity。沒有執行任何測試、安裝、健康請求、GPU工具、模型請求或服務操作。先前28個離線情境與6個CPU檢查只引用，不重跑。

原始碼依據：`frontend/app/api/skin-photo/route.ts`（8、95、156、186行）、`frontend/lib/photo-request-limits.ts`（17、32行）、`ops/runtime/photo_lifecycle.py`（88、100、140、283、301行）、`ops/runtime/manage-photo-model.py`（126行）、`ops/runtime/start-mi300x-models.sh`（143–146行）、`ops/runtime/mi300x-tunnel.py`（32–37行）。行號是本次本機快照，不代表學校已部署。

既有狀態依據：本機 `output/photo-pre-cutover-2026-12-06/`、`output/photo-lifecycle-fix-2026-12-06/` 與 `output/turn-runtime-repair-2026-12-06/production-env-audit.json`。舊工作區的api-registry／engineering-audit僅供架構原則參照，不能用舊路由清單覆蓋現在的程式碼。
