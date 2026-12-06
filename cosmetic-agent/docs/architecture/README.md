# 架構文件導航

先讀現行入口，再依問題查看契約與驗收證據。日期型報告只描述當時結果；舊測試數字、服務位置與命令不能直接作為目前部署依據。

## 現行入口

- [系統責任與 ASGI 入口](../../ARCHITECTURE.md)
- [平台操作與設定](../../../PLATFORM_README.md)
- [部署與 SSH 通道](../../../ops/runtime/SPLIT_DEPLOYMENT.md)
- [API／函式原始碼索引](API_SOURCE_INDEX.md)
- [圖譜 Schema 與欄位契約](KNOWLEDGE_GRAPH_SCHEMA.md)
- [2026-12-02 GitHub 整潔度與程式診斷](ENGINEERING_AUDIT.md#portfolio-audit-2026-12-02)

- [會員、商品與監控修正交付](FEATURE_SYNC_DELIVERY.md)

- [整回合共用工具呼叫額度](TURN_TOOL_CALL_BUDGET.md)
- [工具管理、格式驗證與故障回報](MANAGED_TOOL_GATEWAY.md)
- [膚況資料隔離、確認寫入與草稿續接](SKIN_DRAFT_ISOLATION.md)

## 最近交付證據

這些是已保存的驗收／操作紀錄，本次文件整理沒有重新執行線上驗收。

- [知識地圖成分接商品：乾燥、保濕與三種成分](KNOWLEDGE_PRODUCTS_2026-12-02.md)
- [三種成分商品來源補齊紀錄與待補清單](PRODUCT_INGREDIENT_SOURCES_2026-12-03.md)
- [三種成分商品來源第二批：累計覆蓋與剩餘 170 筆](PRODUCT_INGREDIENT_SOURCES_R2_2026-12-03.md)
- [B1 補齊與回讀證據](TOPIC_B_B1_B4_RELEASE_2026-12-02.md)
- [B4 皮膚炎補充與回讀證據](TOPIC_B_B4_RELEASE_2026-12-02.md)
- [B1–B5 基礎資料補齊與範圍邊界](TOPIC_B_COMPLETION_2026-12-02.md)
- [B3 成分擴充與回讀證據](TOPIC_B_INGREDIENT_EXPANSION_2026-12-02.md)
- [節點短名稱設計預覽（僅提案，未套用 Aura）](../../../output/knowledge-short-labels-20261202/index.html)

- [平台功能與 API 驗收](PLATFORM_FUNCTION_ACCEPTANCE_2026-12-01.md)
- [離線會員、報告與表單驗收](OFFLINE_FUNCTION_AUDIT_2026-12-01.md)
- [平台恢復與簽到來源修復](PLATFORM_RECOVERY_2026-12-01.md)
- [Topic A 正式匯入與回讀證據](TOPIC_A_PRODUCTION_RELEASE_2026-12-01.md)
- [圖譜小批匯入與回復演練](KNOWLEDGE_PATCH_RECOVERY_2026-12-01.md)
- [CI 故障與修復紀錄](CI_VALIDATION_2026-12-01.md)

## 還原與資料維護

- [容器重置復原](CONTAINER_RESET_RECOVERY.md)
- [PostgreSQL 備份與復原](../../../ops/runtime/POSTGRES_BACKUP_RECOVERY.md)
- [資料所有權](DATA_OWNERSHIP.md)
- [封存政策](ARCHIVE_POLICY.md)
- [歷史移除清單](REMOVED_ARCHIVES_2026-11-28.md)

Topic A 離線審查包產生入口為 `python3 cosmetic-agent/scripts/package_topic_a_review.py --write`（從儲存庫根目錄執行）。輸出至 `output/knowledge-graph-2026-12-01/`，包含可閱讀 HTML、Schema、來源與 SHA256；此命令不等同正式資料庫匯入，本次沒有重跑。

## 專題與交付紀錄

以下保留仍對應現行資料契約、回復步驟或交付證據的紀錄。過時架構副本、完成報告與逐次修改日誌已從工作樹移除；需要考古時查 Git 歷史。

<details>
<summary>展開完整專題與歷史索引</summary>

- [API Route Inventory](API_ROUTE_INVENTORY.md)
- [Aura 實際資料版本核對](AURA_VERSION_AUDIT_2026-12-01.md)
- [Backend migration plan](BACKEND_MIGRATION_PLAN.md)
- [BLINK dependency map](DEPENDENCY_MAP.md)
- [Deployment and code audit — 2026-11-15](DEPLOYMENT_AUDIT_2026-11-15.md)
- [現有功能診斷：對話、知識圖譜、膚況辨識](FUNCTION_DIAGNOSIS_2026-11-29.md)
- [2026-11-30 現有功能修復結果](FUNCTION_FIXES_2026-11-30.md)
- [GPU 用途與資料補齊交接](GPU_USAGE_AND_DATA_PROGRESS_2026-12-01.md)
- [Knowledge 回答流程架構](KNOWLEDGE_AGENT_ARCHITECTURE.md)
- [知識圖譜資料、展開與解析：2026-11-30 執行紀錄](KNOWLEDGE_DATA_EXECUTION_2026-11-30.md)
- [知識地圖 demo：2026-12-01 交付與驗收紀錄](KNOWLEDGE_DEMO_READINESS_2026-12-01.md)
- [下一階段：知識圖譜補資料執行計畫](KNOWLEDGE_ENRICHMENT_PLAN_2026-11-30.md)
- [Knowledge Graph needs-review audit — 2026-10-02](KNOWLEDGE_GRAPH_NEEDS_REVIEW_AUDIT_2026-10-02.md)
- [BLINK AI 美妝保養知識圖譜 v1](KNOWLEDGE_GRAPH_V1.md)
- [美妝知識地圖查詢管線：staging 與回滾手冊](KNOWLEDGE_QUERY_PIPELINE_ROLLOUT.md)
- [平台建構、優化與驗收順序](PLATFORM_DELIVERY_PLAN.md)
- [Staging and production rollout runbook](STAGING_PRODUCTION_ROLLOUT.md)
- [Staging 組員交接清單](STAGING_TEAM_HANDOFF.md)
- [Temporal freshness routing](TEMPORAL_FRESHNESS_ROUTING.md)
- [A 區資料交付與匯入準備](TOPIC_A_IMPORT_READINESS_2026-12-01.md)
- [A 圖資料補齊與分工進度](TOPIC_A_PROGRESS_2026-12-01.md)

</details>

模型版本資訊以 `ops/runtime/models.manifest.json` 與實際部署檔案校驗為準；原始碼與文件存在不代表外部服務已就緒。
