# GPU 用途與資料補齊交接

本文件記錄 2026-12-01 的程式接線及資料補齊。AI 回覆由後端 agent 組織，生成文字預設向遠端 Terra 請求；學校 MI300X 架構主要承擔 embedding 與照片辨識。文字聊天在查資料時仍可能觸發 GPU，不應把「沒有上傳照片」視為零模型請求。

## 哪些動作會呼叫模型

| 動作 | 程式預設接線 | 本機資料維護是否需要 |
|---|---|---|
| 知識對話生成 | KnowledgeResponseConfig 固定 provider=terra；模型名稱可由環境覆寫，預設字串 gpt-5.6-terra | 否 |
| 對話中的膚況資料搜尋 | skinconcern_tool 先經 EmbeddingClient 產生向量，再查圖譜 | 否 |
| 圖譜輸入查詢 | 先比對名稱／別名；未命中才可能用 Terra 解讀，再視需要使用 BGE-M3／reranker | 否 |
| embedding | 程式預設 127.0.0.1:8002/v1；部署架構透過 SSH 轉到 MI300X | 否 |
| reranker | 可選候選重排，範例埠 8006 | 否 |
| 圖譜解說 | 預設 Terra；沒有合格證據時可直接固定回覆 | 否 |
| 點節點 ID 展開 | repository 加公開政策及 view；無 LLM、embedding、reranker | 否 |
| 照片分析 | 受限 POST 代理到照片服務 8025/analyze，部署文件標示 MI300X Qwen | 否 |
| 固定 demo、JSON 清理、schema 與引用驗證 | 固定資料及 CPU 檔案處理 | 否 |

程式依據：`core/knowledge_response_config.py`、`app/clients/embedding_client.py`、`app/clients/reranker_client.py`、`app/services/knowledge_retrieval_service.py`、`tools/search/skinconcern_tool.py`、`app/services/knowledge_query_pipeline.py`、`app/services/knowledge_explorer_service.py`、`app/api/routes/knowledge_explorer.py`，以及 `frontend/app/api/skin-photo/route.ts`。

這是程式預設與架構紀錄；本輪未讀正式 `.env` 或探測既有模型程序，因此不宣稱正式環境一定使用該預設。啟動旗標也不等於每請求停用：pipeline 看到非空 RERANKER_BASE_URL 仍會建立 client；照片代理收到合格 POST 仍會呼叫照片端點。

## 本批資料補齊

補上 `aad-rosacea-symptoms-2026` 到 [AAD Rosacea Signs and symptoms](https://www.aad.org/public/diseases/rosacea/what-is/symptoms) 的明確對應。原節點已有此 URL 與標題，但有 3 個 source_ids、只有 1 個網址，舊通用配對器因此正確跳過，避免把同一網址猜配給全部 ID。

新增 [獨立來源查核](../../data/knowledge_audits/source_resolution_review_2026-12-01.json)，綁定原始快照 SHA-256，保留兩種不同來源 ID；不把 `aad_diseases` 或 `existing_graph_reviewed` 猜配到同頁。不改節點、關係或審核狀態，也不將來源還原當作醫療簽核。

重建目標為 65 節點、67 關係、40 來源，其中 34 linked、6 unresolved。候選仍分離保存，尚未匯入正式資料庫。六個未還原來源需要各自證據或原始資料，不用相近名稱與新找的網頁替代原來源。

## 本批驗證及剩餘範圍

新增來源回歸測試封鎖 socket，核對明確配對、其他 ID 不猜測、原資料不變與過期基線拒絕。整合時僅重建受來源變動影響的正規化資料及 demo，執行對應 bundle 契約與標準資料驗證。實際結果以 [資料驗證報告](../../data/knowledge_audits/schema_validation_2026-12-01.json) 與本次提交紀錄為準。

Git 推送至 `codex/production-hardening-20261128` 修復分支；不直接合併 main，不代表部署完成。GitHub main 再核對為 `03f45713c1259005746474fb4b86eef196e2ca39`，1115 為 `6d317b25416a36c8bbd6e7674394c9f84111f6bd`，未把分歧分支整批覆蓋。Git transport 的推送授權可用；`gh auth status` 未登入不等於 Git 無法推送。

本輪不做真實模型品質測試。後續若驗收真實 AI 回覆，需先確認服務位置、既有程序、一次請求上限、逾時與停止條件；逾時不補送，避免伺服器仍在推論時堆疊請求。
