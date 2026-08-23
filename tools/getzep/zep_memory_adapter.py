"""
ZepMemoryAdapter
================
取代原本的 GlobalMemory，但保留相同介面（get / update_from_intent / save / to_summary），
讓 RootAgentOrchestrator 幾乎不用改動呼叫方式。

儲存策略：
- 結構化欄位（skin_type / concerns / budget_range / disliked_ingredients / preferred_categories）
  存在 Zep User 物件的 metadata 裡（相當於原本 GlobalMemory 的持久化角色）
- 對話歷史 + 知識圖譜事實抽取，走 Zep Thread（add_messages / get_user_context），
  這是 GlobalMemory 原本沒有、但 Zep 額外多出來的能力
"""
from copy import deepcopy

from tools.getzep.zep_connection import get_zep_client
from zep_cloud.types import Message

DEFAULT_PROFILE = {
    "skin_type": None,
    "concerns": [],
    "budget_range": None,
    "disliked_ingredients": [],
    "preferred_categories": [],
    "product_experiences": [],
    "avoid_preferences": [],
    "preferred_features": [],
}


class ZepMemoryAdapter:

    def __init__(self, user_id: str):
        self.user_id = user_id
        self.thread_id = f"thread_{user_id}"
        self.client = get_zep_client()
        self._profile = deepcopy(DEFAULT_PROFILE)
        self._ensure_user_and_thread()
        self._load_profile()

    # ------------------------------------------------------------------
    # 內部初始化
    # ------------------------------------------------------------------
    def _ensure_user_and_thread(self):
        try:
            self.client.user.add(user_id=self.user_id, email=f"{self.user_id}@example.com")
        except Exception:
            pass  # user 已存在屬正常情況
        try:
            self.client.thread.create(thread_id=self.thread_id, user_id=self.user_id)
        except Exception:
            pass  # thread 已存在屬正常情況

    def _load_profile(self):
        try:
            user = self.client.user.get(user_id=self.user_id)
            metadata = getattr(user, "metadata", None) or {}
            saved_profile = metadata.get("profile")
            if saved_profile:
                self._profile.update(saved_profile)
        except Exception as e:
            print(f"[ZepMemoryAdapter] 讀取 profile 失敗（可能是新使用者，屬正常情況）：{e}")

    # ------------------------------------------------------------------
    # 與 GlobalMemory 相容的介面
    # ------------------------------------------------------------------
    def get(self, key, default=None):
        return self._profile.get(key, default)

    def set(self, key, value):
        """更新記憶體中的結構化欄位；由 save() 決定何時持久化。"""
        self._profile[key] = value

    def update_from_intent(self, intent):
        """比照原本 GlobalMemory.update_from_intent 的語意，從 IntentParseResult 更新結構化欄位"""
        if intent is None:
            return

        if intent.skin_type and intent.skin_type.value != "unknown":
            self._profile["skin_type"] = intent.skin_type.value

        if intent.concern:
            merged = self._profile.get("concerns", []) + list(intent.concern)
            # 去重且保留順序，只留最近 5 個
            self._profile["concerns"] = list(dict.fromkeys(merged))[-5:]

        if getattr(intent, "budget_range", None):
            self._profile["budget_range"] = intent.budget_range

        if intent.product_category and intent.product_category.value != "不明":
            cats = self._profile.get("preferred_categories", [])
            if intent.product_category.value not in cats:
                cats.append(intent.product_category.value)
            self._profile["preferred_categories"] = cats[-5:]

    def record_product_experience(
        self,
        product_name: str,
        brand_name: str = "",
        sentiment: str = "unknown",
        attributes: list = None,
        avoid_preferences: list = None,
        preferred_features: list = None,
    ):
        """保存使用者明確說過的商品經驗與偏好，供後續推薦穩定使用。"""
        product_name = (product_name or "").strip()
        brand_name = (brand_name or "").strip()
        attributes = [str(x).strip() for x in (attributes or []) if str(x).strip()]
        avoid_preferences = [
            str(x).strip() for x in (avoid_preferences or []) if str(x).strip()
        ]
        preferred_features = [
            str(x).strip() for x in (preferred_features or []) if str(x).strip()
        ]

        if not product_name:
            return

        experiences = list(self._profile.get("product_experiences") or [])
        entry = {
            "product_name": product_name,
            "brand_name": brand_name,
            "sentiment": sentiment if sentiment in (
                "positive", "negative", "neutral", "unknown"
            ) else "unknown",
            "attributes": list(dict.fromkeys(attributes))[:10],
        }

        # 相同商品與相同感受不重複存。
        if entry not in experiences:
            experiences.append(entry)
        self._profile["product_experiences"] = experiences[-20:]

        old_avoid = list(self._profile.get("avoid_preferences") or [])
        old_preferred = list(self._profile.get("preferred_features") or [])
        self._profile["avoid_preferences"] = list(
            dict.fromkeys(old_avoid + avoid_preferences)
        )[-20:]
        self._profile["preferred_features"] = list(
            dict.fromkeys(old_preferred + preferred_features)
        )[-20:]
        self.save()

    def save(self):
        """把目前的 profile 寫回 Zep User metadata（持久化）"""
        try:
            self.client.user.update(
                user_id=self.user_id,
                metadata={"profile": self._profile},
            )
        except Exception as e:
            print(f"[ZepMemoryAdapter] 寫入 profile 失敗：{e}")

    def to_summary(self) -> str:
        """比照原本 GlobalMemory.to_summary，組成一段給 LLM 看的長期偏好摘要文字"""
        parts = []
        if self._profile.get("skin_type"):
            parts.append(f"膚質：{self._profile['skin_type']}")
        if self._profile.get("concerns"):
            parts.append(f"常見訴求：{'、'.join(self._profile['concerns'])}")
        if self._profile.get("budget_range"):
            parts.append(f"預算偏好：{self._profile['budget_range']}")
        if self._profile.get("disliked_ingredients"):
            parts.append(f"忌用成分：{'、'.join(self._profile['disliked_ingredients'])}")
        if self._profile.get("preferred_categories"):
            parts.append(f"常買品類：{'、'.join(self._profile['preferred_categories'])}")
        if self._profile.get("avoid_preferences"):
            parts.append(f"應避開偏好：{'、'.join(self._profile['avoid_preferences'])}")
        if self._profile.get("preferred_features"):
            parts.append(f"偏好特徵：{'、'.join(self._profile['preferred_features'])}")
        experiences = self._profile.get("product_experiences") or []
        if experiences:
            recent = []
            for item in experiences[-5:]:
                product_name = item.get("product_name") or "未命名商品"
                brand_name = item.get("brand_name") or ""
                display_name = (
                    f"{brand_name} {product_name}".strip()
                    if brand_name and brand_name not in product_name
                    else product_name
                )
                attributes = "、".join(item.get("attributes") or [])
                sentiment = item.get("sentiment") or "unknown"
                detail = attributes or sentiment
                recent.append(f"{display_name}（{detail}）")
            parts.append(f"商品使用經驗：{'；'.join(recent)}")
        return "；".join(parts)

    # ------------------------------------------------------------------
    # GlobalMemory 沒有、但 Zep 額外提供的能力：對話記憶 + 知識圖譜事實抽取
    # ------------------------------------------------------------------
    def add_user_message(self, content: str):
        """寫入單一使用者訊息；失敗時拋出例外，交由 Service 做降級處理。"""
        self.client.thread.add_messages(
            thread_id=self.thread_id,
            messages=[
                Message(role="user", name=self.user_id, content=content),
            ],
        )

    def add_assistant_message(self, content: str):
        """寫入單一 AI 回答；失敗時拋出例外，交由 Service 做降級處理。"""
        self.client.thread.add_messages(
            thread_id=self.thread_id,
            messages=[
                Message(role="assistant", name="Assistant", content=content),
            ],
        )

    def add_turn_to_zep(self, user_content: str, assistant_content: str):
        """舊介面相容層；新流程請改用 ConversationMemoryService。"""
        try:
            self.client.thread.add_messages(
                thread_id=self.thread_id,
                messages=[
                    Message(role="user", name=self.user_id, content=user_content),
                    Message(role="assistant", name="Assistant", content=assistant_content),
                ],
            )
        except Exception as e:
            print(f"[ZepMemoryAdapter] 寫入對話失敗：{e}")

    def get_context_block(self) -> str:
        """從 Zep 召回這位使用者的對話式 context（含知識圖譜抽取出的事實）"""
        try:
            memory = self.client.thread.get_user_context(thread_id=self.thread_id)
            return memory.context or ""
        except Exception as e:
            print(f"[ZepMemoryAdapter] 取得 context 失敗：{e}")
            return ""

    def get_history(self, lastn: int = 100) -> list:
        """取得 thread 最近的原始 user/assistant 訊息，供前端還原對話。"""
        response = self.client.thread.get(
            thread_id=self.thread_id,
            lastn=max(1, min(lastn, 200)),
        )
        messages = getattr(response, "messages", None) or []
        history = []
        for index, message in enumerate(messages):
            role = getattr(message, "role", None)
            role = getattr(role, "value", role)
            content = getattr(message, "content", None)
            if role not in ("user", "assistant") or not content:
                continue
            history.append({
                "id": getattr(message, "uuid", None) or f"zep-{index}",
                "role": role,
                "content": content,
            })
        return history

    def clear_thread(self):
        """清除這個使用者的對話 thread，但保留 User metadata/profile。"""
        self.client.thread.delete(thread_id=self.thread_id)
        self.client.thread.create(
            thread_id=self.thread_id,
            user_id=self.user_id,
        )

