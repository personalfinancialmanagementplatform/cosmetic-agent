# agents/knowledge/knowledge_sub_agent.py
import sys
import os
import requests
from neo4j import GraphDatabase

base_path = os.path.abspath(os.path.join(os.path.dirname(__file__), '../../'))
if base_path not in sys.path:
    sys.path.insert(0, base_path)

from tools.agent.intent_parser import parse_intent
from tools.search.knowledge_intent import knowledge_intent_parser
from tools.search.skinconcern_tool import skin_tool
from tools.search.risk_rule_tool import risk_rule_tool
from tools.search.ingredient_tool import ingredient_lookup_tool
from tools.search.ingredient_extractor import taide_extractor

class KnowledgeSubAgent:
    def __init__(self):
        self.neo4j_uri = "neo4j+s://d0b78ab0.databases.neo4j.io"
        self.neo4j_user = "neo4j"
        self.neo4j_password = "REMOVED_EXPOSED_CREDENTIAL"
        self.neo4j_driver = GraphDatabase.driver(
            self.neo4j_uri,
            auth=(self.neo4j_user, self.neo4j_password),
            keep_alive=True
        )

        self.api_url = "http://localhost:8003/v1/chat/completions"

        self.skin_tool = skin_tool
        self.risk_tool = risk_rule_tool

        # 🎯【多輪對話核心 1】用一個 dict 存每個 session 的對話歷史
        # key = session_id（例如用戶的 user_id 或前端傳來的對話 ID）
        # value = 該 session 目前累積的 messages 陣列（原始逐輪 user/assistant 對話）
        self.conversation_history = {}

        # 🎯 每個 session 最多保留幾輪對話，避免 prompt 越滾越長、超出 context 或拖慢推理
        self.max_history_turns = 20

        print("🔥 API URL =", self.api_url)

    # ------------------------------------------------------------------
    # 對話歷史管理
    # ------------------------------------------------------------------

    def _get_history(self, session_id: str) -> list:
        """取得（或初始化）某個 session 的對話歷史"""
        if session_id not in self.conversation_history:
            self.conversation_history[session_id] = []
        return self.conversation_history[session_id]

    def _append_history(self, session_id: str, role: str, content: str):
        """把新的一句話（使用者或模型）加進歷史，並做長度裁切"""
        history = self._get_history(session_id)
        history.append({"role": role, "content": content})

        # 只保留最近 N 輪（一輪 = 一個 user + 一個 assistant，所以 *2）
        max_len = self.max_history_turns * 2
        if len(history) > max_len:
            self.conversation_history[session_id] = history[-max_len:]

    def clear_history(self, session_id: str):
        """需要重置對話（例如使用者按了『開新對話』）時呼叫"""
        self.conversation_history.pop(session_id, None)

    def _get_last_user_query(self, session_id: str) -> str:
        """取得這位客人上一次問的問題（給指代消解用）"""
        history = self._get_history(session_id)
        for msg in reversed(history):
            if msg["role"] == "user":
                return msg["content"]
        return ""

    def _resolve_query_for_retrieval(self, user_query: str, session_id: str) -> str:
        """
        🎯【核心新增】追問指代消解：
        把「這句話」跟「上一句使用者問題」拼在一起，讓意圖解析／路由判斷
        能看懂「那敏感肌呢？」這種單獨看沒有任何實體關鍵字的追問。

        做法很簡單：只要偵測到這句話很短、或包含「那」「還有」「呢」等接續詞，
        就把上一句一起併入，交給 TAIDE 做關鍵字判斷；否則維持原句，
        避免把明確的新問題也硬併進舊上下文，反而稀釋掉關鍵字密度。
        """
        follow_up_markers = ["那", "還有", "呢", "而且", "另外"]
        is_short = len(user_query.strip()) <= 12
        looks_like_follow_up = is_short or any(user_query.strip().startswith(m) for m in follow_up_markers)

        if not looks_like_follow_up:
            return user_query

        last_query = self._get_last_user_query(session_id)
        if not last_query:
            return user_query

        combined = f"{last_query}（延伸追問：{user_query}）"
        print(f"   🔗 [指代消解] 偵測到追問句，合併上下文：'{combined}'")
        return combined

    # ------------------------------------------------------------------
    # 主流程
    # ------------------------------------------------------------------

    def handle_request(
        self,
        user_query: str,
        is_a2a: bool = False,
        user_skin_type: str = "normal",
        session_id: str = "default",  # 🎯【多輪對話核心 2】用來區分是誰在聊天
        memory_context: str = "",
    ) -> dict:
        print(f"\n🤖 [Knowledge Agent] 收到請求: '{user_query}' | A2A模式={is_a2a} | 膚質={user_skin_type} | session={session_id}")

        final_context = {
            "graph_raw_data": None,
            "ingredient_info": None,
            "skin_concern_info": None,
            "warnings": []
        }

        # 🎯【核心新增】圖譜檢索用的查詢字串，先做追問指代消解
        # 注意：這個 retrieval_query 只給「意圖解析／路由判斷／向量檢索」使用，
        # 真正回覆客人時，還是用原本的 user_query（避免把系統拼接的字眼講給客人聽）
        retrieval_query = self._resolve_query_for_retrieval(user_query, session_id)

        intent_res = parse_intent(user_query=retrieval_query, model="openai/taide-12b")
        ordered_collections = knowledge_intent_parser.get_ordered_collections(retrieval_query)

        # 🎯 依賴修正：risk_rules 需要 ingredient_info 才能查風險，永遠排最後執行
        if "risk_rules" in ordered_collections:
            ordered_collections = [c for c in ordered_collections if c != "risk_rules"] + ["risk_rules"]

        with self.neo4j_driver.session() as session:
            for col in ordered_collections:
                print(f"🔄 [MAS Pipeline] 依序激活圖譜檢索任務: {col}")

                if col == "ingredients":
                    # 🚀 [智慧新升級] 先丟給 TAIDE 進行強效成分提取！
                    extracted_ing = taide_extractor.extract_ingredient(retrieval_query)
                    
                    if extracted_ing:
                        print(f"🎯 [TAIDE 實體提取] 成功從長句子中精準識別出成分: '{extracted_ing}'")
                        search_keyword = extracted_ing
                    else:
                        # 保底：若 TAIDE 沒提取出來，再退回之前的 parser 或長句子
                        search_keyword = intent_res.query_expansion[0] if (intent_res and intent_res.query_expansion) else retrieval_query
                    
                

                    # 3. 拋給 Neo4j 撈數據
                    ingredient_data = ingredient_lookup_tool.get_node_data(session=session, keyword=search_keyword)
                    if ingredient_data:
                        final_context["ingredient_info"] = ingredient_data

                elif col == "skin_concerns":
                    skin_data = self.skin_tool.search_concern(retrieval_query)
                    if skin_data:
                        final_context["skin_concern_info"] = skin_data

                elif col == "risk_rules":
                    current_ing = final_context["ingredient_info"].get("name_zh") if final_context["ingredient_info"] else None
                    if current_ing:
                        warnings_found = self.risk_tool.check_ingredient_risk(session, current_ing, user_skin_type)
                        if warnings_found:
                            final_context["warnings"].extend(warnings_found)
                            final_context["graph_raw_data"] = {"status": "risk_triggered", "warnings": warnings_found}

        if is_a2a:
            return {
                "status": "success",
                "payload": final_context
            }
        else:
            reply_result = self._generate_final_pharmacist_reply(
                query=user_query,  # 給客人的回覆用原句，不用拼接過的 retrieval_query
                context=final_context,
                session_id=session_id,
                memory_context=memory_context,
            )
            reply_result["payload"] = final_context
            return reply_result

    # ------------------------------------------------------------------
    # 回覆生成
    # ------------------------------------------------------------------

    def _generate_final_pharmacist_reply(
        self,
        query: str,
        context: dict,
        session_id: str = "default",
        memory_context: str = "",
    ) -> dict:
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
            raw_desc = skin.get('description', '暫無詳細描述')
            brief_desc = raw_desc[:80] + "..." if len(raw_desc) > 80 else raw_desc
            evidence_str += f"\n膚況背景：關於 [{skin.get('name')}]，科學描述為：{brief_desc}"

        if context.get("warnings") and len(context["warnings"]) > 0:
            evidence_str += f"\n🚨 【系統強硬攔截到圖譜硬核心禁忌】：\n" + "\n".join(context["warnings"])
        else:
            evidence_str += f"\n安全評估：圖譜拓撲結構中未發現與此成分相關的急性肌膚對撞禁忌。"

        evidence_str = evidence_str.strip()
        if "安全評估" in evidence_str and len(evidence_str) < 50 and not context.get("ingredient_info"):
            evidence_str = "本次查無相關成分或圖譜資料，請依一般藥妝專業知識回答。"

        system_prompt = f"""妳是 Tomod's 藥妝連鎖店的藥劑師與美妝保養專家。
妳具備高度溫柔與專業的顧客服務精神，請參考下方的圖譜數據背景，並記得妳跟這位客人之前聊過的內容。

【實體圖譜數據上下文】（僅供參考憑據，絕對不要模仿、複誦或參考其結構）：
{evidence_str}

【與本輪問題相關的使用者歷史】
{(memory_context or "").strip()[:6000] or "沒有可用的相關歷史紀錄"}

歷史只在與目前問題相關時使用。本輪明確描述優先，不可捏造歷史，
也不可向使用者提到 GetZep、資料庫、memory 或 context。

============================================================
🚨 藥劑師終極執行指令：
1. 禁止使用「您好」「很高興為您服務」「總之」這類客服罐頭開場白/結尾，直接切入回答。
2. 禁止使用生硬的專業術語，一律換成日常生活聽得懂的說法。
3. 每一句話都要短、口語、具體。
4. 一定要用「•」開頭的列點方式呈現內容。
5. 禁止輸出任何系統用的大括號、中括號、欄位名稱或 Markdown 標題。
6. 如果客人這句話是接續前面的對話（例如「那」「還有」開頭），要記得前面聊過什麼再回答，不要當作全新問題重講一次。
============================================================
"""

        # 🎯【多輪對話核心 3】組出這次要送給 TAIDE 的完整 messages
        # 結構：system prompt（每次都放最新的圖譜證據）+ 過去歷史 + 這次的新問題
        history = self._get_history(session_id)
        messages = [{"role": "system", "content": system_prompt}] + history + [
            {"role": "user", "content": query}
        ]

        print("=" * 60)
        print(f"Session: {session_id} | 歷史輪數: {len(history)//2} | Prompt length: {len(system_prompt)}")
        print("=" * 60)

        payload = {
            "model": "taide-12b",
            "messages": messages,
            "temperature": 0.4,
            "max_tokens": 400
        }

        try:
            res = requests.post(self.api_url, json=payload, timeout=600)
            reply_text = res.json()["choices"][0]["message"]["content"].strip()

            # 🎯【多輪對話核心 4】這輪問答成功後，把「使用者的問題」跟「模型的回覆」都存進歷史
            self._append_history(session_id, "user", query)
            self._append_history(session_id, "assistant", reply_text)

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
        try:
            self.neo4j_driver.close()
        except:
            pass


# ── run wrapper（供外部中控編排器 Orchestrator 呼叫） ──
_agent_instance = None


def run(
    user_query: str,
    is_a2a: bool = False,
    user_skin_type: str = "normal",
    session_id: str = "default",
    memory_context: str = "",
) -> dict:
    global _agent_instance
    if _agent_instance is None:
        _agent_instance = KnowledgeSubAgent()
    return _agent_instance.handle_request(
        user_query=user_query,
        is_a2a=is_a2a,
        user_skin_type=user_skin_type,
        session_id=session_id,
        memory_context=memory_context,
    )