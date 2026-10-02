"""
Conversation Title Service
==========================

使用 Terra 根據每個對話的第一句真實使用者訊息，產生簡短繁體中文標題。

設計原則：

1. 只處理第一句真實使用者訊息。
2. 排除 cycle_、confirm_、skip 等前端／後端內部控制指令。
3. Terra 失敗時使用本機規則產生備援標題，不能影響聊天功能。
4. 支援不同版本 ZepMemoryAdapter 的標題寫入方法。
5. API Key 從 OPENAI_API_KEY 讀取，不寫死在程式碼中。
"""

from __future__ import annotations

import os
import re
from typing import Any, Iterable

from openai import OpenAI


DEFAULT_MODEL = os.getenv(
    "CONVERSATION_TITLE_MODEL",
    "gpt-5.6-terra",
)


TITLE_SYSTEM_PROMPT = """
你是 BLINK AI 的對話標題產生器。

請根據使用者的第一句訊息，產生一個簡短的繁體中文對話標題。

規則：
1. 標題以 4～10 個中文字為主，必要時可保留 A 酸、B3、CICA 等名稱。
2. 優先保留最重要的臉部部位、症狀、成分、商品類型或目的。
3. 刪除「我想問」、「請問」、「可以幫我」、「我最近」、「想找適合的」等贅詞。
4. 不要使用完整句子，不要加入敬語。
5. 不要加入引號、句號、emoji、Markdown 或任何解釋。
6. 只能輸出標題本身。
7. 如果訊息很長或包含多個主題，只保留最先出現、最明確的主要需求，不要嘗試摘要全部內容。

範例：
輸入：我最近臉頰一直長痘痘，想找適合的保養品
輸出：臉頰長痘痘

輸入：我想問 A 酸主要有什麼功用
輸出：A酸功用

輸入：可以推薦比較清爽的保濕面膜嗎
輸出：清爽保濕面膜

輸入：我的鼻翼最近容易泛紅脫皮
輸出：鼻翼泛紅脫皮
""".strip()


FLOW_TITLE_PREFIXES = {
    "product_search": "找產品",
    "skin_record": "膚況紀錄",
    "skin_consult": "膚況諮詢",
    "customer_quiz": "消費測驗",
    "general": "一般對話",
}


class ConversationTitleService:
    """產生並保存單一對話的標題。"""

    def __init__(
        self,
        model: str = DEFAULT_MODEL,
        api_key: str | None = None,
        max_title_chars: int = 12,
    ) -> None:
        self.model = model
        self.api_key = (
            api_key
            or os.getenv("OPENAI_API_KEY", "")
        ).strip()
        self.max_title_chars = max(6, max_title_chars)
        self.client = (
            OpenAI(api_key=self.api_key)
            if self.api_key
            else None
        )

    def _log(
        self,
        stage: str,
        message: str,
    ) -> None:
        print(
            f"[ConversationTitleService/{stage}] "
            f"{message}"
        )

    @staticmethod
    def normalize_message(
        message: str | None,
    ) -> str:
        return re.sub(
            r"\s+",
            " ",
            str(message or "").strip(),
        )

    @classmethod
    def is_real_user_message(
        cls,
        message: str | None,
    ) -> bool:
        text = cls.normalize_message(message)

        if not text:
            return False

        lowered = text.lower()

        if lowered.startswith(
            (
                "cycle_",
                "confirm_",
            )
        ):
            return False

        if lowered in {
            "skip",
            "跳過",
            "⏭️ 跳過",
            "我要記錄膚況",
            "我要紀錄膚況",
            "我要記錄今天的膚況",
            "我要紀錄今天的膚況",
            "開始記錄膚況",
            "開始紀錄膚況",
        }:
            return False

        return True

    @staticmethod
    def _message_role(
        message: Any,
    ) -> str:
        if isinstance(message, dict):
            return str(
                message.get("role", "")
            ).lower()

        return str(
            getattr(message, "role", "")
        ).lower()

    @staticmethod
    def _message_content(
        message: Any,
    ) -> str:
        if isinstance(message, dict):
            return str(
                message.get("content", "")
            )

        return str(
            getattr(message, "content", "")
        )

    def has_existing_user_message(
        self,
        adapter: Any,
    ) -> bool:
        """
        在本輪訊息寫入前檢查目前 thread 是否已經有真實 user message。

        若 Adapter 沒有 get_history，改用 False，並交由 Adapter 的
        set-if-default／touch_conversation 防止覆蓋既有標題。
        """

        get_history = getattr(
            adapter,
            "get_history",
            None,
        )

        if not callable(get_history):
            return False

        try:
            try:
                history: Iterable[Any] = get_history(
                    lastn=50,
                )
            except TypeError:
                history = get_history(50)

            for message in history or []:
                if self._message_role(message) not in {
                    "user",
                    "human",
                }:
                    continue

                if self.is_real_user_message(
                    self._message_content(message)
                ):
                    return True

        except Exception as error:
            self._log(
                "WARNING",
                f"檢查既有訊息失敗，交由 Adapter 防止覆寫：{error}",
            )

        return False

    def _clean_generated_title(
        self,
        value: str | None,
    ) -> str:
        title = self.normalize_message(value)

        title = re.sub(
            r"^(標題|對話標題)\s*[:：]\s*",
            "",
            title,
            flags=re.IGNORECASE,
        )

        title = title.strip(
            " \t\r\n\"'「」『』【】[]()（）。，、！？!?:：;；*_`#"
        )

        if not title:
            return ""

        return title[: self.max_title_chars]

    def _fallback_title(
        self,
        first_message: str,
    ) -> str:
        text = self.normalize_message(
            first_message
        )

        text = re.sub(
            r"^(請問|我想問|想問|可以幫我|能不能幫我|麻煩幫我|我最近|最近)",
            "",
            text,
        ).strip()

        text = re.split(
            r"[，。！？!?；;\n]",
            text,
            maxsplit=1,
        )[0].strip()

        text = re.sub(
            r"(想找適合的保養品|想找保養品|有什麼功用|是什麼)$",
            lambda match: (
                "功用"
                if "功用" in match.group(0)
                else ""
            ),
            text,
        ).strip()

        return (
            self._clean_generated_title(text)
            or "新對話"
        )

    @classmethod
    def _infer_flow(
        cls,
        first_message: str,
    ) -> str:
        """替首頁自由輸入判斷最接近的對話分類。"""
        text = cls.normalize_message(first_message).lower()

        if re.search(
            r"(記錄|紀錄|追蹤|今天.*膚況|膚況.*今天|第\s*[一二三四五六七八九十0-9]+\s*天)",
            text,
        ):
            return "skin_record"

        if re.search(
            r"(找|推薦|挑|比較|預算|價格|哪款|產品|商品|面膜|防曬|洗面|精華|乳液|化妝水)",
            text,
        ):
            return "product_search"

        if re.search(
            r"(為什麼|怎麼|如何|是什麼|差在哪|能不能|可以嗎|成分|痘|粉刺|泛紅|乾燥|脫皮|刺痛|敏感|出油|毛孔|搔癢|斑|疤)",
            text,
        ):
            return "skin_consult"

        return "general"

    @classmethod
    def _resolved_flow(
        cls,
        flow: str | None,
        first_message: str,
    ) -> str:
        normalized = str(flow or "").strip().lower()

        if normalized in FLOW_TITLE_PREFIXES:
            return normalized

        return cls._infer_flow(first_message)

    def _with_flow_prefix(
        self,
        title: str,
        flow: str | None,
        first_message: str,
    ) -> str:
        resolved = self._resolved_flow(flow, first_message)
        prefix = FLOW_TITLE_PREFIXES[resolved]
        core = self._clean_generated_title(title)

        if not core or core == "新對話":
            return prefix

        return f"{prefix}｜{core}"

    def generate_title(
        self,
        first_message: str,
    ) -> str:
        message = self.normalize_message(
            first_message
        )

        if not self.is_real_user_message(message):
            return ""
        if os.getenv("CONVERSATION_TITLE_USE_LLM", "0").strip().lower() not in {
            "1", "true", "yes", "on",
        }:
            self._log(
                "FAST_PATH",
                "使用本機規則產生標題，避免阻塞主要回答流程",
            )
            return self._fallback_title(message)

        if self.client is None:
            self._log(
                "FALLBACK",
                "未設定 OPENAI_API_KEY，使用本機備援標題",
            )
            return self._fallback_title(message)

        try:
            response = self.client.responses.create(
                model=self.model,
                instructions=TITLE_SYSTEM_PROMPT,
                input=message,
                max_output_tokens=40,
            )

            title = self._clean_generated_title(
                response.output_text
            )

            if title:
                self._log(
                    "GENERATED",
                    f"title={title!r}",
                )
                return title

        except Exception as error:
            self._log(
                "WARNING",
                f"Terra 標題產生失敗，改用備援標題：{error}",
            )

        return self._fallback_title(message)

    def _save_title(
        self,
        adapter: Any,
        title: str,
    ) -> bool:
        """
        依序支援目前專案可能存在的 Adapter 方法。

        建議 Adapter 提供：
            set_conversation_title_if_default(title)

        舊版可繼續使用：
            touch_conversation(first_message=title)
        """

        method_names = (
            "set_conversation_title_if_default",
            "set_conversation_title",
            "update_conversation_title",
        )

        for method_name in method_names:
            method = getattr(
                adapter,
                method_name,
                None,
            )

            if not callable(method):
                continue

            try:
                try:
                    result = method(
                        title=title,
                    )
                except TypeError:
                    result = method(title)

                return result is not False

            except Exception as error:
                self._log(
                    "WARNING",
                    f"{method_name} 寫入失敗：{error}",
                )
                return False

        touch = getattr(
            adapter,
            "touch_conversation",
            None,
        )

        if callable(touch):
            try:
                try:
                    result = touch(
                        first_message=title,
                    )
                except TypeError:
                    result = touch(title)

                return result is not False

            except Exception as error:
                self._log(
                    "WARNING",
                    f"touch_conversation 寫入失敗：{error}",
                )
                return False

        self._log(
            "WARNING",
            "ZepMemoryAdapter 沒有可用的對話標題寫入方法",
        )
        return False

    def maybe_title_conversation(
        self,
        adapter: Any,
        first_message: str,
        flow: str | None = None,
    ) -> str:
        """
        若這是目前 thread 的第一句真實使用者訊息，就產生並保存標題。

        成功時回傳標題；不需處理或保存失敗時回傳空字串。
        """

        if not self.is_real_user_message(
            first_message
        ):
            return ""

        if self.has_existing_user_message(
            adapter
        ):
            return ""

        title = self._with_flow_prefix(
            self.generate_title(first_message),
            flow,
            first_message,
        )

        if not title:
            return ""

        if not self._save_title(
            adapter,
            title,
        ):
            return ""

        self._log(
            "SAVED",
            f"thread_id={getattr(adapter, 'thread_id', '')}, title={title!r}",
        )

        return title
