# agents/knowledge/knowledge_sub_agent.py
import sys
import os
import requests
from neo4j import GraphDatabase

# 確保引用路徑
base_path = os.path.abspath(os.path.join(os.path.dirname(__file__), '../../'))
if base_path not in sys.path:
    sys.path.insert(0, base_path)

# 💡 引入組長親自調教、帶有 Few-Shot 範例的知識庫專屬調度官，以及原本的意圖解析
from tools.agent.intent_parser import parse_intent
from tools.search.knowledge_intent import knowledge_intent_parser

class KnowledgeSubAgent:
    def __init__(self):
        # ============================================================
        # 🎯 核心重構 1：直接接上妳們專案的 Neo4j 雲端大腦（取代舊的 MongoDB Tools）
        # ============================================================
        self.neo4j_uri = "neo4j+s://d0b78ab0.databases.neo4j.io"
        self.neo4j_user = "neo4j"
        self.neo4j_password = "CaVJsgxF6c7nZRyodi8nQt5FRhnSbFy3c5uQcVFlwhA"
        self.neo4j_driver = GraphDatabase.driver(self.neo4j_uri, auth=(self.neo4j_user, self.neo4j_password), keep_alive=True)
        
        self.api_url = "http://localhost:8001/v1/chat/completions" # TAIDE 12B API

    def handle_request(self, user_query: str, is_a2a: bool = False, user_skin_type: str = "normal") -> dict:
        """
        全雲端圖譜流程：Few-Shot 意圖調度官 -> 依序動態走訪 Neo4j 立體大網 -> 圖譜多跳避險 -> A2A分流
        """
        print(f"\n🤖 [Knowledge Agent] 收到請求: '{user_query}' | A2A模式={is_a2a} | 膚質={user_skin_type}")

        # 準備裝 RAG 資料的大包裹
        final_context = {
            "graph_raw_data": None,
            "ingredient_info": None,
            "skin_concern_info": None,
            "warnings": []
        }

        # 先保留原本的意圖解析（為了拿到 query_expansion 的精準展開詞，如 ['維他命C'] 或 ['A醇']）
        intent_res = parse_intent(user_query=user_query, model="openai/taide-12b")
        
        # 讓 TAIDE 依範例動態排定真實走訪順序（原本是資料表順序，現在變成圖譜節點標籤激活順序）
        ordered_collections = knowledge_intent_parser.get_ordered_collections(user_query)
        
        # 啟動 Neo4j 安全會話 (Session)
        with self.neo4j_driver.session() as session:
            
            # ============================================================
            # 🎯 核心重構 2：用同一個會話，落實依序「去網子裡撈球」的圖譜檢索
            # ============================================================
            for col in ordered_collections:
                print(f"🔄 [MAS Pipeline] 依序激活圖譜檢索任務: {col.name}")
                
                # 💡 任務 A：改用 Cypher 檢索 Neo4j 裡的成分 (Ingredient) 節點
                if col.name == "ingredients":
                    search_keyword = intent_res.query_expansion[0] if (intent_res and intent_res.query_expansion) else user_query
                    print(f"   🧪 [Graph Retrieve] 正前往雲端圖 get Ingredient 節點: {search_keyword}")
                    
                    # 使用 Cypher MERGE/MATCH 模糊或精準比對中文字
                    cypher_ing = """
                    MATCH (i:Ingredient)
                    WHERE i.name_zh CONTAINS $keyword OR $keyword CONTAINS i.name_zh
                    RETURN i {.*} AS data LIMIT 1
                    """
                    res = session.run(cypher_ing, keyword=search_keyword).single()
                    if res:
                        final_context["ingredient_info"] = res["data"]
                        print(f"     ✅ 成功撈到成分身分證: {res['data'].get('name_zh')}")

                # 💡 任務 B：改用 Cypher 檢索 Neo4j 裡的肌膚狀況 (SkinConcern) 節點
                elif col.name == "skin_concerns":
                    primary_concern = intent_res.concern[0] if (intent_res and intent_res.concern) else user_query
                    print(f"   🩺 [Graph Retrieve] 正前往雲端圖 get SkinConcern 節點: {primary_concern}")
                    
                    cypher_skin = """
                    MATCH (s:SkinConcern)
                    WHERE s.name CONTAINS $keyword OR $keyword CONTAINS s.name
                    RETURN s {.*} AS data LIMIT 1
                    """
                    res = session.run(cypher_skin, keyword=primary_concern).single()
                    if res:
                        final_context["skin_concern_info"] = res["data"]
                        print(f"     ✅ 成功撈到膚況描述: {res['data'].get('name')}")

                # 💡 任務 C：核心避險！當場發動「一條邊/多跳」圖譜追蹤！
                elif col.name == "risk_rules":
                    print("   🚨 [Graph Defense] 觸發安全防禦，沿著線路追蹤是否有對撞風險...")
                    
                    # 抓取目前上下文裡拿到的成分名字（例如：A醇）
                    current_ing = final_context["ingredient_info"].get("name_zh") if final_context["ingredient_info"] else None
                    
                    if current_ing:
                        # 💡 魔法 Cypher：去查這個成分有沒有拉著 [:MAY_CAUSE] 風險邊，射中任何相關症狀！
                        cypher_risk = """
                        MATCH (i:Ingredient {name_zh: $ing_name})-[r:MAY_CAUSE]->(s:SkinConcern)
                        RETURN r.warning_msg AS warning, r.severity AS severity, s.name AS condition_name
                        """
                        records = session.run(cypher_risk, ing_name=current_ing)
                        
                        warnings_found = []
                        for rec in records:
                            warn_msg = f"⚠️ 【高風險警告】偵測到使用 {current_ing} 可能引發 [{rec['condition_name']}] 症狀！藥師提醒：{rec['warning']}"
                            warnings_found.append(warn_msg)
                            final_context["warnings"].append(warn_msg)
                        
                        if warnings_found:
                            final_context["graph_raw_data"] = {"status": "risk_triggered", "warnings": warnings_found}
                            print(f"     🔴 [避險攔截] 發現 {len(warnings_found)} 條強規則禁忌，已當場截獲！")
                        else:
                            print("     🟢 [安全放行] 圖譜追蹤完畢，該成分在此維度暫無對撞風險。")

        # ============================================================
        # Step 4: 🎯 判斷 A2A 分流邏輯（完全對齊無誤）
        # ============================================================
        if is_a2a:
            print("📦 [A2A 模式] 直接回傳立體結構化 JSON 數據給商品分析 Agent。")
            return {
                "status": "success",
                "payload": final_context
            }
        else:
            print("✍️ [Root 模式] 呼叫 Answer Generator (TAIDE 12B) 合成繁體中文回覆...")
            return self._generate_final_pharmacist_reply(user_query, final_context)

    def _generate_final_pharmacist_reply(self, query: str, context: dict) -> dict:
        """
        🎯 Answer Generator：將圖譜硬證據與成分資料組合成最終 Prompt 餵給 TAIDE
        """
        evidence_str = ""
        if context.get("ingredient_info"):
            ing = context["ingredient_info"]
            evidence_str += f"\n成分知識：{ing.get('name_zh', '未知成分')} (英文名: {ing.get('name_en', '無')})，屬於 {ing.get('ingredient_type', '一般')} 類成分。"
            if ing.get("benefits"):
                evidence_str += f" 已知護膚成效包含: {', '.join(ing['benefits'])}。"
                
        if context.get("skin_concern_info"):
            skin = context["skin_concern_info"]
            evidence_str += f"\n膚況背景：關於 [{skin.get('name')}]，科學描述為：{skin.get('description', '暫無')}。"

        if context.get("warnings") and len(context["warnings"]) > 0:
            evidence_str += f"\n🚨 系統攔截到圖譜硬核心禁忌：\n" + "\n".join(context["warnings"])
        else:
            evidence_str += f"\n安全評估：圖譜中未發現與此成分相關的急性對撞禁忌。"

        system_prompt = f"""妳是一位Tomod's的專業藥劑師顧問。請結合以下從 Neo4j 圖譜庫中檢索出來的【硬核證據】，用溫柔、貼心且具備科學說服力的「繁體中文」回答使用者的藥妝知識問題。
        
        【硬核證據】：{evidence_str}
        
        【限制條件】：
        1. 必須嚴格遵守證據中的【🚨 系統攔截到圖譜硬核心禁忌】，如果有風險，必須在回答開頭「極其明確、嚴厲地提醒消費者」！
        2. 如果沒有發現禁忌，語氣要像專業、親切的藥妝店長，保持溫柔，給予日常保養衛教。
        3. 嚴禁在回答中提到「根據圖譜數據庫」、「Cypher 查詢」、「任務 A」等資管系技術術語，要將證據自然融入藥師的專業對話中。"""

        payload = {
            "model": "taide-12b",
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": query}
            ],
            "temperature": 0.3 # 降低調性，讓大模型嚴格根據硬證據回答，不瞎編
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
                "reply": "不好意思，我剛剛在雲端大腦調閱美妝圖譜時網路晃了一下，請組長再問我一次～", 
                "error": str(e)
            }

    # 💡 析構函式：優化專案，確保 Agent 關閉時自動斷開雲端連線，不佔用 AuraDB 免費額度
    def __del__(self):
        try:
            self.neo4j_driver.close()
        except:
            pass