# 訓練環境遷移狀態

2026-12-06：獨立環境已於前一階段建立，48 個套件版本與 pip check 通過，七項 CPU 離線驗收通過；尚未切換訓練入口，未驗收 GPU／實際訓練。此次只補上直接依賴 `requirements.in` 與遷移說明，原本完整鎖定檔與安裝器核准雜湊不變。

實際環境：`/mnt/goodagents/blink-runtime/envs/training-py311-rocm64-pillow13-filelock433`。

部署證據為該目錄的 `installation-record.json` 與 `cpu-acceptance-20261206/result.json`。`profile.json` 保留建立時的準備規格與待核對事項，不能將其中 `prepared_not_installed` 當成目前主機狀態，也不能用本狀態說明取代實際部署證據。已通過項目無相關改動不要重跑。

完整的資料保留、照片環境分離、啟用與回退條件見 `../../SECURITY_MIGRATION.md`。現有環境不要再跑安裝器；它刻意拒絕已存在的目標。
