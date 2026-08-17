"""Skin Tracking 模型 adapter；不載入模型、不綁定 GPU 或服務位置。"""
from __future__ import annotations

from typing import Callable, Optional


class CallableChatModel:
    """把 Jupyter Notebook 裡現有的推論函式包成 Agent 可用介面。"""

    def __init__(self, generate: Callable[[list[dict]], str]):
        self.generate = generate

    def chat(self, messages: list[dict], **_kwargs) -> str:
        output = self.generate(messages)
        if not isinstance(output, str):
            raise TypeError("Notebook model function must return str")
        return output


class OpenAICompatibleChatModel:
    """選用 adapter：僅在雲端模型有 OpenAI-compatible endpoint 時使用。"""

    def __init__(
        self,
        base_url: str,
        model: str,
        api_key: Optional[str] = None,
        timeout: int = 300,
    ):
        if not base_url:
            raise ValueError("base_url is required")
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.api_key = api_key
        self.timeout = timeout

    def chat(self, messages: list[dict], max_tokens: int = 1024, temperature: float = 0.1) -> str:
        import requests

        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        response = requests.post(
            f"{self.base_url}/v1/chat/completions",
            headers=headers,
            json={
                "model": self.model,
                "messages": messages,
                "max_tokens": max_tokens,
                "temperature": temperature,
            },
            timeout=self.timeout,
        )
        response.raise_for_status()
        return response.json()["choices"][0]["message"]["content"]
