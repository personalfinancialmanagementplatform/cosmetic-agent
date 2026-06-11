from agents.skin_tracking.llm_client import LLMClient

llm = LLMClient(timeout=300)

result = llm.call(
    system_prompt="你只回覆一句話。",
    user_prompt="回覆：成功",
    max_tokens=20,
    temperature=0.0
)

print(result)