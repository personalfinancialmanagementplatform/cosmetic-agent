"""Bounded per-conversation state; no clients or service initialization."""

import os
from typing import Optional
from schemas.intent import IntentParseResult

_MAX_SESSION_HISTORY_MESSAGES = max(
    6,
    int(os.getenv("CHAT_MAX_SESSION_HISTORY_MESSAGES", "20")),
)

_MAX_SESSION_HISTORY_CHARS = max(
    4000,
    int(os.getenv("CHAT_MAX_SESSION_HISTORY_CHARS", "12000")),
)


class ConversationState:
    def __init__(self):
        self.intent: Optional[IntentParseResult] = None
        self.product_intent: Optional[IntentParseResult] = None
        self.context_reset_turn: int = 0
        self.clarify_dimension: str = ""
        self.is_waiting_clarification: bool = False
        self.is_waiting_confirm: bool = False  # 等待使用者確認需求摘要
        self.is_waiting_rank_feedback: bool = False  # 等待使用者對排序的回饋
        self.is_waiting_experience_product: bool = False
        self.is_waiting_experience_detail: bool = False
        self.pending_product_name: str = ""
        self.is_waiting_skin_tracking: bool = False
        self.skin_session: Optional[dict] = None
        self.skin_type_skipped: bool = False
        self.history: list = []
        self.turn_count: int = 0
        self.pain_gain: dict = {}  # Pain & Gain 分析結果
        self.last_products: list = []
        self.seen_product_ids: set[str] = set()  # 上次推薦的商品列表
        self.active_flow: str = "auto"
        self.last_action: str = ""

    def add_turn(self, role: str, content: str):
        normalized_content = str(content or "")[:6000]
        self.history.append({"role": role, "content": normalized_content})
        self.history = self.history[-_MAX_SESSION_HISTORY_MESSAGES:]
        while (
            len(self.history) > 2
            and sum(len(str(turn.get("content", ""))) for turn in self.history)
            > _MAX_SESSION_HISTORY_CHARS
        ):
            self.history.pop(0)
        if role == "user":
            self.turn_count += 1

    def reset(self):
        self.__init__()
