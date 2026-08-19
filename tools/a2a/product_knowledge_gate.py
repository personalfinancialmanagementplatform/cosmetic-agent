import os
# tools/a2a/product_knowledge_gate.py
import requests


class ProductKnowledgeGate:
    """
    🎯 核心功能：讓「商品分析 Agent」判斷，面對使用者這句話，
    需不需要跨 Agent 呼叫「知識庫 Agent」（is_a2a=True）去查成分/膚況/風險資料。

    設計邏輯（改版：完全交給語言模型判斷，不做關鍵字規則比對）：
      直接把使用者的句子丟給 TAIDE，讓它用語意理解來判斷「需不需要」，
      不再用「命中某個字就直接判定」這種規則式做法，
      避免「多少錢」跟「水楊酸」同時出現時，規則優先順序互相打架的問題。
    """

    def __init__(self):
        # 🎯 對齊本地 TAIDE 意圖判斷伺服器（跟 knowledge_intent_parser 共用同一台）
        self.api_url = "http://localhost:8000/v1/chat/completions"

    def needs_knowledge_agent(self, user_query: str) -> dict:
        """
        主要對外方法。
        回傳格式：{"decision": bool, "reason": str, "source": "taide" | "fallback"}
        - decision=True  → 商品分析 Agent 應該用 is_a2a=True 呼叫 KnowledgeSubAgent
        - decision=False → 不需要，商品分析 Agent 自己處理就好
        """
        if os.getenv("OPENAI_API_KEY"):
            try:
                return self._ask_gpt(user_query)
            except Exception as e:
                print(f"🧭 [Gate] GPT 失敗，降級 TAIDE：{e}")
        return self._ask_taide(user_query)

    def _ask_gpt(self, query: str) -> dict:
        from openai import OpenAI
        client = OpenAI()
        resp = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": "你是判斷器。使用者的購物查詢若涉及成分安全、疑慮、禁忌、交互作用等需要專業知識庫的問題，回 YES；純商品搜尋回 NO。只回 YES 或 NO。"},
                {"role": "user", "content": query},
            ],
            temperature=0,
            max_tokens=5,
        )
        ans = resp.choices[0].message.content.strip().upper()
        decision = ans.startswith("YES")
        print(f"🧭 [Gate/GPT] 判斷：{ans} → is_a2a={decision}")
        return {"decision": decision, "reason": f"GPT判斷:{ans}", "source": "gpt"}

    def _ask_taide(self, query: str) -> dict:
        """
        🧠 讓 TAIDE 針對這句話做語意層級的 Yes/No 判斷，
        判斷依據是「這句話的意圖」，而不是單一關鍵字有沒有出現。
        """
        system_prompt = """妳是一位商品分析系統的路由調度員。
請判斷使用者這句話，整體意圖上是否需要呼叫「化妝品知識庫」去查詢成分功效、膚況資訊或安全禁忌規則。

【需要呼叫知識庫（回答 YES）的情況】：
- 詢問某個成分的功效、作用機轉
- 詢問某項商品或成分適不適合自己的膚質/膚況
- 詢問是否安全、會不會過敏、有沒有禁忌、能不能混搭其他保養品
- 提到具體的肌膚症狀（如脫皮、泛紅、痘痘）並詢問如何處理或哪些成分有幫助

【不需要呼叫知識庫（回答 NO）的情況】：
- 純粹詢問商品的價格、庫存、通路、包裝、容量、活動優惠
  （就算句子裡剛好提到了成分名稱，只要主要意圖是問價格/通路/庫存，也回答 NO）
- 單純的商品評價、開箱心得、使用心得類的閒聊
- 跟成分功效、膚況、安全性完全無關的一般性商品提問

請嚴格參考以下範例：

案例 1：
使用者：「這牌子最近有出新款嗎？」
回傳：NO

案例 2：
使用者：「用起來會不會黏黏的？」
回傳：NO

案例 3：
使用者：「這個精華液裡面主要靠什麼成分達到美白效果？」
回傳：YES

案例 4：
使用者：「我皮膚比較乾，這罐精華液用了會更乾嗎？」
回傳：YES

案例 5：
使用者：「這罐含水楊酸的精華液多少錢？」
回傳：NO
（雖然提到了水楊酸，但主要意圖是問價格，商品分析自己的資料就夠了）

案例 6：
使用者：「這罐水楊酸精華液多少錢？敏感肌用了會不會刺激？」
回傳：YES
（雖然也問了價格，但同時明確詢問安全性，需要知識庫協助）

請只回傳 YES 或 NO，禁止任何其他文字、標點符號或解釋。"""

        payload = {
            "model": "taide-12b",
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": f"使用者：「{query}」"},
            ],
            "temperature": 0,
            "max_tokens": 10,
        }

        try:
            response = requests.post(self.api_url, json=payload, timeout=60)
            reply = response.json()["choices"][0]["message"]["content"].strip().upper()
            decision = "YES" in reply
            print(f"🧭 [ProductKnowledgeGate] TAIDE 判斷結果：'{reply}' → is_a2a={decision}")
            return {
                "decision": decision,
                "reason": f"TAIDE 語意判斷，回覆：{reply}",
                "source": "taide",
            }
        except Exception as e:
            # 🚨 保守 fallback：判斷失敗時寧可多查一次知識庫，也不要漏掉安全性問題
            print(f"❌ [ProductKnowledgeGate] TAIDE 判斷異常，保守預設為需要查知識庫: {e}")
            return {
                "decision": True,
                "reason": f"TAIDE 判斷異常，保守 fallback 為需要查知識庫: {e}",
                "source": "fallback",
            }


# 實例化工具，供商品分析 Agent 直接 import 使用
product_knowledge_gate = ProductKnowledgeGate()