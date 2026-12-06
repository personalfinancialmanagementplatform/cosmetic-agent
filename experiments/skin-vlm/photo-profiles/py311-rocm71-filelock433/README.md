# 照片服務修補候選設定

狀態（2026-12-06）：學校獨立候選環境已安裝，六項 CPU 離線驗收通過；未切換現行服務。完整遷移條件見 `../../SECURITY_MIGRATION.md`。

- `requirements.in`：12 項直接依賴，原生套件也明確列出。
- `requirements.lock`：完整 45 個套件，Linux x86_64 / CPython 3.11，固定版本與 SHA256；未完成安裝前條件前不要執行。
- `python.lock`、`native.lock`：完整鎖定檔的 42／3 套件拆分，供審查；不要混用訓練環境的 ROCm 6.4 原生套件。
- `sources.lock`：安裝檔來源與雜湊，僅供下載工具使用。
- `native-sources.lock`：原照片 ROCm 7.1 來源鎖定檔的原樣副本，保留雜湊來源註記。
- `profile.json`：基線與候選檔案雜湊、唯一版本變更及尚未完成的條件。
- `dependency-metadata.json`：45 個套件的相依宣告及來源，含三個原生套件。

相對既有照片設定，唯一版本變更為 filelock 4.2.10 → 4.3.3。Pillow 13、Torch、ROCm wheel 組合及其餘套件保持原版本。

2026-12-06 學校端準備完成：45 個 wheel 共 6,242,457,173 bytes，從既有快取複製到獨立 wheelhouse，完整 SHA256、主機 wheel tags、Requires-Python、71 項有效相依及三個原生 METADATA 綁定均已核對。沒有安裝、啟動或模型驗收。Torch 的先前 METADATA SHA 與選配相依抄錄錯誤已依完整 wheel 修正；wheel 與既有安裝的 METADATA 相同，版本及 wheel 雜湊未改。原始失敗紀錄保留，只補驗失敗的綁定項目。

學校準備目錄為 `/mnt/goodagents/blink-runtime/src/photo-py311-rocm71-prep-20261206`，結果見 `completion-result.json`，逐檔證據見 `download-result.json`、主機證據見 `preflight.json`。`profile.json` 的 validation/pending 保留建立時快照，不能拿來代替實際完成紀錄。主機 `/opt/rocm` 指向 6.4.3，照片既有 wheel 為 ROCm 7.1；本次不宣稱動態連結或 GPU 執行相容性通過。

## 安裝入口

從 `experiments/skin-vlm/` 執行：

```sh
python3 -B install_photo_py311_rocm71.py
```

預設只讀候選設定與相依宣告，不查學校端、不掃 GPU、不建立環境、不下載或匯入目標套件。執行此入口的 Python 需已有 `packaging` 或 pip 內附的 metadata parser；缺少時停止，不自行補安裝。

之後準備好完整、私人權限的 wheelhouse，可用 `--wheelhouse /實際路徑` 僅讀取 45 個 wheel，檢查雜湊、相依性及原生 METADATA 與本次紀錄是否一致。不能把訓練環境的 48 個 wheelhouse 當成照片版本。

`--check-host --python-version 3.11.18 --wheelhouse /實際路徑` 額外唯讀核對目前主機、持久儲存、檔案權限與新目標；應在未來核准的學校端準備階段使用。NFS 映射權限需要另外提供 `--nfs-owner-evidence /實際路徑`，紀錄必須綁定 **photo-py311-rocm71-filelock433**、同一目錄及有效時間，不能挪用訓練收據。

未來真正安裝還必須同時指定 `--install`、`--confirm-profile photo-py311-rocm71-filelock433`、`--host-reviewed`、明確的 Python 版本及完整 wheelhouse；這份文件不是執行授權。目標固定為新目錄 `qwen3-vl-photo-secure-t213-r71-filelock433`，不能覆寫目前照片環境。任一檢查失敗即停止，不自動重試或刪除失敗目錄。

入口只安裝依賴、執行 pip check 並核對完整版本清單；不啟動照片服務、不暖機、不執行模型測試、不切換 active pointer，也不產生 runtime-ready。照片 CPU 整合與模型驗收、服務切換是後續獨立步驟。

## 已安裝環境（2026-12-06，勿重複建立）

`/mnt/goodagents/blink-runtime/envs/qwen3-vl-photo-secure-t213-r71-filelock433` 已存在，45項鎖定版本與 pip check 通過；單次六項圖片處理／filelock CPU驗收1.259秒通過。安裝器拒絕已存在的目標是正常保護，不可刪除目標或略過檢查以重裝。實際證據為該目錄 `installation-record.json` 與 `cpu-acceptance-20261206/result.json`；profile仍保留建立時規格快照。

目前照片服務仍在原環境（filelock4.2.10），新環境是4.3.3；Pillow13與其餘版本保留。沒有GPU／HTTP服務／模型驗收或切換。後續先讀這些證據，不重跑已通過檢查。
