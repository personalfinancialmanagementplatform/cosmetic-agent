# agents/knowledge/knowledge_sub_agent.py
import sys
import os
import requests

# 確保引用路徑
base_path = os.path.abspath(os.path.join(os.path.dirname(__file__), '../../'))
if base_path not in sys.path:
    sys.path.insert(0, base_path)

# 💡 引入妳們自研的超級武器
from database.cosmetic_db_router import db_router as db
from tools.search.graph_search import graph_search, format_graph_result 
from tools.search.ingredient_tool import ingredient_tool
from tools.search.skinconcern_tool import skin_tool  
from tools.agent.intent_parser import parse_intent

# ============================================================
# 🎯 核心調用 1：引入組長親自調教、帶有 Few-Shot 範例的知識庫專屬調度官
# ============================================================
from tools.search.knowledge_intent import knowledge_intent_parser

class KnowledgeSubAgent:
    def __init__(self):
        self.ingredient_tool = ingredient_tool
        self.skin_tool = skin_tool
        self.api_url = "http://localhost:8000/v1/chat/completions" # TAIDE 12B

    def handle_request(self, user_query: str, is_a2a: bool = False, user_skin_type: str = "normal") -> dict:
        """
        完全體整合流程：Few-Shot 意圖調度官 -> 依序動態走訪 MongoDB -> 六條邊深化 -> A2A分流
        """
        print(f"\n🤖 [Knowledge Agent] 收到請求: '{user_query}' | A2A模式={is_a2a} | 膚質={user_skin_type}")

        # 準備裝 RAG 資料的大包裹
        final_context = {
            "graph_raw_data": None,
            "ingredient_info": None,
            "skin_concern_info": None,
            "warnings": []
        }

        # 先保留原本的意圖解析（為了拿到 query_expansion 的精準展開詞）
        intent_res = parse_intent(user_query=user_query, model="openai/taide-12b")

        # ============================================================
        # 🎯 核心調用 2：丟入原始問題，讓 TAIDE 依範例動態排定真實 Collection 走訪順序
        # ============================================================
        ordered_collections = knowledge_intent_parser.get_ordered_collections(user_query)
        
        # ============================================================
        # 🎯 核心調用 3：用一個迴圈，徹底落實「安全第一、診斷優先」的依序檢索
        # ============================================================
        for col in ordered_collections:
            print(f"🔄 [MAS Pipeline] 依序激活資料表檢索任務: {col.name}")
            
            # 💡 任務 A：檢索成分知識表
            if col.name == "ingredients":
                if intent_res and intent_res.query_expansion:
                    search_keyword = intent_res.query_expansion[0]
                    print(f"   🎯 [Optimization] 捨棄長句雜訊，改拿精準展開詞檢索成分: {search_keyword}")
                else:
                    search_keyword = user_query
                
                ing_data = self.ingredient_tool.vector_search_ingredient(search_keyword)
                if ing_data:
                    final_context["ingredient_info"] = ing_data

            # 💡 任務 B：檢索肌膚狀況表
            elif col.name == "skin_concerns":
                if intent_res and intent_res.concern:
                    primary_concern = intent_res.concern[0]
                else:
                    primary_concern = user_query # 保底
                
                print(f"   🩺 [Optimization] 抽取肌膚核心困擾檢索: {primary_concern}")
                skin_data = self.skin_tool.search_concern(primary_concern)
                if skin_data:
                    final_context["skin_concern_info"] = skin_data

            # 💡 任務 C：檢索禁忌法規表與圖譜追蹤 (安全避險第一)
            elif col.name == "risk_rules":
                print("   🚨 [Optimization] 安全防禦機制啟動，強制發動六條邊多跳圖譜追蹤！")
                mock_product_ids = [] 
                try:
                    graph_res = graph_search(product_ids=mock_product_ids, user_skin_type=user_skin_type)
                    final_context["graph_raw_data"] = graph_res
                    if graph_res and graph_res.get('warnings'):
                        final_context["warnings"].extend(graph_res['warnings'])
                except Exception as graph_err:
                    print(f"   ⚠️ [Graph Warning] 圖譜多跳追蹤跳過或暫無資料: {graph_err}")

        # ============================================================
        # Step 4: 🎯 判斷 A2A 分流邏輯 (保持不變)
        # ============================================================
        if is_a2a:
            print("📦 [A2A 模式] 直接回傳結構化 JSON 數據給商品分析 Agent。")
            return {
                "status": "success",
                "payload": final_context
            }
        else:
            print("✍️ [Root 模式] 呼叫 Answer Generator (TAIDE 12B) 合成繁體中文回覆...")
            return self._generate_final_pharmacist_reply(user_query, final_context)
            
    # _generate_final_pharmacist_reply 保持不變...
    # ============================================================
    # 🚨 請把這整段「複製並補貼」到 knowledge_agent.py 的最底部！
    # ============================================================
    def _generate_final_pharmacist_reply(self, query: str, context: dict) -> dict:
        """
        🎯 Answer Generator：將圖譜硬證據與成分資料組合成最終 Prompt 餵給 TAIDE
        """
        evidence_str = ""
        if context.get("ingredient_info"):
            evidence_str += f"\n成分知識：{context['ingredient_info'].get('ingredient_name_zh', '未知成分')} 主要功效為 {context['ingredient_info'].get('efficacy', '無')}。"
        if context.get("graph_raw_data"):
            evidence_str += f"\n圖譜追蹤警告：{context['graph_raw_data'].get('warnings', '無特殊禁忌')}"

        system_prompt = f"""妳是一位Tomod's的專業藥劑師顧問。請結合以下後台數據庫的【硬核證據】，用溫柔、具備說服力的「繁體中文」回答使用者的藥妝知識問題。
        
        【硬核證據】：{evidence_str}
        
        【限制條件】：
        1. 必須嚴格遵守證據中的禁忌警告，若有風險必須明確提醒！
        2. 語氣要像專業店員，保持親切溫柔。
        3. 不要提到「數據庫顯示」、「邊1」等技術術語，要自然融入回答中。"""

        payload = {
            "model": "taide-12b",
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": query}
            ],
            "temperature": 0.4
        }
        
        try:
            res = requests.post(self.api_url, json=payload, timeout=20)
            reply_text = res.json()["choices"][0]["message"]["content"].strip()
            return {
                "status": "success",
                "reply": reply_text,
                "stage": "knowledge_agent_final_reply"
            }
        except Exception as e:
            return {
                "status": "error", 
                "reply": "不好意思，我剛剛查閱成分庫時出了一點小盲點，請妳再問我一次～", 
                "error": str(e)
            }