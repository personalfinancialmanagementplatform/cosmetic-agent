# 訓練與照片服務修補遷移計畫

更新：2026-12-06。這份計畫只準備設定，未切換服務。兩種工作必須使用不同環境與鎖定檔。

## 依賴變動

| 項目 | 訓練候選環境 | 照片候選環境 |
| --- | --- | --- |
| Python | 獨立 CPython 3.11.18 | 獨立 CPython 3.11.18 |
| Pillow | 12.3.0 → 13.0.0 | 保留 13.0.0 |
| filelock | 4.1.0 → 4.3.3 | 4.2.10 → 4.3.3 |
| Torch | 保留 2.8.0+rocm6.4 | 保留 2.13.0+rocm7.1 |
| torchvision | 保留 0.23.0+rocm6.4 | 保留 0.28.0+rocm7.1 |
| Triton | pytorch-triton-rocm 3.4.0 | triton-rocm 3.7.1 |
| transformers | 保留 5.20.0 | 保留 5.23.0 |
| pyarrow | 保留 25.0.1 | 原照片清單無此依賴，不另加 |
| numpy | 保留 2.2.6 | 保留 2.2.6 |
| 完整套件數 | 48 | 45（42 個 Python 套件及 3 個原生套件） |

ROCm 版本在此指既有 wheel 的編譯組合，不代表修改主機驅動或 ROCm 安裝。保留 Torch 不表示其其他安全問題已解決。

訓練使用 `training-profiles/py311-rocm64/requirements.in` 與同目錄 `requirements.lock`、`sources.lock`。照片使用 `photo-profiles/py311-rocm71-filelock433/requirements.in` 與同目錄完整 `requirements.lock`。`requirements.in` 是直接依賴清單，實際安裝必須使用完整雜湊鎖定檔。`sources.lock` 僅供取得並核對安裝檔，不能直接交給 pip install；帶 URL 的需求可能繞過僅使用本機索引的意圖。

## 訓練遷移

1. 沿用已建立的 `/mnt/goodagents/blink-runtime/envs/training-py311-rocm64-pillow13-filelock433`，不要再次執行建立環境的安裝器。先前安裝及七項 CPU 離線驗收已通過，本次不重跑。實際安裝紀錄是該環境的 `installation-record.json` 與 `cpu-acceptance-20261206/result.json`；profile.json 是建立時的規格，不代表目前服務狀態。
2. 新環境依賴持久的 `/mnt/goodagents/blink-runtime/envs/blink-backend/bin/python3.11` 基底直譯器，但不共用 FastAPI 的 site-packages。不得刪除基底或在基底環境安裝套件。
3. 未來啟用前核對真正的訓練入口、原環境、資料清單與 checkpoint 路徑。新工作明確指定新環境的 Python，不更改全域 Python、舊環境或正在執行的工作。
4. 使用獨立且權限受控的快取與輸出目錄，沿用已核對的 NFS 權限策略。不要繼承舊 PYTHONPATH、其他環境的 site-packages 或廣泛放寬 NFS 權限。
5. Pillow 更新可能影響解碼後雜湊、裁切或 resize 結果。七項既有 CPU 檢查不等於舊資料集完全等價；不得自動重建 split、改寫 Parquet、覆蓋 checkpoint 或歷史樣本。需要比較時使用固定小樣本與新輸出，保留來源位元組。
6. 真正的訓練／GPU 驗收與啟用另行授權，屆時先限定工作、請求數、逾時及停止條件；不能以本次依賴核對代替。回退只調整未來工作的入口，保留此次輸出與舊環境，不終止既有工作。

## 照片安裝檔準備結果（2026-12-06）

學校端獨立目錄 `/mnt/goodagents/blink-runtime/src/photo-py311-rocm71-prep-20261206` 已保存全部 45 個 wheel（6.24 GB），逐檔 SHA256、實際主機 tags／Python 條件與三個原生 METADATA 綁定通過；71 項有效相依符合。全部來自既有快取，沒有重新下載或安裝。先前 Torch 證據的抄錄錯誤已修正，完整 wheel 與既有安裝 METADATA 一致；只補驗原先失敗項目，未重跑已通過套件檢查。

Python 3.11.18、Linux x86_64、glibc 2.35、NFS 映射／空間與新目標不存在已確認；舊照片 PID 62136／start ticks 9293940 在結束時仍一致。候選與現況只差 filelock 4.2.10 → 4.3.3。主機 ROCm 路徑 6.4.3 與既有 wheel 的 7.1 編譯標籤不同，本次沒有動態連結／GPU 驗收，不將此視為已通過的執行相容性。NFS 0700 也不代表可隔離其他映射到同 UID 的客戶端。

以下是遷移關卡；其中第 1–3 項已完成這次準備階段核對，證據分別在 `preflight.json`、`download-result.json`、`completion-result.json`。安裝前若主機、檔案、程序或權限證據過期／變動，需針對變動重新檢查；勿為進度回覆重跑。不覆寫早期失敗 `stage-result.json`。後續安裝、CPU 整合、模型驗收及切換仍未完成／未授權。

## 照片獨立環境安裝結果（2026-12-06）

使用者另行授權後，候選 `qwen3-vl-photo-secure-t213-r71-filelock433` 已單次安裝成功（226.352秒），45項精確版本與 pip check 通過。六項單次 CPU 驗收1.259秒通過：JPEG／PNG／WebP、EXIF、非法輸入、透明／動畫拒絕、手動確認契約、filelock競爭與釋放。只使用合成圖片，封鎖模型框架與網路；未啟動HTTP服務或模型。

原照片PID62136/start ticks9293940與完整命令不變；原環境filelock仍4.2.10，新環境4.3.3。不重跑已通過測試，不再次建立候選環境。安裝及CPU證據在候選目錄 `installation-record.json`、`cpu-acceptance-20261206/result.json`。以下遷移關卡第4項安裝與第5項本次涵蓋的CPU檢查已完成，後續尚缺原生執行相容性／受控模型驗收及切換，須另行授權；本次未改原環境、GPU或重啟。

## 照片服務遷移

候選目錄：`/mnt/goodagents/blink-runtime/envs/qwen3-vl-photo-secure-t213-r71-filelock433`。目前服務環境與 active pointer 保持原樣。

1. 安裝前，唯讀核對實際照片程序的 Python、套件清單、來源版本、模型路徑、參數與 active receipt。候選基線來自既有鎖定檔，不是本次重新讀取的線上套件清單；若有差異先停下調查。
2. 三個原生套件的相依資料已補齊，完整 45 套件共 71 項有效宣告均符合候選版本。torchvision／triton-rocm 使用官方 sidecar 並驗證官方 metadata SHA；Torch 因 sidecar 404 且下載端不支援 Range，改用既有照片環境的 METADATA（唯讀、沒有匯入 Torch）。這是相依宣告核對，不代表完整 wheel 來源或執行驗收；安裝前仍須驗證完整 wheel SHA 並比對三份原生 METADATA。
3. 在獨立私人 wheelhouse 準備並驗證全部 45 個安裝檔、Python/glibc 相容性與來源證據。Torch wheel 雜湊沿用先前 HTTPS 下載的實測值，原索引未提供官方 wheel SHA；不能把它寫成此次重新下載驗證或官方發布的 SHA。
4. 使用新增的 `install_photo_py311_rocm71.py`，預設僅檢查；操作說明見照片 profile README。它復用既有隔離、NFS 權限、雜湊及 staging 流程，明確選擇才安裝到固定的新目錄，拒絕既有目標、source build、網路解析、自動重試與 GPU 探測。安裝後只有 distribution metadata 與 pip check；不自動執行照片 CPU／模型驗收，也不生成 runtime-ready。11 項新增離線檢查已通過，真實照片環境尚未安裝。不要直接套用下列舊安裝器。
5. 未來 CPU 驗收應針對照片入口的格式拒絕、EXIF、尺寸限制、圖片前處理與鎖定失敗處理，使用合成圖與隔離模型的檢查；不重跑已通過的共同底層項目。不能匯入會載入模型的入口來假裝離線檢查。
6. 真正切換需另外安排一次受控維護窗口：確認無進行中請求、保存原啟動紀錄，使用現有管理入口的程序身分核對與正常停止流程。保留目前 `qwen-photo-serving-20261204-single-warm-v4` 來源、8025、模型與參數；不要退回管理腳本中的舊來源預設。不能同時啟動第二個佔用 GPU 的照片服務。
7. 單次暖機／模型驗收與切換需明確授權；CPU 通過不可冒充 `runtime-ready.json`。失敗、逾時或無回應即停止，不循環重啟或自行調整 GPU。回退必須先確認候選程序確實停止，再依保存的身分紀錄處理，不能雙開；這份文件本身不授權重啟或回退操作。

## 不可直接沿用的安裝入口

- `install_photo_gpu_runtime.py`：會自動執行 GPU 測試，不適用本次準備或無 GPU 安裝。
- `install_training_from_cache.py`：綁定舊照片鎖定檔且包含 GPU 測試，不是這次訓練 48 套件的入口。
- `install_training_py311_rocm64.py`：只接受既有訓練 48 套件與指定雜湊，不能拿來安裝照片 45 套件。

不要為讓 GitHub 告警消失而覆寫舊 Python 3.10 的鎖定檔或修改安裝器核准雜湊。新設定尚未合併或啟用，舊環境、舊依賴與安全告警的處理仍需逐項追蹤；本文件不代表全部 Security 問題已結案。

## 切換前唯讀核對（2026-12-06）

已完成靜態 ELF／C++ 需求及現有控制器流程核對；未切換、匯入 Torch 或動 GPU。尚缺驗收紀錄接線、照片維護排空、失敗候選清理及明確授權的原生／模型驗收；不要直接執行 start --activate。完整證據限制、固定路徑與安全回退分支見 [PHOTO_CUTOVER_PLAN.md](PHOTO_CUTOVER_PLAN.md)。

## 照片控制流程補齊（2026-12-06，本機未套用）

已在既有控制器與照片服務加入 protocol2 維護排空、綁定當次啟動的 schema2 runtime-ready、單次停止／啟動／回退及未知狀態阻擋。28項新增離線情境通過；未重跑先前安裝與CPU驗收。容器資產核對工具也支援新格式。完整步驟與停止條件見 [PHOTO_CUTOVER_PLAN.md](PHOTO_CUTOVER_PLAN.md)，取代上節「程式尚未補齊」的狀態。

學校正在運行的舊版尚無 protocol2，因此首次部署仍需獨立維護安排，不能直接以新版 drain 假裝已關閉舊服務接收。沒有遠端套用、GPU、模型測試、服務切換或重啟；安全告警不因本機流程完成就視為全部結案。
