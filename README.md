# Cosmetic Agent

藥妝電商多代理系統，以 TAIDE 12B 為核心語言模型，部署於 AI Stack（AMD MI300X）

## 系統架構
使用者輸入
↓
Root Agent（意圖解析 → 追問 → 分派）
↓
Agent 2（商品搜尋）    
↓
MongoDB cosmetic_rag（商品 + 成分資料庫）

## 目前進度

| 模組 | 狀態 |
|---|---|
| intent_parser | 完成 |
| clarification_tool | 完成 |
| Root Agent orchestrator | 完成 |
| MongoDB products（105筆） | 完成 |
| Vector Search（BGE-M3 1024維） | 完成 |
| Agent 2 商品搜尋 | 進行中 |
| compliance_filter（TAIDE + RAG） | 待開始 |
| copywriting_tool | 待開始 |

## 環境設定

複製 `.env.example` 為 `.env` 並填入：

```bash
cp .env.example .env
```
TAIDE_BASE_URL=http://localhost:8000/v1
TAIDE_API_KEY=dummy
OPENAI_API_KEY=dummy
MONGODB_URI=mongodb+srv://<username>:<password>@cluster0.csgpxpp.mongodb.net/cosmetic_rag?appName=Cluster0
MONGODB_DB_NAME=cosmetic_rag

## 安裝套件

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

## AI Stack 啟動 TAIDE

```bash
export LD_LIBRARY_PATH=/opt/rocm/lib:$LD_LIBRARY_PATH
/opt/conda/envs/rocm_env/bin/python /var/lib/jenkins/tomod/taide_server.py
```

## 執行

```bash
# 測試意圖解析
python3 -m tools.intent_parser

# 測試商品語意搜尋
python3 tools/test_search.py

# 執行 Root Agent
python3 -m agents.root.orchestrator
```

## 資料庫

MongoDB Atlas cluster：`cosmetic_rag`

| Collection | 筆數 | 說明 |
|---|---|---|
| products | 105 | 臉部保養品，含 embedding |
| ingredients | 33 | 成分資料，含 embedding |
| risk_rules | - | 成分風險規則 |
| skin_concerns | - | 膚質與訴求對應 |

商品資料來源：Cyberbiz 後台匯出（`tools/import_products.py`）

## 模型

| 用途 | 模型 |
|---|---|
| 意圖解析 / Orchestrator | TAIDE 12B（Gemma-3-TAIDE-12b-Chat） |
| 文字 Embedding | BGE-M3（1024維） |
| 法規審查（規劃中） | TAIDE 12B + RAG |

## 小組分工

| 負責人 | 模組 |
|---|---|
| 黃 | Root Agent、商品資料 pipeline |
| 郭 周 莊 | Agent 2 商品分析、成分資料庫 |