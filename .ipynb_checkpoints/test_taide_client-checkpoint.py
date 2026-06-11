import requests


class TaideClient:
    def __init__(self, base_url="http://localhost:8000", model="taide-12b", timeout=120):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout = timeout

    def chat(self, messages, max_tokens=500, temperature=0.1) -> str:
        response = requests.post(
            f"{self.base_url}/v1/chat/completions",
            json={
                "model": self.model,
                "messages": messages,
                "max_tokens": max_tokens,
                "temperature": temperature
            },
            timeout=self.timeout
        )
        response.raise_for_status()
        return response.json()["choices"][0]["message"]["content"]


taide = TaideClient()

reply = taide.chat([
    {
        "role": "system",
        "content": "你是三友藥妝的膚況紀錄助理，請用繁體中文簡短回答。"
    },
    {
        "role": "user",
        "content": "我今天兩頰有點乾，請回覆一句溫暖但不要醫療診斷的話。"
    }
])

print(reply)