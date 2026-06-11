import json
import requests
from typing import Dict, Any


class LLMClient:
    def __init__(
        self,
        model_name: str = "taide-12b",
        base_url: str = "http://127.0.0.1:8002/v1/chat/completions",
        timeout: int = 180
    ):
        self.model_name = model_name
        self.base_url = base_url
        self.timeout = timeout

    def call(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.1,
        max_tokens: int = 1200
    ) -> str:
        payload = {
            "model": self.model_name,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ],
            "temperature": temperature,
            "max_tokens": max_tokens
        }

        res = requests.post(
            self.base_url,
            headers={"Content-Type": "application/json"},
            json=payload,
            timeout=self.timeout
        )
        res.raise_for_status()

        data = res.json()
        return data["choices"][0]["message"]["content"].strip()

    def call_json(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.0,
        max_tokens: int = 1600
    ) -> Dict[str, Any]:
        text = self.call(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            temperature=temperature,
            max_tokens=max_tokens
        )

        text = self._clean_json(text)

        try:
            return json.loads(text)
        except json.JSONDecodeError:
            raise ValueError(f"TAIDE 回傳不是合法 JSON：\n{text}")

    def _clean_json(self, text: str) -> str:
        text = text.strip()

        if text.startswith("```json"):
            text = text.replace("```json", "", 1).strip()

        if text.startswith("```"):
            text = text.replace("```", "", 1).strip()

        if text.endswith("```"):
            text = text[:-3].strip()

        return text