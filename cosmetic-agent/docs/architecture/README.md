# 架構文件入口

目前部署方向：Mac 前後端、學校 MI300X 訓練與推論、模型 API 經 SSH loopback forwarding。

- [平台恢復、簽到來源修復與遠端驗證](PLATFORM_RECOVERY_2026-12-01.md)
- [全平台功能與 API 驗收表](PLATFORM_FUNCTION_ACCEPTANCE_2026-12-01.md)
- [離線會員、報告與表單邊界驗收](OFFLINE_FUNCTION_AUDIT_2026-12-01.md)

- [A 區正式匯入已完成：42 節點、52 關係、B 不變與回讀證據](TOPIC_A_PRODUCTION_RELEASE_2026-12-01.md)
- [B1／B4 五條關係：正式批次準備與離線驗證](TOPIC_B_B1_B4_RELEASE_2026-12-02.md)

- [部署前 CI 故障原因與修復紀錄](CI_VALIDATION_2026-12-01.md)

- [A 圖分工、首批候選關係圖與資料進度](TOPIC_A_PROGRESS_2026-12-01.md)

- [A 區交付、官方藥證、五批順序與正式匯入條件](TOPIC_A_IMPORT_READINESS_2026-12-01.md)

- [Aura 實際庫版本核對：缺少基線、待審引用與備份狀態](AURA_VERSION_AUDIT_2026-12-01.md)

- [小批匯入回復紀錄、撤回保護與隔離 Neo4j 演練](KNOWLEDGE_PATCH_RECOVERY_2026-12-01.md)

  A 區離線審查包產生入口：`python3 cosmetic-agent/scripts/package_topic_a_review.py --write`
  （從儲存庫根目錄執行）。輸出至 `output/knowledge-graph-2026-12-01/`，解壓後開啟
  `START_HERE.html` 可按主題閱讀關係表、來源與限制；包含 Schema、顯示值與逐檔 SHA256。
  產生器會拒絕過期候選或 Schema 驗證結果，不會啟動服務、呼叫模型或匯入資料庫。

- [GPU 用途與本批來源補齊](GPU_USAGE_AND_DATA_PROGRESS_2026-12-01.md)

- [完整知識圖譜 Schema：節點、關係、欄位、顯示值與正規化格式](KNOWLEDGE_GRAPH_SCHEMA.md)

- [2026-12-01：知識地圖 demo 操作、資料補充與尚未驗收事項](KNOWLEDGE_DEMO_READINESS_2026-12-01.md)

- [2026-11-30：現有功能修復與驗證結果](FUNCTION_FIXES_2026-11-30.md)

- [下一階段：知識圖譜補資料步驟與門檻](KNOWLEDGE_ENRICHMENT_PLAN_2026-11-30.md)
- [知識資料位置、中心關聯、解析修復與補資料執行紀錄](KNOWLEDGE_DATA_EXECUTION_2026-11-30.md)
- [照片網域接線與公開 403 待辦](../../../ops/runtime/PHOTO_ROUTING_HANDOFF_2026-11-30.md)

- [2026-11-29：對話、知識圖譜、膚況辨識功能診斷](FUNCTION_DIAGNOSIS_2026-11-29.md)

- [2026-11-28：GitHub 核對、功能資料缺口與安全修復](RELEASE_AUDIT_2026-11-28.md)
- [離線 API／函式入口索引](API_SOURCE_INDEX.md)
- [已移除的歷史檔案](REMOVED_ARCHIVES_2026-11-28.md)

- [交付順序、驗收條件與最新狀態](PLATFORM_DELIVERY_PLAN.md)
- [學校 GPU 容器重置後的復原手冊](CONTAINER_RESET_RECOVERY.md)
- [部署操作](../../../ops/runtime/SPLIT_DEPLOYMENT.md)
- [ASGI 與模組所有權](../../ARCHITECTURE.md)
- [初次稽核基線](DEPLOYMENT_AUDIT_2026-11-15.md)

早期文件的 `/var/lib/jenkins/tomod`、遠端前後端一體式部署與 8003／8011 說明屬歷史記錄。
模型檔完整性仍以 `ops/runtime/models.manifest.json` 與實際檔案檢查為準。
