# 首次接管及舊版回退：控制器用法

2026-12-06：程式及17個新增離線情境完成，尚未部署或執行。學校端入口盤點與維護、單次模型啟動及可能一次回退仍需另行安排。不是一鍵部署授權。

## 控制器 Python 與 NFS 現場核對（同日後續）

控制器只使用標準函式庫，使用學校既有 `/usr/bin/python3`（3.10.12）；不要使用缺少 native pidfd 介面的 Conda 3.11.18。這不改系統 Python，也不改照片模型 Python。`prepare --python` 仍綁定原定獨立修補環境 `qwen3-vl-photo-secure-t213-r71-filelock433/bin/python`。

後續在新版本目錄使用 `/usr/bin/python3 -E -s -B <控制器絕對路徑> <既有動作及參數>`；`-E -s` 排除 Python 環境變數及使用者 site-packages，保留相鄰的已核對 helper 匯入。controller shebang 已改為系統 Python；所有非status動作在建立鎖檔／維護狀態前先拒絕缺少pidfd的直譯器。原完整程序身分、listener、idle及pidfd停止檢查均保留，不提供numeric PID／ctypes fallback。

實際已完成一次檢查：用系統Python在記憶體匯入新controller/lifecycle/bootstrap/admission，未執行main或模型服務；對檢查程序自身開pidfd並執行signal 0成功，沒有對服務發訊號。這證明此次呼叫權限可用，不是假稱真的停止／啟動驗收。

`verify_photo_control_host.py` 預設僅顯示直譯器介面；`--probe-self-pidfd` 才做上述自身檢查；`--probe-nfs` 才在現有runtime與pids父目錄下建立隨機私有暫存目錄，不碰正式控制鎖／admission鎖。兩種探測均需明確執行，不放進startup或每次CLI呼叫。

本次NFS4.2下已驗證系統控制器Python與候選照片Python的獨立程序：共享可並存、共享與排他互斥、排他互斥、descriptor關閉後可重新取得。兩個父目錄共7項成立，暫存檔皆清除。新檔UID映射65534、權限0600；沒有chown/chmod既有路徑或修改掛載。`local_lock=none`不是停用鎖；Linux NFS會將flock對應到伺服器的檔案鎖，實際本機跨程序結果仍須與跨主機驗證區分。[Linux flock 說明](https://man7.org/linux/man-pages/man2/flock.2.html)

此證據只涵蓋目前同一NFS client的不同程序。若另一台主機也操作同一套控制檔，需由具有該主機權限的人協調跨主機鎖檢查；不要宣稱本輪驗證了跨主機、NFS故障恢復或正式服務切換。此次兩項未遇管理員權限阻擋；正式入口與其他呼叫者盤點仍未完成。

9個新增離線情境通過；只修正Mac暫存目錄symlink造成的兩個fixture，單獨重驗該兩項。舊17/28/CPU套件未重跑。現場probe只執行一次，未安裝／切換／重啟，沒有health、照片請求或GPU命令。已有紀錄可用時不要重跑probe。

## 已完成的首次接管

既有 `manage-photo-model.py` 新增 `bootstrap --ingress-evidence <絕對路徑>`，之後仍用同一控制器的 prepare、stop、start、activate、rollback、resume。共用同一canonical控制鎖、identity、maintenance交易及失敗清理；新增 `photo_bootstrap.py` 只是Lifecycle的舊版相容分支，不是另一支服務啟動器或API。

- bootstrap本身不停止／啟動模型。它要求原active／完整程序身分相符、舊single-warm來源符合已審閱指紋、原安裝證據一致，再在外部入口已封鎖的前提下確認idle及8025沒有未結束的連線，寫入維護交易。
- 舊版來源綁定只排除其原本不存在的photo_admission.py；其他核心、直譯器、模型metadata及公開樣本照常綁定。候選仍完整核對既有新profile與CPU驗收，要求另一個source目錄及另一個環境，不能覆寫運行中的舊檔。
- 已審閱legacy指紋來自乾淨Git基線中的單次暖機服務，忽略註解／空行；實際遠端來源仍須匹配才接受。完整檔案雜湊另外保存，不能以註解無關為由放寬核心程式差異。
- 後續命令依maintenance中的mode自動選擇相容分支，不需要手改phase，也不因bootstrap存在而關閉protocol2的原有檢查。

## 入口暫停證據

`ops/runtime/photo-bootstrap-ingress.example.json` 是**不可直接使用**的空白範本；blocked等欄位預設false。只有操作者真正完成入口暫停／盤點後才填值，不能為讓程式通過而只改true。

證據必須是NFS持久路徑下的0600一般檔案、非symlink、最多64KiB。包含maintenance_id、當下host（hostname、kernel boot_id、PID namespace inode）、完整original_identity、操作者及有時區的verified_at，以及所有照片路徑的清單／暫停佐證。不得放密碼、圖片或cookie。

程式要求所有入口、學校直連者與自動恢復者已暫停，紀錄不超過15分鐘；每個後續動作都再查。過期會停止繼續，但不會自動解封。若需要延長窗口，必須先重新確認外部封鎖仍成立，再原子更新同一檔案的確認時間／佐證；maintenance_id、主機、原程序及路徑清單不能偷偷變更。這是**人工暫停紀錄的核對**，不是程式已設定Cloudflare、防火牆或SSH的證明。

另外讀取同namespace的8025 TCP狀態，除了LISTEN／TIME-WAIT外仍有連線就拒絕排空。檢查PID身分、listener及舊版ready=true、failed=false、warmup_complete=true、busy=false。只看busy=false或瀏覽器逾時仍不夠。

## 維護順序（尚未執行）

1. 完整盤點並實際暫停所有照片入口，保留聊天8002及其他服務，保存原設定與有效入口證據。先核對NFS鎖與主機條件。同步完整新來源及相鄰controller、photo_lifecycle.py、photo_bootstrap.py；不要只有一支腳本。
2. 使用新控制器 `bootstrap --ingress-evidence <已核對證據路徑> --wait 60`；它只建立／排空維護，不啟動模型。失敗就保留外部封鎖，不能直接跳到stop。
3. `prepare --source <完整新來源目錄> --python <已安裝候選環境/bin/python>`，核對候選後才執行一次stop。停止失敗不再送訊號。
4. 只有已授權GPU工作時才用 `start --allow-model-start --wait 180`；沿用既有單次probe及單次暖機。成功後由同一程序證據產生runtime-ready，再activate；也可在該次start明確加--activate。不另送照片。
5. resume重新核對程序、啟用紀錄及有效外部證據。成功會保留external_release_required，提醒操作者只恢復本次暫停的照片路徑；程式不會自動恢復SSH或放寬防火牆。

不要使用start-mi300x-models.sh替代此流程；該總啟動器的照片呼叫契約仍舊，本次未改它，也沒有啟動其他模型。

## 退回舊版

- 原程序未停：rollback只取消切換；核對原程序後resume，不載入模型。
- 原程序已停但候選未啟動，或候選已確認清理：授權後使用既有 `rollback --allow-model-start --wait 180`，最多恢復舊模型一次。候選未知／忙碌／連線未排空時不另開舊版。
- 相容分支檢查舊版真正提供的ready／failed／warmup_complete／busy及新程序PID與listener，不要求舊版提供不存在的protocol2/health nonce。
- 回退紀錄標記 `kind=legacy-rollback`、`admission_protocol=1`、`health_nonce_verified=false`，保存新的程序身分與controller attempt ID，**不假裝完成新版nonce握手**。原active原文恢復，但原PID檔不還原；舊環境runtime-ready不偽造更新。
- 暖機失敗／逾時／身分不明即停在rollback_failed，嘗試旗標保留；禁止自動或再次回退。外部入口保持封鎖，直到實際核對後resume及人工恢復照片入口。

## 本次驗證與未執行項目

只執行新增17個情境：入口證據／權限／期限／主機與清單、防止覆寫舊來源、忙碌及TCP排空、首次成功啟用、停止前取消、候選前回退、候選後回退、舊版暖機失敗／逾時、身分與證據限制、CLI接線及legacy來源指紋。使用暫存檔與假程序，沿用離線防護，禁止socket／subprocess／signals／模型框架，30秒上限。

首批16項中15項通過，一項測試錯用舊的固定nonce而非bootstrap新產生的程序紀錄；更正fixture後只重驗該項。後續只加跑1項新逾時情境。沒有重跑先前28項或任何安裝／CPU／GPU／HTTP套件。這些不是學校端真實切換驗收。

剩下的是現場條件及套用：實際照片入口／旁路清單、當下主機與來源核對、外部暫停證據及明確維護窗口。程式缺口已補；未執行遠端連線、切換、重啟、GPU或模型請求。
