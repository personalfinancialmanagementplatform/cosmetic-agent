class KnowledgeSubAgent:
    def __init__(self):
        # 初始化大腦與檢索工具
        self.intent_parser = IntentParser()
        self.ingredient_tool = IngredientLookupTool()
        # 未來妳可以繼續加入 self.risk_tool, self.skin_tool 等

    def handle_request(self, user_query):
        """
        整合流程：意圖識別 -> 工具呼叫 -> 資訊回傳
        """
        print(f"\n🤖 [Sub-Agent] 開始處理用戶請求: {user_query}")

        # 1. 透過 TAIDE 判斷執行順序 (例如: ['risk_check', 'ingredient_query'])
        execution_order = self.intent_parser._llm_classify_multi_intent(user_query)
        
        final_context = {}

        # 2. 根據順序執行對應的 Tool
        for intent in execution_order:
            if intent == "ingredient_query":
                print("🔍 [Action] 執行成分檢索...")
                data = self.ingredient_tool.vector_search_ingredient(user_query)
                if data:
                    final_context["ingredient_info"] = data
            
            elif intent == "risk_check":
                print("⚠️ [Action] 執行風險評估 (開發中)...")
                # 這裡未來可以對接妳的 risk_tool
                pass

        # 3. 如果完全沒有抓到資料，做最後一次保底檢索
        if not final_context:
            print("💡 [Action] 嘗試保底成分搜尋...")
            data = self.ingredient_tool.vector_search_ingredient(user_query)
            if data:
                final_context["ingredient_info"] = data

        return final_context

# --- 整合測試 ---
if __name__ == "__main__":
    agent = KnowledgeSubAgent()
    
    # 測試一個複合式問題
    user_input = "我想知道維他命C的功效，還有它會不會引起過敏？"
    retrieved_data = agent.handle_request(user_input)

    if retrieved_data:
        print("\n✅ [Sub-Agent] 檢索完成，準備交給 LLM 生成回覆")
        print(f"內容包含: {list(retrieved_data.keys())}")