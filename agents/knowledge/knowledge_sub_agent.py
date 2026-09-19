"""Knowledge Agent：Graph RAG 檢索與 TAIDE 最終回答生成。"""
from dotenv import load_dotenv

load_dotenv()

import os
import sys
import time

from neo4j import GraphDatabase
from openai import OpenAI


BASE_PATH = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "../../")
)
if BASE_PATH not in sys.path:
    sys.path.insert(0, BASE_PATH)

from core.observability import observe_pipeline_stage
from tools.agent.intent_parser import parse_intent
from tools.search.ingredient_extractor import taide_extractor
from tools.search.ingredient_tool import ingredient_lookup_tool
from tools.search.knowledge_intent import knowledge_intent_parser
from tools.search.risk_rule_tool import risk_rule_tool
from tools.search.skinconcern_tool import skin_tool


class KnowledgeSubAgent:
    def __init__(self):
        self.neo4j_uri = os.getenv(
            "NEO4J_URI",
            "neo4j+s://d0b78ab0.databases.neo4j.io",
        )
        self.neo4j_user = os.getenv("NEO4J_USER", "").strip()
        self.neo4j_password = os.getenv("NEO4J_PASSWORD", "").strip()

        missing_neo4j = [
            name
            for name, value in (
                ("NEO4J_URI", self.neo4j_uri),
                ("NEO4J_USER", self.neo4j_user),
                ("NEO4J_PASSWORD", self.neo4j_password),
            )
            if not value
        ]
        if missing_neo4j:
            raise RuntimeError(
                "缺少必要的 Neo4j 環境變數：" + ", ".join(missing_neo4j)
            )

        self.neo4j_driver = GraphDatabase.driver(
            self.neo4j_uri,
            auth=(self.neo4j_user, self.neo4j_password),
            keep_alive=True,
        )

        openai_api_key = os.getenv("OPENAI_API_KEY", "").strip()
        if not openai_api_key:
            raise RuntimeError("缺少 OPENAI_API_KEY 環境變數")

        self.response_provider = os.getenv(
            "KNOWLEDGE_RESPONSE_PROVIDER",
            "terra",
        ).strip().lower()
        self.max_output_tokens = int(
            os.getenv("KNOWLEDGE_RESPONSE_MAX_OUTPUT_TOKENS", "384")
        )

        if self.response_provider == "terra":
            self.model = os.getenv(
                "KNOWLEDGE_RESPONSE_MODEL",
                "gpt-5.6-terra",
            ).strip() or "gpt-5.6-terra"
            self.client = OpenAI(
                api_key=openai_api_key,
                timeout=float(
                    os.getenv("TERRA_RESPONSE_TIMEOUT_SECONDS", "45")
                ),
                max_retries=int(
                    os.getenv("TERRA_RESPONSE_MAX_RETRIES", "1")
                ),
            )
        else:
            taide_api_base = os.getenv(
                "TAIDE_BASE_URL",
                "http://localhost:8000/v1",
            ).rstrip("/")
            self.model = os.getenv(
                "KNOWLEDGE_RESPONSE_MODEL",
                "taide-12b",
            ).strip() or "taide-12b"
            self.client = OpenAI(
                api_key=os.getenv("TAIDE_API_KEY", "EMPTY"),
                base_url=taide_api_base,
                timeout=float(
                    os.getenv("TAIDE_RESPONSE_TIMEOUT_SECONDS", "60")
                ),
                max_retries=0,
            )

        self.skin_tool = skin_tool
        self.risk_tool = risk_rule_tool

        # key 是 session_id；value 是該 session 的逐輪對話。
        self.conversation_history = {}
        self.max_history_turns = 20

        print(f"[Knowledge Agent] 最終回答模型：{self.model}")

    # ------------------------------------------------------------------
    # 對話歷史管理
    # ------------------------------------------------------------------

    def _get_history(self, session_id: str) -> list:
        """取得或初始化指定 session 的對話歷史。"""
        if session_id not in self.conversation_history:
            self.conversation_history[session_id] = []
        return self.conversation_history[session_id]

    def _append_history(
        self,
        session_id: str,
        role: str,
        content: str,
    ) -> None:
        """加入一則訊息，並限制保留的歷史輪數。"""
        history = self._get_history(session_id)
        history.append({"role": role, "content": content})

        max_len = self.max_history_turns * 2
        if len(history) > max_len:
            self.conversation_history[session_id] = history[-max_len:]

    def clear_history(self, session_id: str) -> None:
        """清除指定 session 的 Knowledge Agent 暫存歷史。"""
        self.conversation_history.pop(session_id, None)

    def _get_last_user_query(self, session_id: str) -> str:
        """取得指定 session 上一則使用者訊息。"""
        history = self._get_history(session_id)
        for message in reversed(history):
            if message.get("role") == "user":
                return str(message.get("content") or "")
        return ""

    def _resolve_query_for_retrieval(
        self,
        user_query: str,
        session_id: str,
    ) -> str:
        """
        只為檢索補上追問的上一句內容。

        合併後的文字不會直接拿去回覆使用者，避免模型複誦系統補上的內容。
        """
        normalized_query = user_query.strip()
        follow_up_markers = ["那", "還有", "呢", "而且", "另外"]
        is_short = len(normalized_query) <= 12
        looks_like_follow_up = is_short or any(
            normalized_query.startswith(marker)
            for marker in follow_up_markers
        )

        if not looks_like_follow_up:
            return user_query

        last_query = self._get_last_user_query(session_id)
        if not last_query:
            return user_query

        combined = f"{last_query}（延伸追問：{user_query}）"
        print(f"[Knowledge Agent] 檢索追問合併：{combined}")
        return combined

    # ------------------------------------------------------------------
    # 主流程
    # ------------------------------------------------------------------

    def handle_request(
        self,
        user_query: str,
        is_a2a: bool = False,
        user_skin_type: str = "normal",
        session_id: str = "default",
        memory_context: str = "",
        parsed_intent=None,
        on_delta=None,
    ) -> dict:
        print(
            "[Knowledge Agent] 收到請求："
            f"query={user_query!r}, a2a={is_a2a}, "
            f"skin_type={user_skin_type}, session={session_id}"
        )

        final_context = {
            "graph_raw_data": None,
            "ingredient_info": None,
            "skin_concern_info": None,
            "warnings": [],
        }

        retrieval_query = self._resolve_query_for_retrieval(
            user_query,
            session_id,
        )

        # Root Agent 已解析過時直接沿用，避免同一問題再呼叫一次 Terra。
        stage_started = time.perf_counter()
        if parsed_intent is None:
            intent_res = parse_intent(
                user_query=retrieval_query,
                model="openai/taide-12b",
            )
            parse_status = "success"
        else:
            intent_res = parsed_intent
            parse_status = "reused"
        observe_pipeline_stage(
            "knowledge",
            "intent_parse",
            stage_started,
            status=parse_status,
        )

        stage_started = time.perf_counter()
        ordered_collections = (
            knowledge_intent_parser.get_ordered_collections(
                retrieval_query
            )
        )
        observe_pipeline_stage(
            "knowledge",
            "collection_route",
            stage_started,
        )

        # risk_rules 依賴 ingredient_info，因此固定最後執行。
        if "risk_rules" in ordered_collections:
            ordered_collections = [
                collection
                for collection in ordered_collections
                if collection != "risk_rules"
            ] + ["risk_rules"]

        with self.neo4j_driver.session() as session:
            for collection in ordered_collections:
                print(
                    "[Knowledge Agent] 執行圖譜檢索："
                    f"{collection}"
                )

                if collection == "ingredients":
                    stage_started = time.perf_counter()
                    extracted_ingredient = (
                        taide_extractor.extract_ingredient(
                            retrieval_query
                        )
                    )
                    observe_pipeline_stage(
                        "knowledge",
                        "ingredient_extract",
                        stage_started,
                    )

                    if extracted_ingredient:
                        search_keyword = extracted_ingredient
                    elif intent_res and intent_res.query_expansion:
                        search_keyword = intent_res.query_expansion[0]
                    else:
                        search_keyword = retrieval_query

                    stage_started = time.perf_counter()
                    ingredient_data = (
                        ingredient_lookup_tool.get_node_data(
                            session=session,
                            keyword=search_keyword,
                        )
                    )
                    observe_pipeline_stage(
                        "knowledge",
                        "neo4j_ingredient",
                        stage_started,
                    )
                    if ingredient_data:
                        final_context["ingredient_info"] = (
                            ingredient_data
                        )

                elif collection == "skin_concerns":
                    stage_started = time.perf_counter()
                    skin_data = self.skin_tool.search_concern(
                        retrieval_query
                    )
                    observe_pipeline_stage(
                        "knowledge",
                        "neo4j_skin_concern",
                        stage_started,
                    )
                    if skin_data:
                        final_context["skin_concern_info"] = skin_data

                elif collection == "risk_rules":
                    ingredient_info = final_context.get(
                        "ingredient_info"
                    )
                    current_ingredient = (
                        ingredient_info.get("name_zh")
                        if ingredient_info
                        else None
                    )

                    if current_ingredient:
                        stage_started = time.perf_counter()
                        warnings_found = (
                            self.risk_tool.check_ingredient_risk(
                                session,
                                current_ingredient,
                                user_skin_type,
                            )
                        )
                        observe_pipeline_stage(
                            "knowledge",
                            "neo4j_risk_rules",
                            stage_started,
                        )
                        if warnings_found:
                            final_context["warnings"].extend(
                                warnings_found
                            )
                            final_context["graph_raw_data"] = {
                                "status": "risk_triggered",
                                "warnings": warnings_found,
                            }

        if is_a2a:
            return {
                "status": "success",
                "payload": final_context,
            }

        reply_result = self._generate_final_pharmacist_reply(
            query=user_query,
            context=final_context,
            session_id=session_id,
            memory_context=memory_context,
            on_delta=on_delta,
        )
        reply_result["payload"] = final_context
        return reply_result

    # ------------------------------------------------------------------
    # 回覆生成
    # ------------------------------------------------------------------

    def _build_evidence(self, context: dict) -> str:
        """將圖譜結果整理成只提供給模型參考的文字。"""
        evidence_parts = []

        ingredient_info = context.get("ingredient_info")
        if ingredient_info:
            ingredient_name = ingredient_info.get(
                "name_zh",
                "未知成分",
            )
            ingredient_name_en = ingredient_info.get(
                "name_en",
                "無",
            )
            ingredient_type = ingredient_info.get(
                "ingredient_type",
                "一般",
            )
            evidence_parts.append(
                "成分知識："
                f"{ingredient_name}（英文名：{ingredient_name_en}），"
                f"屬於 {ingredient_type} 類配方原料。"
            )

            benefits = ingredient_info.get("benefits")
            if benefits:
                if isinstance(benefits, list):
                    benefits_text = "、".join(
                        str(item) for item in benefits
                    )
                else:
                    benefits_text = str(benefits)
                evidence_parts.append(
                    f"已知護膚成效：{benefits_text}。"
                )

        skin_info = context.get("skin_concern_info")
        if skin_info:
            raw_description = str(
                skin_info.get("description") or "暫無詳細描述"
            )
            brief_description = (
                f"{raw_description[:80]}..."
                if len(raw_description) > 80
                else raw_description
            )
            evidence_parts.append(
                "膚況背景："
                f"{skin_info.get('name', '未知膚況')}："
                f"{brief_description}"
            )

        warnings = context.get("warnings") or []
        if warnings:
            evidence_parts.append(
                "安全注意事項：\n"
                + "\n".join(str(item) for item in warnings)
            )
        else:
            evidence_parts.append(
                "目前的圖譜結果沒有提供明確的成分禁忌。"
            )

        evidence = "\n".join(evidence_parts).strip()
        if not ingredient_info and not skin_info:
            return (
                "本次查無直接相關的圖譜資料，"
                "請依一般藥妝與皮膚照護知識回答，"
                "並避免做確定的疾病診斷。"
            )
        return evidence

    def _build_system_prompt(
        self,
        evidence: str,
        memory_context: str,
    ) -> str:
        """建立 TAIDE 最終回答使用的 system prompt。"""
        relevant_memory = (
            (memory_context or "").strip()[:6000]
            or "沒有可用的相關歷史紀錄"
        )

        return f"""
妳是藥妝連鎖店的藥劑師與臉部保養知識專家。

妳的任務是針對使用者最新一則訊息，直接回答相關的肌膚、成分、功效、使用方式及安全注意事項。

【知識圖譜資料】
以下內容只能作為回答依據，不得模仿其格式、複誦欄位，或向使用者提到資料來源：

{evidence}

【可能相關的歷史紀錄】
以下內容僅可在影響安全性或適用性，或使用者明確詢問本對話前文時使用：

{relevant_memory}

歷史紀錄使用規則：

1. 最新一則使用者訊息是主要回答的目標。
2. 歷史紀錄可協助避開不適合的成分、產品或使用方式；使用者明確詢問本對話前文時，也可回答該項事實。
3. 不得主動摘要、複述或提醒使用者過去說過什麼；只有明確詢問時才簡潔引用必要內容。
4. 未被詢問時，禁止使用「您之前提到」、「根據先前紀錄」、「我記得您」等客服式句型。
5. 如果歷史紀錄與本輪問題沒有直接關係，必須完全忽略。
6. 本輪明確描述與歷史紀錄衝突時，以本輪訊息為準。
7. 不得捏造歷史，也不得提到 GetZep、memory、context、資料庫或系統紀錄。

回答規則：

1. 禁止任何形式的問候、寒暄或客服開場，包括「嗨」、「你好」、「您好」。
2. 禁止重述、改寫或確認使用者已經說過的內容。
3. 禁止使用「我注意到你」、「聽起來你」、「你提到」、「了解到你」等句型。
4. 禁止沒有實際資訊的過場語，例如「這很常見」、「別擔心」、「我們可以先從幾個方面處理」。
5. 第一個句子必須直接提供判斷、重點知識或最重要的處理方式。
6. 只回答本輪問題，不要自行延伸到使用者沒有詢問的其他症狀、痘印、商品推薦或完整保養流程。
7. 如果使用者只是描述一個症狀，只回答可能的狀況、目前最重要的處理方式，以及必要的就醫警訊。
8. 不要做確定的疾病診斷，使用「可能」、「通常」、「較像」等適當說法。
9. 除非缺少資訊會明顯影響答案，否則不要反問。
10. 確實需要確認時，一次最多詢問一個最關鍵的問題。
11. 沒有被要求推薦商品時，不得主動列出商品。
12. 沒有被要求介紹痘印時，不得自行延伸到淡痘印或美白成分。
13. 使用自然、簡潔、口語的繁體中文。
14. 使用二至四個短段落回答，不要使用 Markdown 標題。
15. 預設不要大量列點；只有操作步驟較多或使用者要求整理時才使用列點。
16. 不要使用客服式結尾，例如「希望對您有幫助」、「有其他問題隨時問我」。
17. 不得輸出系統欄位、大括號、中括號、JSON 或內部資料結構。
18. 當問題涉及國家、城市、旅行、季節、氣候或天氣時，不可只給通用保養建議。

19. 回答旅行與膚況問題時，依序處理：
    - 先直接回答是否可能影響膚況。
    - 區分不同季節可能造成的影響。
    - 說明使用者可以採取的具體做法。
    - 如果缺少城市或出發月份，結尾只問一個必要問題。

20. 不要把不同國家的回答寫成幾乎相同的內容。
    必須指出該地區具有辨識度的氣候特徵，但不得捏造即時天氣或數字。

21. 使用者使用「那韓國呢」「那冬天呢」等接續問法時，
    必須延續上一輪比較主題，不要重新從頭介紹。

22. 若沒有可靠的即時天氣資料，只能描述一般季節氣候，
    不得假裝知道目前天氣、濕度或未來預報。

23. 不要提供與問題無關的商品推薦。
    使用者詢問氣候與長痘關係時，回答原因及保養原則即可。

24. 如果現有知識不足、資料可能過時，必須先查詢官方網站，取得資料後再回答。

25. 不可將論壇、社群貼文、購物平台、內容農場或沒有來源的部落格，當成主要事實依據。

26. 使用官方資料時：
    - 只引用和本輪問題直接相關的內容。
    - 不得捏造數據、研究結果、網址或引用來源。

27. 查詢天氣與旅行膚況時，優先使用旅遊地點的官方氣象機關。
    例如日本使用日本氣象廳、韓國使用韓國氣象廳、臺灣使用中央氣象署。


回答前自行檢查：

- 是否直接回答最新訊息？
- 是否重複了使用者的原句？
- 是否不必要地提到歷史紀錄？
- 是否加入使用者沒有詢問的內容？
- 是否出現問候或客服式結尾？

只輸出最後要顯示給使用者的回答，不要解釋思考或判斷流程。
""".strip()

    def _generate_final_pharmacist_reply(
        self,
        query: str,
        context: dict,
        session_id: str = "default",
        memory_context: str = "",
        on_delta=None,
    ) -> dict:
        evidence = self._build_evidence(context)
        history = self._get_history(session_id)
        recent_user_messages = [
            message
            for message in history
            if message.get("role") == "user"
        ][-4:]
        recent_context = "\n".join(
            "使用者曾說：" + str(message.get("content") or "")[:600]
            for message in recent_user_messages
        )
        combined_memory = "\n\n".join(
            part
            for part in (
                recent_context,
                (memory_context or "").strip(),
            )
            if part
        )
        system_prompt = self._build_system_prompt(
            evidence,
            combined_memory,
        )

        messages = [
            {"role": "system", "content": system_prompt},
            {
                "role": "user",
                "content": f"【本輪唯一要回答的問題】\n{query}",
            },
        ]

        print("=" * 60)
        print(
            f"Session: {session_id} | "
            f"歷史輪數: {len(history) // 2} | "
            f"Prompt length: {len(system_prompt)} | "
            f"Model: {self.model}"
        )
        print("=" * 60)

        stage_started = time.perf_counter()
        try:
            if self.response_provider == "terra":
                response_kwargs = {
                    "model": self.model,
                    "instructions": system_prompt,
                    "input": [messages[-1]],
                    "reasoning": {
                        "effort": os.getenv(
                            "TERRA_RESPONSE_REASONING_EFFORT",
                            "none",
                        )
                    },
                    "text": {"verbosity": "low"},
                    "max_output_tokens": self.max_output_tokens,
                    "store": False,
                }
                if on_delta is None:
                    response = self.client.responses.create(
                        **response_kwargs,
                    )
                    reply_text = (response.output_text or "").strip()
                else:
                    chunks = []
                    stream = self.client.responses.create(
                        **response_kwargs,
                        stream=True,
                    )
                    for event in stream:
                        if getattr(event, "type", "") != "response.output_text.delta":
                            continue
                        delta = getattr(event, "delta", "") or ""
                        if not delta:
                            continue
                        chunks.append(delta)
                        on_delta(delta)
                    reply_text = "".join(chunks).strip()
            else:
                response_kwargs = {
                    "model": self.model,
                    "messages": messages,
                    "max_tokens": self.max_output_tokens,
                }
                if on_delta is None:
                    response = self.client.chat.completions.create(
                        **response_kwargs,
                    )
                    reply_text = (
                        response.choices[0].message.content or ""
                    ).strip()
                else:
                    chunks = []
                    stream = self.client.chat.completions.create(
                        **response_kwargs,
                        stream=True,
                    )
                    for chunk in stream:
                        if not chunk.choices:
                            continue
                        delta = chunk.choices[0].delta.content or ""
                        if not delta:
                            continue
                        chunks.append(delta)
                        on_delta(delta)
                    reply_text = "".join(chunks).strip()

            if not reply_text:
                raise RuntimeError(f"{self.model} 沒有回傳回答內容")

            observe_pipeline_stage(
                "knowledge",
                f"final_generation_{self.response_provider}",
                stage_started,
            )

            self._append_history(session_id, "user", query)
            self._append_history(
                session_id,
                "assistant",
                reply_text,
            )

            return {
                "status": "success",
                "reply": reply_text,
                "stage": "knowledge_agent_final_reply",
            }
        except Exception as error:
            observe_pipeline_stage(
                "knowledge",
                f"final_generation_{self.response_provider}",
                stage_started,
                status="error",
            )
            return {
                "status": "error",
                "reply": (
                    "目前暫時無法完成知識查詢，請稍後再試一次。"
                ),
                "error": str(error),
            }

    def __del__(self):
        try:
            self.neo4j_driver.close()
        except Exception:
            pass


# 供 Root Agent Orchestrator 呼叫的單例 wrapper。
_agent_instance = None


def run(
    user_query: str,
    is_a2a: bool = False,
    user_skin_type: str = "normal",
    session_id: str = "default",
    memory_context: str = "",
    parsed_intent=None,
    on_delta=None,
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
        parsed_intent=parsed_intent,
        on_delta=on_delta,
    )
