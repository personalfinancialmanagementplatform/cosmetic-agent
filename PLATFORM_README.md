# BLINK AI 平台操作入口

目前正式架構是：Mac 執行 Next.js 前端與 FastAPI 後端，學校 MI300X
執行 embedding 與照片模型，模型 API 只透過 SSH loopback forwarding 存取。

## 日常操作

維護與診斷先使用離線模式：`bash ops/runtime/verify_platform.sh --offline`。
它不讀正式設定、不連線、不推論；exit 2 表示線上驗收尚未執行。
修復驗證 `bash ops/runtime/validate-platform.sh` 預設只有受限 mock，完整測試／build 留給 GitHub Actions 的手動 `extended_validation`；一般 push／PR 只執行輕量品質與隔離回歸。
下列 start／stop 是明確啟停操作，不能拿來反覆確認進度。GPU 安全限制見根目錄 `AGENTS.md`。

從專案根目錄執行：

```bash
BLINK_RUNTIME_ROLE=mac ./ops/runtime/start-production.sh
BLINK_RUNTIME_ROLE=mac ./ops/runtime/status-production.sh
BLINK_RUNTIME_ROLE=mac ./ops/runtime/stop-production.sh
```

目前服務：

| Port | 執行位置 | 用途 |
|---:|---|---|
| `3000` | Mac | Next.js 網站 |
| `8010` | Mac | FastAPI 後端 |
| `6389` | Mac | Redis admission、狀態與限流 |
| `8002` | MI300X，經 SSH 轉發到 Mac loopback | BGE-M3 embedding |
| `8025` | MI300X，經 SSH 轉發到 Mac loopback | Qwen 照片分析 |

TAIDE 與舊 router 預設停用。模型埠不可直接公開，也不要用臨時 uvicorn、vLLM
或背景指令繞過 `ops/runtime` 控制腳本。

## 文件來源

- 部署與 SSH 通道：[ops/runtime/SPLIT_DEPLOYMENT.md](ops/runtime/SPLIT_DEPLOYMENT.md)
- 架構入口：[cosmetic-agent/docs/architecture/README.md](cosmetic-agent/docs/architecture/README.md)
- 最新交付與驗收：[cosmetic-agent/docs/architecture/PLATFORM_DELIVERY_PLAN.md](cosmetic-agent/docs/architecture/PLATFORM_DELIVERY_PLAN.md)
- CI 與 Vercel 模型誤部署修復：[cosmetic-agent/docs/architecture/CI_VALIDATION_2026-12-01.md](cosmetic-agent/docs/architecture/CI_VALIDATION_2026-12-01.md)
- 容器重置復原：[cosmetic-agent/docs/architecture/CONTAINER_RESET_RECOVERY.md](cosmetic-agent/docs/architecture/CONTAINER_RESET_RECOVERY.md)
- 模型版本與校驗：[ops/runtime/models.manifest.json](ops/runtime/models.manifest.json)

`cosmetic-agent/.env` 是 Mac 後端與認證唯一設定檔。不要將密鑰、資料庫、會員資料、
模型權重、checkpoint、log 或 runtime 產物加入 Git。

舊的一體式 GPU 前後端、`8011` 開發服務、`8003/8004` 與
`/var/lib/jenkins/tomod` 操作說明已移除，避免誤啟動歷史拓撲。


## 憑證提交防護

開發者在自己的 clone 執行一次 `git config --local core.hooksPath .githooks`，啟用提交前檢查。若原本已有 hook 管理器，先整合現有 hook，不直接覆蓋設定。

`python3 cosmetic-agent/scripts/check_repository_layout.py --staged` 直接檢查 Git 暫存區，避免工作目錄已清乾淨、暫存區卻仍有金鑰的情況。既有 source-quality CI 另檢查整份目前來源。檢查涵蓋典型 API key、私鑰標頭與含密碼的資料庫 URI，只輸出檔案與行號。這是有限格式檢查，不是完整秘密掃描；hook 可被略過，因此管理員還應將 source-quality 設為合併必要檢查。

舊 MongoDB 維護工具只接受環境變數 `MONGODB_URI`，缺少設定時在載入 MongoDB／模型 SDK 前結束。此設定不是目前 BLINK 執行所必需，停用的服務請保留空白，不要補回歷史憑證。這些腳本不屬於自動測試或平台啟動流程。

憑證曾公開時，先由帳號擁有者撤銷／輪替；刪除字串、改私有、通過 CI 都不代表舊憑證已失效。MongoDB／Firecrawl 即使停用也需要處理舊憑證；OpenAI／Neo4j 由其擁有者輪替並更新私密部署設定。勿將真實值貼進 issue、PR、日誌或聊天，勿未協調就 force-push 重寫歷史。
