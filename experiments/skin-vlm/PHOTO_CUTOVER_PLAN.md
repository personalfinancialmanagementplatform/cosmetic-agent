# 照片服務切換、驗收與回退

更新：2026-12-06。本批程式只在本機乾淨工作樹完成，**未上傳／套用學校服務、未停止或啟動程序、未使用 GPU**。以下流程不是執行授權。先前安裝與六項 CPU 驗收沿用既有證據，不重跑。

## 1. 目前狀態與首次部署限制

已補齊既有 `manage-photo-model.py` 的維護交易、新版啟用紀錄、失敗候選清理及單次回退，輔助程式為同目錄 `photo_lifecycle.py`。照片服務沿用 `/analyze`、`/health` 及既有推論鎖；新增 `photo_admission.py`，沒有新 API、模型連線、前端或推論參數。

**學校端目前仍是 protocol 1／未提供 protocol 2 的舊程式，不能直接執行新版 drain。** 新控制器會拒絕，不以 `busy=false` 冒充已關閉接收。首次導入需另外核准維護窗口：由既有上游入口與直接呼叫者確實停止送照片、核對現有請求完成，再一次部署 protocol 2 服務及其必要暖機。這次不提供繞過排空的旗標，也沒有遠端修改或假造 bootstrap 成功。

必須同時保留完整服務版本（含 `photo_admission.py`、既有模型核心及已驗證的公開暖機圖／授權檔），以及相鄰的控制器與 `photo_lifecycle.py`。不能只複製單支控制器，也不能直接覆寫運行中來源。原版 source、venv、active 設定均保留供回退。

真正原生載入／GPU 暖機與首次 protocol 2 部署仍待授權。主機驅動套件對照、Linux/NFS 上的鎖定行為仍待部署前核對；本機暫存檔的鎖測試不等於學校 NFS 實測。

## 2. Torch／ROCm 唯讀相容性結果

| 核對項目 | 結果與限制 |
| --- | --- |
| 候選套件 | 沿用既有安裝紀錄：Python3.11.18、Torch2.13.0+rocm7.1、torchvision0.28.0+rocm7.1、triton-rocm3.7.1、Pillow13.0.0、filelock4.3.3；未重跑 pip check 或 CPU 驗收。 |
| Torch 編譯資料 | 唯讀 `torch/version.py`：ROCm7.1.1、HIP7.1.52802。沒有執行此模組或匯入 Torch。 |
| 原生編譯識別 | 新舊 libtorch_hip、libtorch_cpu、libtorch_python、libamdhip64、libhsa-runtime64 的 Build ID 全部相同。這是5個核心 ELF 的比較，不宣稱全部檔案逐位元重驗。 |
| C++ 符號版本 | 讀取前三個 libtorch 的 ELF 版本需求，共21個 GLIBCXX／CXXABI 名稱均由現行映射的 `/usr/lib/x86_64-linux-gnu/libstdc++.so.6.0.30` 提供。未檢查全部遞迴符號、延遲載入或實際重定位。 |
| 實際舊程序映射 | `/proc/62136/maps` 顯示 HIP、HSA、MIOpen、rocBLAS、libtorch_hip 由原照片環境 `torch/lib` 載入。主機 `/opt/rocm` 的6.4.3路徑不是這些映射的來源；不可直接視為7.1 wheel與6.4.3驅動衝突。 |
| HIP 載入名稱 | 直接路徑搜尋沒有 `libamdhip64.so.7` 檔名，但 `libamdhip64.so` 的 SONAME 正是 `libamdhip64.so.7`；新舊環境都有相同需求。單純搜尋檔名不是動態載入器，不據此新增 symlink 或宣稱缺庫。實際載入順序仍待受控執行驗收。 |
| 靜態工具限制 | MIOpen 的 `readelf -d -n` 回1、stderr空白，仍輸出動態段及 Build ID；保留結果，未重跑該讀取，不能寫成套件毀損或完整檢查通過。其餘尚未讀取檔案繼續只查動態段。 |
| 驅動識別 | `/sys/module/amdgpu/version` 為6.12.12，尚未對應到 AMD 發布套件版本。沒有讀取 GPU 裝置、執行 rocm-smi／amd-smi 或更動主機。 |

AMD 官方區分核心驅動與使用者空間 ROCm；7.1.1 文件列出驅動6.4.x可支援7.1.x使用者空間，但不能把容器 `/opt/rocm` 或模組字串直接代入該表。需要主機管理者提供實際驅動套件／主機版本對應，才可宣稱符合官方支援矩陣。[AMD 官方相容性表](https://rocm.docs.amd.com/projects/install-on-linux/en/docs-7.1.1/reference/user-kernel-space-compat-matrix.html)

## 3. 已核對的學校端舊版啟動流程（尚未更新）

控制器：`/mnt/goodagents/blink-runtime/src/qwen-photo-control-20261116-v4/manage-photo-model.py`。
其 SHA256 為 `4008ac5c06f7f761b124046f23c4a12d26b48621e909695c9b4053962861c680`，與乾淨工作樹中已閱讀版本相同。

1. 核對 NFS、讀 active pointer、取得控制器檔案鎖與 identity receipt。
2. 原程序還活著但 Python／source 不同時拒絕替換；不會原地換 venv。
3. 對新啟動設定模型路徑、loopback8025、離線HF、CPU執行緒；移除 PYTHONPATH／PYTHONHOME／LD_PRELOAD，重建以指定照片環境 torch/lib 優先的 LD_LIBRARY_PATH。
4. **現有 start 必定先執行一個 Torch GPU 可用性／型號檢查子程序**（上限180秒）。這不是純CPU操作，所以本次未執行控制器 start。
5. 啟動 photo_service.py，保存 PID／start ticks／完整命令；服務會載入模型並對既有公開樣本暖機一次。`single-warm-v4` 沒有暖機重試，失敗設 failed=true。
6. controller 輪詢 health 等待 ready（預設180秒；輪詢不是重送模型）。現有判斷先接受 ready=true，應在新流程同時要求 failed=false、warmup_complete=true、busy=false及身分一致。
7. 只有要求 --activate 時才讀 `runtime-ready.json`、驗證舊命名 profile `secure-rocm71` 並原子更新 active pointer。候選安裝 profile 是 `photo-py311-rocm71-filelock433`，需要明確且可追溯的映射，不能單純改字串繞過。

程式預設 source 仍是舊 `20261116-secure-v2`。切換與回退一律明確指定目前的 `qwen-photo-serving-20261204-single-warm-v4`，保留模型、參數與既有投影處理，不使用 start-all／install_photo_gpu_runtime.py／restart-production.sh。

`manage-photo-model.py status` 會開啟鎖檔並呼叫 health，不是嚴格的純檔案讀取；本次改讀 receipt、proc 與原始碼，沒有呼叫 status／health。

## 4. 固定切換範圍與備份清單

| 項目 | 已核對值 |
| --- | --- |
| 原環境 | `/mnt/goodagents/blink-runtime/envs/qwen3-vl-photo-secure-t213-r71` |
| 候選環境 | `/mnt/goodagents/blink-runtime/envs/qwen3-vl-photo-secure-t213-r71-filelock433` |
| 來源 | `/mnt/goodagents/blink-runtime/src/qwen-photo-serving-20261204-single-warm-v4` |
| 模型 | `/mnt/goodagents/models/qwen3-vl-4b-instruct`；adapter空白 |
| 服務 | canonical instance `photo-model`，僅 `127.0.0.1:8025` |
| 目前程序 | PID62136，start ticks9293940；只當此次快照，切換當下必須重新辨識 |
| 啟用設定 | `/mnt/goodagents/outputs/runtime/photo-model.active.json`，目前仍指原環境 |
| 程序身分 | `/mnt/goodagents/outputs/runtime/pids/photo-model.identity.json` |
| 原始日誌 | `/mnt/goodagents/outputs/runtime/logs/photo-model.log` |

未來維護開始前，以新0700目錄保存 active檔原始位元組與雜湊、原identity、控制器／source雜湊、舊runtime-ready、候選安裝及CPU證據、允許清單環境值與日誌起始位置。只保存必要設定，不能整包輸出程序環境或.env。舊identity只做稽核，不可在回退時覆寫新PID紀錄。

## 5. 新版維護流程（程式已備妥，尚未執行）

前提是原服務已具備 protocol 2。所有命令使用同一份新版控制器及現有 canonical identity/controller lock，固定 `127.0.0.1:8025`。不以其他 instance／port 雙開模型。每個階段失敗即停止；不把以下順序串成無條件執行的 shell 腳本。

| 階段 | 既有控制器動作 | 成功證據 |
| --- | --- | --- |
| 維護排空 | `drain --wait 60` | 先持久保存 blocked=true，再等待所有已獲准的模型端請求釋放共享鎖，並核對 PID、loopback 持有者及 idle。逾時維持關閉。 |
| 綁定候選 | `prepare --source <完整的新版來源目錄> --python /mnt/goodagents/blink-runtime/envs/qwen3-vl-photo-secure-t213-r71-filelock433/bin/python` | 原服務仍運行。核對45項安裝紀錄、完整鎖定檔及 wheel 雜湊記錄、六項既有 CPU 證據、未變動的 core/skin_vlm、來源／直譯器／模型 metadata／公開樣本雜湊。 |
| 停止原服務 | `stop` | 取得排他 admission lock；沿用 PID+start ticks+命令+loopback+pidfd。最多送一次 SIGTERM，必須確認退出與埠釋放。先持久記下停止嘗試，失敗不再送。 |
| 單次候選啟動 | `start --allow-model-start --wait 180` | 必須有明確 GPU 啟動授權。再次核對候選、舊 PID 已不存在、8025 空閒後，先記錄已嘗試，再執行原有 GPU probe／模型載入／單次暖機。沒有自動重試。 |
| 產生驗收紀錄 | start 成功時自動執行；必要時僅讀狀態的 `attest` | 同一次啟動的 nonce、PID身分、8025持有者、protocol2、model_ready=true、failed=false、warmup_complete=true、busy=false、maintenance=true 同時成立；不另送照片。 |
| 更新啟用設定 | `activate`，或已核准的 start 加 `--activate` | runtime-ready 的雜湊、來源／安裝證據、PID、nonce 都仍一致，才原子更新 active pointer。此步驟不開放流量。 |
| 恢復接收 | `resume` | 再驗 active／程序／驗收紀錄一致；保存完整交易到歷史目錄，最後解除 blocked。 |

`--allow-model-start` 只是避免意外操作的明確開關，不是使用者授權的替代品。rollback 需要啟動舊模型時也必須另外包含此開關及事先授權。`status` 仍會取得控制鎖及呼叫 health，不是純檔案唯讀工具。

照片入口的共享鎖涵蓋模型端已接受的整段請求，包括 body 讀取和推論。維護期間新的 POST 在讀取 body／碰模型前得到既有 `503 inference_unavailable`；現有 health 的 ready 變 false，但另有 model_ready 區分暖機狀態。這不是宣稱所有前端尚未送達模型的請求也已排空：晚到請求在維護期間會被拒絕，解除維護後才到達的請求則由新服務接收。若需要維護頁或取消前端等待，須沿用上游入口另行安排。

## 6. 啟用驗收與失敗回退紀錄

- `outputs/runtime/photo-model.maintenance.json` 保存原 active 原文、原程序、來源／安裝綁定、目前階段及單次嘗試旗標；損壞、無法讀取或不確定狀態都拒絕繼續。
- 新環境 `runtime-ready.json` 使用 schema2：記錄 profile、完整 binding、當次 identity、startup_nonce、暖機完成及驗收時間。CPU 安裝成功不會產生這份檔案；不能拷貝舊 receipt 充數。
- `outputs/runtime/photo-maintenance-history/<token>.json` 保存解除維護前的完整交易；blocked 的最後更新才開放流量。未完成／失敗交易保留在目前 maintenance 檔。
- 既有 `verify-container-rebuild.py` 兼容新紀錄與舊 secure-rocm71 格式，並把安裝／CPU／maintenance 證據納入資產清單。容器資產基線不是重新暖機驗收；原有 legacy 分支不移除。
- 安裝／CPU證據是既有的檔案紀錄，這次不重驗45個wheel或已安裝套件全部位元組；不能將 metadata 綁定誇大為偵測所有人工修改或主機入侵。

| 失敗狀況 | 程式行為及後續 |
| --- | --- |
| 原服務尚未停止 | `rollback` 只取消交易，不啟動模型。確認原程序健康後，另用 `resume` 恢復；不自動解除維護。 |
| 原服務正常停止逾時 | 不再送第二個訊號，不立即啟動候選。若稍後確定原 PID 消失、埠空閒，可在回退授權下處理完全相符的殘留 identity，再恢復原服務一次。 |
| 候選暖機明確失敗且已 idle | `cleanup-failed` 或 rollback 中的清理先核對歸屬及終態，最多一次正常 SIGTERM；確認程序與埠已釋放後才允許舊服務啟動。 |
| 候選已退出、identity 殘留 | 核對本交易 nonce/source/python/port，原 PID 不存在且8025空閒才清除。PID被重用、未知 listener 都拒絕處理。 |
| 候選尚未建立可追蹤 identity | 標記啟動已嘗試，禁止再次 start；無法確認子程序結果時要求人工查明，不因「沒有listener」就假定沒有載入模型。 |
| busy、啟動未完成、health無回應、OOM／逾時 | 停在維護狀態，不強制kill、不啟動舊模型造成雙開。須由管理者確認，不自動改參數重試。 |
| active 更新失敗 | 保留維護與候選身分；不再次 start。診斷檔案／紀錄問題，依授權選擇完成啟用或回退。 |
| 執行 `rollback --allow-model-start --wait 180` | 先核對舊來源及舊runtime-ready未變，再清理候選並確認釋放；舊環境只啟動一次。以新 nonce／PID 暖機成功後原子恢復原 active 原文，保存 rollback receipt，仍需 resume。 |
| 回退也失敗 | 保留 blocked=true 和 rollback_failed，拒絕第二次回退，不循環切換。 |

回退不還原舊 PID 檔。原 active 指標及原安裝驗收 metadata 保留，新的回退程序身分／暖機證據位於交易及其完成歷史檔。再次復原失敗或未知子程序的人工步驟不提供強制 kill 捷徑。

## 7. 本批離線檢查與限制

新增 `ops/runtime/test_photo_lifecycle_offline.py`：28個情境通過，使用暫存檔、實際本機 flock 及假程序／health；封鎖 socket、子程序、發訊號及模型框架匯入，30秒總上限。首批23項中22項通過、1項因乾淨下載沒有公開圖片測試檔失敗；改用合成 binding fixture 後只重驗該項，另執行5個新增情境，沒有重跑已通過測試。沒有使用真實圖片解碼或模型暖機。

舊 controller 的 PID 單元測試改為直接測原停止 primitive；舊 HTTP 測試 fixture 補暫存 admission 目錄，避免碰正式路徑。這兩份原有套件未執行；本批新案例覆蓋新增 maintenance 邊界。沒有執行容器重建工具的 pre/post、原生載入、學校 NFS 實測或既有安裝／CPU驗收。

上一階段學校唯讀證據：`readonly-evidence.json` SHA256 `b447e94bdedebcc6a46c9aa46018b9b5fe797d920f09dad22a0bb76a2281de2f`。本批結果與檔案雜湊另存本機 `output/photo-lifecycle-fix-2026-12-06/`；目前只完成程式及離線檢查，沒有線上啟用／回退成功的宣稱。
