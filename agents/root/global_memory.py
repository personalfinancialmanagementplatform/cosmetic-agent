"""
Global Memory
負責跨對話的使用者偏好與歷史紀錄
儲存於 MongoDB cosmetic_rag.user_memory collection
"""
import sys
sys.path.insert(0, '/var/lib/jenkins/tomod/cosmetic-agent')

from datetime import datetime
from typing import Optional
from pymongo import MongoClient
from dotenv import load_dotenv
import os

load_dotenv()

MONGO_URI = "mongodb+srv://emilyhuang2727_db_user:tMBxWs3sLp8UfUPy@cluster0.csgpxpp.mongodb.net/cosmetic_rag?appName=Cluster0"


class GlobalMemory:
    """
    跨對話的使用者記憶模組
    Root Agent 每次對話開始時讀取，結束時寫入
    """

    def __init__(self, user_id: str):
        self.user_id = user_id
        self.client = MongoClient(MONGO_URI)
        self.col = self.client['cosmetic_rag']['user_memory']
        self._cache = self._load()

    def _load(self) -> dict:
        """從 MongoDB 讀取使用者記憶"""
        doc = self.col.find_one({'user_id': self.user_id})
        if doc:
            return doc
        return self._default()

    def _default(self) -> dict:
        return {
            'user_id': self.user_id,
            'skin_type': None,           # 確認過的膚質
            'concerns': [],              # 歷史訴求
            'disliked_ingredients': [],  # 過敏/不喜歡的成分
            'preferred_categories': [],  # 常買的品類
            'budget_range': None,        # 慣用預算
            'past_queries': [],          # 最近 10 筆 query
            'session_count': 0,          # 總對話次數
            'last_seen': None,
            'created_at': datetime.utcnow().isoformat(),
        }

    def get(self, key: str, default=None):
        return self._cache.get(key, default)

    def update_from_intent(self, intent) -> None:
        """
        從 IntentParseResult 更新記憶
        每次分派完成後呼叫
        """
        # 膚質：只在明確知道時更新
        if intent.skin_type.value not in ('unknown', None):
            self._cache['skin_type'] = intent.skin_type.value

        # 訴求：累積加入，不重複
        for c in intent.concern:
            if c and c not in self._cache['concerns']:
                self._cache['concerns'].append(c)
        self._cache['concerns'] = self._cache['concerns'][-10:]  # 只保留最近10筆

        # 品類：累積加入
        cat = intent.product_category.value
        if cat and cat != '不明':
            if cat not in self._cache['preferred_categories']:
                self._cache['preferred_categories'].append(cat)
            self._cache['preferred_categories'] = self._cache['preferred_categories'][-5:]

        # 預算
        if intent.budget_range:
            self._cache['budget_range'] = intent.budget_range

        # 最近 query
        if intent.raw_query:
            self._cache['past_queries'].append({
                'query': intent.raw_query,
                'time': datetime.utcnow().isoformat(),
            })
            self._cache['past_queries'] = self._cache['past_queries'][-10:]

    def add_disliked_ingredient(self, ingredient: str) -> None:
        """使用者說過敏或不喜歡某成分"""
        if ingredient not in self._cache['disliked_ingredients']:
            self._cache['disliked_ingredients'].append(ingredient)

    def save(self) -> None:
        """寫回 MongoDB"""
        self._cache['last_seen'] = datetime.utcnow().isoformat()
        self._cache['session_count'] = self._cache.get('session_count', 0) + 1
        self.col.update_one(
            {'user_id': self.user_id},
            {'$set': self._cache},
            upsert=True
        )

    def to_summary(self) -> str:
        """
        給 intent_parser 的 long_term_summary
        讓 TAIDE 知道這個使用者的歷史偏好
        """
        parts = []
        if self._cache.get('skin_type'):
            parts.append(f"膚質：{self._cache['skin_type']}")
        if self._cache.get('concerns'):
            parts.append(f"常見訴求：{'、'.join(self._cache['concerns'][-3:])}")
        if self._cache.get('preferred_categories'):
            parts.append(f"常買品類：{'、'.join(self._cache['preferred_categories'])}")
        if self._cache.get('budget_range'):
            parts.append(f"慣用預算：{self._cache['budget_range']} 元以內")
        if self._cache.get('disliked_ingredients'):
            parts.append(f"過敏成分：{'、'.join(self._cache['disliked_ingredients'])}")
        return '；'.join(parts) if parts else ""

    def close(self):
        self.client.close()


if __name__ == '__main__':
    mem = GlobalMemory(user_id='test_user_001')
    print("讀取記憶：", mem._cache)
    print("摘要：", mem.to_summary())

    from schemas.intent import IntentParseResult, IntentType, SkinType, ProductCategory, TexturePreference
    mock_intent = IntentParseResult(
        intent_type=IntentType.FIND_PRODUCT,
        skin_type=SkinType.DRY,
        concern=['保濕', '抗老'],
        product_category=ProductCategory.MASK,
        texture_preference=TexturePreference.UNKNOWN,
        budget_range='500',
        query_expansion=['保濕', '補水'],
        raw_query='乾肌找保濕面膜預算500',
        ambiguity_score=0.1,
    )

    mem.update_from_intent(mock_intent)
    mem.save()
    print("\n儲存後摘要：", mem.to_summary())
    mem.close()