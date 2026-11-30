# BLINK Harness、MCP 與 A2A 架構

狀態：Phase 1/2 基礎元件已落地。商品推薦→知識風險檢查已接入；其他既有
工具將依測試範圍逐步遷移。MCP 目前使用同程序 adapter，保留既有 Python
工具介面；授權、工具契約與稽核集中於 registry，之後可換成標準 MCP transport。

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
      MP[blink-profile<br/>profile.read／preference.read]
      MC[blink-product<br/>catalog.search／review.read]
      MK[blink-knowledge<br/>knowledge.search／risk.check]
      MS[blink-skin<br/>context.read／photo.observe／record.write]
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

## A2A Agent Card

公開發現端點：`GET /.well-known/agent-card.json`。

正式環境可設定 `A2A_PUBLIC_URL=https://api.blinkai.tw` 與
`A2A_AGENT_VERSION=<release>`；未設定時由目前請求網址產生，方便本機與測試環境使用。
