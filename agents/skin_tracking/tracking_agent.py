from agents.skin_tracking.state import SkinTrackingState
from agents.skin_tracking.prompts import AGENT_REPLY_PROMPT
from agents.skin_tracking.tools.skin_session_tool import SkinSessionTool


class SkinTrackingAgent:
    """
    主 Agent / Orchestrator
    負責：
    1. 接收使用者訊息
    2. 呼叫 LLM 做語意分析
    3. 更新 session draft
    4. 判斷是否追問 / 確認 / 寫入
    5. 產生自然語言回覆
    """
    def __init__(self, llm_client):
        self.llm_client = llm_client
        self.session_tool = SkinSessionTool(llm_client)

    def handle_message(self, state: SkinTrackingState, user_message: str) -> SkinTrackingState:
        state.last_user_message = user_message
        state.conversation_history.append({
            "role": "user",
            "content": user_message
        })

        analysis_result = self.session_tool.analyze_user_message(state, user_message)
        state.intent = analysis_result.get("intent", "unknown")

        if state.intent == "confirm_record":
            state.should_write_log = True
            state.status = "confirmed"
            if state.draft:
                state.draft.status = "confirmed"
            reply = "好的，我已確認這筆膚況紀錄，接下來可以寫入正式紀錄。"
            state.last_agent_message = reply
            state.conversation_history.append({"role": "assistant", "content": reply})
            return state

        if state.intent == "reject_record":
            state.should_write_log = False
            state.status = "collecting"
            reply = "沒問題，那我們先不要存。我可以幫你重新整理，請告訴我哪裡需要修改。"
            state.last_agent_message = reply
            state.conversation_history.append({"role": "assistant", "content": reply})
            return state

        state = self.session_tool.update_draft(state, analysis_result)

        if state.status == "ready_to_confirm":
            reply = self.session_tool.build_confirmation_summary(state)
        else:
            reply = self.generate_follow_up_reply(state, analysis_result)

        state.last_agent_message = reply
        state.conversation_history.append({"role": "assistant", "content": reply})
        return state

    def generate_follow_up_reply(self, state: SkinTrackingState, analysis_result: dict) -> str:
        user_prompt = f"""
目前日期：{state.current_date}
使用者最新訊息：
{state.last_user_message}
語意分析結果：
{analysis_result}
目前草稿：
{state.draft.model_dump() if state.draft else None}
請根據目前缺少的資訊，產生自然、簡短的下一句回覆。
如果還沒確認膚況問題，先問主要問題。
如果已確認問題但沒有部位，問部位。
如果已確認部位但沒有持續時間，問持續多久。
如果問題、部位、時間都清楚，請使用者選 1～5 嚴重程度。
一次最多問 1～2 個問題。
"""
        return self.llm_client.generate_text(
            system_prompt=AGENT_REPLY_PROMPT,
            user_prompt=user_prompt
        )


# ── run wrapper（供 orchestrator 呼叫，在 class 外面）──
def run(user_message: str, state: SkinTrackingState = None) -> dict:
    from agents.skin_tracking.llm_client import LLMClient
    if state is None:
        state = SkinTrackingState()
    llm_client = LLMClient()
    agent = SkinTrackingAgent(llm_client=llm_client)
    updated_state = agent.handle_message(state, user_message)
    return {
        "reply": updated_state.last_agent_message,
        "state": updated_state,
        "should_write_log": updated_state.should_write_log,
        "status": updated_state.status,
    }