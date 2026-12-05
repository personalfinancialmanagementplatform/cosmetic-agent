# BLINK Harness、MCP 與 A2A 架構

狀態：資料責任邊界已拆分並以最小權限 registry 落地。MCP 目前使用同程序
adapter，保留既有 Python 與 HTTP 介面；授權、工具契約與稽核集中於 registry，
之後可替換為標準 MCP transport。商品推薦→成分風險與 Root→膚況摘要已接入。

```mermaid
flowchart TB
    U[使用者：文字／膚況照片] --> H
    STAFF[授權人員] --> H

    subgraph BLINK[BLINK AI MAS]
      H[Root Agent Harness<br/>任務契約／缺漏追問／Trace／預算熔斷]
      H --> P[商品推薦 Agent]
      H --> K[知識 Agent]
      H --> S[膚況觀察與追蹤 Agent]
      P --> G[輸出護欄<br/>法規詞庫／證據／禁忌成分]
      K --> G
      S --> G
    end

    CARD[GET /.well-known/agent-card.json<br/>A2A skills 宣告] <--> H

    subgraph MCP[MCP 最小權限工具層]
      MP[blink-member-profile<br/>profile.read／preference.read]
      PC[blink-product-catalog<br/>catalog.search]
      PR[blink-product-reviews<br/>review.read]
      KG[blink-knowledge-graph<br/>knowledge.search]
      IP[blink-ingredient-policy<br/>risk.check]
      SH[blink-skin-history<br/>context.read]
      SO[blink-skin-observation<br/>photo.observe]
      SR[blink-skin-records<br/>record.write]
    end

    H -->|授權後 tool call| MCP
    MCP --> DB[(PostgreSQL／Neo4j／GetZep／商品資料／影像模型)]
```

## 確定性規則

- 單回合 Sub-Agent 交接上限：4 次。
- 成分衝突退回上限：2 次；超限轉人工確認，不讓模型無限重試。
- 全局執行預算：15 秒。
- 照片 detector confidence 低於 0.75 時，Harness 拒絕後續任務；照片服務只可
  描述可見觀察並請使用者確認或重拍，不可寫成已確認膚況。
- 未列於 agent 工具白名單的 MCP 呼叫一律拒絕並記錄，不把 payload 或個資寫入日誌。
- Agent Card 只宣告實際支援的能力；不宣告推播通知，也不宣稱醫療診斷。

## MCP 資料責任與 Agent 白名單

每個 server 只封裝一個資料來源與負責單位；`record.write` 由專屬 server
持有，避免照片觀察或商品推薦取得寫入權限。

| Canonical MCP server | 資料來源 | 負責單位 | 工具 |
|---|---|---|---|
| `blink-member-profile` | PostgreSQL `user_profiles`、`quiz_attempts` | Member Profile | `profile.read`、`preference.read` |
| `blink-product-catalog` | Neo4j 商品目錄／已審核商品資料 | Product Catalogue | `catalog.search` |
| `blink-product-reviews` | 已審核商品評論資料 | Product Insights | `review.read` |
| `blink-knowledge-graph` | Neo4j knowledge graph／GraphRAG | Knowledge Engineering | `knowledge.search` |
| `blink-ingredient-policy` | 已審核成分政策與法規證據 | Safety & Compliance | `risk.check` |
| `blink-skin-history` | PostgreSQL `skin_records` | Skin Tracking | `context.read` |
| `blink-skin-observation` | 影像觀察模型 | Vision Safety | `photo.observe` |
| `blink-skin-records` | PostgreSQL `skin_records` | Skin Tracking | `record.write` |

| Agent | Canonical allowlist |
|---|---|
| `root-orchestrator` | `blink-skin-history:context.read` |
| `product-recommendation` | `blink-member-profile:preference.read`、`blink-product-catalog:catalog.search`、`blink-product-reviews:review.read`、`blink-ingredient-policy:risk.check`、`blink-skin-history:context.read` |
| `knowledge-agent` | `blink-knowledge-graph:knowledge.search`、`blink-ingredient-policy:risk.check` |
| `skin-observation` | `blink-skin-history:context.read`、`blink-skin-observation:photo.observe` |
| `skin-tracking` | `blink-skin-history:context.read`、`blink-skin-records:record.write` |

`mcp_registry.py` only accepts canonical IDs in allowlists. It maps the former
`blink-profile`、`blink-product`、`blink-knowledge` and `blink-skin` tool paths
at call time to their canonical destination. This keeps existing in-process
callers working during migration without granting legacy names or broader
permissions to an agent.

## 遷移順序與相容性護欄

1. 建立 canonical server catalog、白名單與舊路徑轉接；不更改公開 HTTP API。
2. 遷移已存在的 A2A 商品→風險檢查至 `blink-ingredient-policy:risk.check`。
3. 遷移 Root 的膚況摘要讀取至 `blink-skin-history:context.read`；保留既有
   `skin_product_bridge` handler 與回傳格式。
4. 逐一將商品目錄／評論、GraphRAG 查詢、照片觀察及膚況寫入的直接 Python
   呼叫移至對應 canonical tool。每一項先以同一 handler 做 shadow 驗證，再移除
   呼叫端的舊路徑。
5. 所有部署端均使用 canonical IDs 後，量測舊別名零使用量，再以獨立版本移除
   aliases；不得在這個階段變更 `api/api_server.py`、Harness policy 或 Agent Card。

Harness 仍包覆每次 MCP call，故 handoff、retry、timeout、payload byte limit 與
圖片信心門檻均維持原值。Agent Card 的 URL、skills、capabilities 與 metadata
未變更；MCP catalog 不會成為新的公開 HTTP endpoint。

## A2A Agent Card

公開發現端點：`GET /.well-known/agent-card.json`。

正式環境可設定 `A2A_PUBLIC_URL=https://api.blinkai.tw` 與
`A2A_AGENT_VERSION=<release>`；未設定時由目前請求網址產生，方便本機與測試環境使用。
