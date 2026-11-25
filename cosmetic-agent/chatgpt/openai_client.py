from dotenv import load_dotenv

load_dotenv()
import os
from threading import Lock

from openai import OpenAI

_client = None
_client_lock = Lock()


def _get_client() -> OpenAI:
    global _client
    if _client is None:
        with _client_lock:
            if _client is None:
                api_key = os.getenv("OPENAI_API_KEY", "").strip()
                if not api_key:
                    raise RuntimeError("缺少 OPENAI_API_KEY 環境變數")
                _client = OpenAI(api_key=api_key)
    return _client

# 模型名稱
MODEL_NAME = "gpt-5.6-terra"


def ask_model(user_query: str):
    """
    傳送使用者問題給 OpenAI 模型
    """

    response = _get_client().responses.create(
        model=MODEL_NAME,
        input=user_query
    )

    return response.output_text


# 測試
if __name__ == "__main__":
    result = ask_model("我是油性肌，最近容易長痘痘，適合使用維他命C嗎？")
    print("AI 回覆：")
    print(result)
