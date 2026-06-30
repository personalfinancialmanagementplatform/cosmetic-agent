# agents/knowledge/knowledge_sub_agent.py
import sys
import os
import requests
from neo4j import GraphDatabase

# 確保引用路徑
base_path = os.path.abspath(os.path.join(os.path.dirname(__file__), '../../'))
if base_path not in sys.path:
    sys.path.insert(0, base_path)

# 引入核心意圖路由層與重構後的雲端專屬工具（成分、膚況向量、風險強規則）
from tools.agent.intent_parser import parse_intent
from tools.search.knowledge_intent import knowledge_intent_parser
from tools.search.skinconcern_tool import skin_tool 
from tools.search.risk_rule_tool import risk_rule_tool

class KnowledgeSubAgent:
    def __init__(self):
        # ============================================================
        # 🎯 核心配置：對齊雲端 Neo4j AuraDB 資料庫連線大腦
        # ============================================================
        self.neo4j_uri = "neo4j+s://d0b78ab0.databases.neo4j.io"
        self.neo4j_user = "neo4j"
        self.neo4j_password = "CaVJsgxF6c7nZRyodi8nQt5FRhnSbFy3c5uQcVFlwhA"
        self.neo4j_driver = GraphDatabase.driver(
            self.neo4j_uri, 
            auth=(self.neo4j_user, self.neo4j_password), 
            keep_alive=True
        )
        
        # 本地端架設的 TAIDE 12B 模型推理 API（埠號對齊 8003）
        self.api_url = "http://localhost:8003/v1/chat/completions" 
        
        # 綁定模組化工具箱
        self.skin_tool = skin_tool
        self.risk_tool = risk_rule_tool
        print("🔥 API URL =", self.api_url)

    def handle_request(self, user_query: str, is_a2a: bool = False, user_skin_type: str = "normal") -> dict:
        """
        全雲端 Local GraphRAG 流水線：
        意圖路由調度 -> 向量首跳精準定位 -> 圖譜多跳路徑避險 -> 多代理人分流
        """
        print(f"\n🤖 [Knowledge Agent] 收到請求: '{user_query}' | A2A模式={is_a2a} | 膚質={user_skin_type}")

        # 初始化容納結構化硬核證據的上下文包裹（行李箱）
        final_context = {
            "graph_raw_data": None,
            "ingredient_info": None,
            "skin_concern_info": None,
            "warnings": []
        }

        # 1. 呼叫意圖解析，抽取精準展開詞（如：A醇、甘醇酸）
        intent_res = parse_intent(user_query=user_query, model="openai/taide-12b")
        
        # 2. 意圖路由官（Query Router）發動，決定圖宇宙標籤的激活順序（自帶硬規則安全盾）
        ordered_collections = knowledge_intent_parser.get_ordered_collections(user_query)
        
        # 3. 啟動 Neo4j 單一安全會話 (Session)，跨工具共享連線，高效率完成流水線檢索
        with self.neo4j_driver.session() as session:
            
            for col in ordered_collections:
                print(f"🔄 [MAS Pipeline] 依序激活圖譜檢索任務: {col}")
                
                # 💡 任務 A：使用 Cypher 模糊比對撈取成分 (Ingredient) 節點的屬性身分證
                if col == "ingredients":
                    search_keyword = intent_res.query_expansion[0] if (intent_res and intent_res.query_expansion) else user_query
                    print(f"   🧪 [Graph Retrieve] 正前往雲端圖譜搜尋 Ingredient 節點: {search_keyword}")
                    
                    cypher_ing = """
                    MATCH (i:Ingredient)
                    WHERE i.name_zh CONTAINS $keyword OR $keyword CONTAINS i.name_zh
                    RETURN i {.*} AS data LIMIT 1
                    """
                    res = session.run(cypher_ing, keyword=search_keyword).single()
                    if res:
                        final_context["ingredient_info"] = res["data"]
                        print(f"      ✅ 成功撈到成分身分證: {res['data'].get('name_zh')}")

                # 💡 任務 B：呼叫雲端向量工具，利用 TAIDE 向量在 Neo4j 內進行膚況語意首跳定位
                elif col == "skin_concerns":
                    # 直接拿原始白話文進去精準配對，拒絕 AI 的過度聯想
                    primary_concern = user_query
                    print(f"   媒介 [Graph Retrieve] 調用 SkinConcernTool 執行雲端『向量首跳定位』: {primary_concern}")
                    
                    skin_data = self.skin_tool.search_concern(primary_concern)
                    if skin_data:
                        final_context["skin_concern_info"] = skin_data
                    
                # 💡 任務 C：核心避險大閘門！跨檔案傳遞連線 Session，發動 2-Hop 圖譜強規則避險推理
                elif col == "risk_rules":
                    print(f"   🚨 [Graph Defense] 觸發強規則安全防禦，針對【{user_skin_type}】進行 2-Hop 圖譜交叉比對...")
                    current_ing = final_context["ingredient_info"].get("name_zh") if final_context["ingredient_info"] else None
                    
                    if current_ing:
                        warnings_found = self.risk_tool.check_ingredient_risk(session, current_ing, user_skin_type)
                        
                        if warnings_found:
                            final_context["warnings"].extend(warnings_found)
                            final_context["graph_raw_data"] = {"status": "risk_triggered", "warnings": warnings_found}
                            print(f"      🔴 [大閘門攔截] 成功在圖譜路徑中截獲 {len(warnings_found)} 條 (:RiskRule) 強制禁忌！")
                        else:
                            print("      🟢 [安全放行] 2-Hop 圖譜避險推理完畢，在此膚質與成分維度下暫無急性對撞風險。")

        # 4. 多代理人系統 (MAS) 通訊分流
        if is_a2a:
            print("📦 [A2A 模式] 檢索任務完成，直接回傳立體結構化 JSON 數據給中控編排器。")
            return {
                "status": "success",
                "payload": final_context
            }
        else:
            print("✍️ [Root 模式] 呼叫 Answer Generator (TAIDE 12B) 動態注入上下文並合成回覆...")
            return self._generate_final_pharmacist_reply(user_query, final_context)

    def _generate_final_pharmacist_reply(self, query: str, context: dict) -> dict:
        """
        Answer Generator：將圖譜硬證據進行純語言上下文工程（Context Engineering），
        配合最高規格安全限制條件，杜絕大模型幻覺，產出溫柔的店員回覆。
        """
        evidence_str = ""
        if context.get("ingredient_info"):
            ing = context["ingredient_info"]
            evidence_str += f"\n成分知識：{ing.get('name_zh', '未知成分')} (英文名: {ing.get('name_en', '無')})，屬於 {ing.get('ingredient_type', '一般')} 類配方原料。"
            if ing.get("benefits"):
                benefits = ing['benefits']
                benefits_str = ", ".join(benefits) if isinstance(benefits, list) else str(benefits)
                evidence_str += f" 已知護膚成效包含: {benefits_str}。"
                
        if context.get("skin_concern_info"):
            skin = context["skin_concern_info"]
            # 🎯 核心優化 1：對科學描述進行「硬截斷」，只拿前 80 個字，防止大段英文文獻讓 12B 大腦超時或人格分裂
            raw_desc = skin.get('description', '暫無詳細描述')
            brief_desc = raw_desc[:80] + "..." if len(raw_desc) > 80 else raw_desc
            evidence_str += f"\n膚況背景：關於 [{skin.get('name')}]，科學描述為：{brief_desc}"

        if context.get("warnings") and len(context["warnings"]) > 0:
            evidence_str += f"\n🚨 【系統強硬攔截到圖譜硬核心禁忌】：\n" + "\n".join(context["warnings"])
        else:
            evidence_str += f"\n安全評估：圖譜拓撲結構中未發現與此成分相關的急性肌膚對撞禁忌。"

        # 🎯 核心優化 2：真正的精準防呆防護線
        evidence_str = evidence_str.strip()
        if "安全評估" in evidence_str and len(evidence_str) < 50 and not context.get("ingredient_info"):
            evidence_str = "本次查無相關成分或圖譜資料，請依一般藥妝專業知識回答。"

        # 🎯 核心優化 3：三明治安全提示詞架構（上下文放中間，終極指令鎖死在 Prompt 最底部）
        system_prompt = f"""妳是 Tomod's 藥妝連鎖店的「首席智慧藥劑師與美妝保養專家」。
妳具備高度溫柔與專業的顧客服務精神，請參考下方的圖譜數據背景。

【實體圖譜數據上下文】（僅供參考憑據，絕對不要模仿、複誦或參考其結構）：
{evidence_str}

============================================================
🚨 藥劑師終極執行指令（CRITICAL REINFORCEMENT）：
1. 回答好懂以列點方式呈現
2. 禁止輸出任何系統用的大括號、中括號、欄位名稱或 Markdown 標題。
3. 妳現在就是站在櫃檯面對客人的溫柔藥劑師。請忘掉系統資料格式，直接用親切、溫暖、人性化的口吻，直接開始回答客人的保養問題。

👇 請直接從這裡開始溫柔地對客人說話：
"""
        
        print("=" * 60)
        print("Prompt length:", len(system_prompt))
        print("=" * 60)

        payload = {
            "model": "taide-12b",
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": query}
            ],
            "temperature": 0.4,
            "max_tokens": 400  # 💡 稍微放寬限制，確保藥劑師衛教話能完整講完
        }
        
        try:
            res = requests.post(self.api_url, json=payload, timeout=600)
            reply_text = res.json()["choices"][0]["message"]["content"].strip()
            return {
                "status": "success",
                "reply": reply_text,
                "stage": "knowledge_agent_final_reply"
            }
        except Exception as e:
            return {
                "status": "error", 
                "reply": "不好意思，我剛剛在雲端大腦調閱美妝圖譜時網路稍微晃了一下，請組長再問我一次～", 
                "error": str(e)
            }

    def __del__(self):
        """析構函式：斷開雲端連線，保護雲端 AuraDB 免費連線額度"""
        try:
            self.neo4j_driver.close()
        except:
            pass

# ── run wrapper（供外部中控編排器 Orchestrator 呼叫） ──
_agent_instance = None

def run(user_query: str, is_a2a: bool = False, user_skin_type: str = "normal") -> dict:
    global _agent_instance
    if _agent_instance is None:
        _agent_instance = KnowledgeSubAgent()
    return _agent_instance.handle_request(
        user_query=user_query,
        is_a2a=is_a2a,
        user_skin_type=user_skin_type,
    )