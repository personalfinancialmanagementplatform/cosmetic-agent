"""
Intent Parser 輸出 Schema
對應 Root Agent 文件 Tool (1) intent_parser
僅針對臉部保養品
"""
from enum import Enum
from typing import Optional, List
from pydantic import BaseModel, Field


class IntentType(str, Enum):
    SYMPTOM_SOLVING = "symptom_solving"       # 有肌膚困擾想解決
    FIND_PRODUCT = "find_product"             # 找特定品類商品
    RECOMMENDATION = "recommendation"         # 建議、個人化推薦
    PRICE_COMPARISON = "price_comparison"     # 比價
    UNCLEAR = "unclear"                       # 意圖不明


class SkinType(str, Enum):
    OILY = "oily"
    DRY = "dry"
    COMBINATION = "combination"
    SENSITIVE = "sensitive"
    NORMAL = "normal"
    UNKNOWN = "unknown"


class ProductCategory(str, Enum):
    CLEANSER = "洗面乳"
    TONER = "化妝水"
    MASK = "面膜"
    SERUM = "精華液"
    LOTION = "乳液"
    CREAM = "乳霜"
    COTTON_PAD = "保濕棉片"
    SUNSCREEN = "防曬乳"
    UNKNOWN = "不明"


class SkinConcern(str, Enum):
    """肌膚訴求標準化"""
    HYDRATION = "保濕"
    FIRMING = "緊緻"
    ANTI_WRINKLE = "抗皺"
    BRIGHTENING = "亮白"
    RADIANCE = "透亮"
    ANTI_AGING = "逆齡"
    SOOTHING = "舒緩"
    SENSITIVE_CARE = "舒敏"
    ACNE_CARE = "抗痘"
    OIL_CONTROL = "控油"
    PORE_CARE = "毛孔"
    WHITENING = "美白"
    DARK_SPOT = "淡斑"
    UNKNOWN = "不明"


class TexturePreference(str, Enum):
    LIGHT = "清爽"
    RICH = "滋潤"
    GEL = "凝膠"
    CREAM = "乳霜"
    OIL = "油類"
    UNKNOWN = "不明"


class IntentParseResult(BaseModel):
    """intent_parser 結構化輸出，僅針對臉部保養品"""

    intent_type: IntentType = Field(
        description="使用者意圖類型"
    )
    skin_type: SkinType = Field(
        default=SkinType.UNKNOWN,
        description="使用者膚質"
    )
    concern: List[str] = Field(
        default_factory=list,
        description="肌膚困擾或訴求，從標準清單選擇：保濕/緊緻/抗皺/亮白/透亮/逆齡/舒緩/舒敏/抗痘/控油/毛孔/美白/淡斑，全繁體中文"
    )
    product_category: ProductCategory = Field(
        default=ProductCategory.UNKNOWN,
        description="商品品類：洗面乳/化妝水/面膜/精華液/乳液/乳霜/保濕棉片/防曬乳/不明"
    )
    texture_preference: TexturePreference = Field(
        default=TexturePreference.UNKNOWN,
        description="質地偏好：清爽/滋潤/凝膠/乳霜/油類/不明"
    )
    budget_range: Optional[str] = Field(
        default=None,
        description="預算上限，純數字字串如'1000'，沒提到就是null"
    )
    brand_preference: List[str] = Field(
        default_factory=list,
        description="品牌偏好，繁體中文"
    )
    urgency_flag: bool = Field(
        default=False,
        description="使用者明確說今天、馬上、急需才是true，一般詢問是false"
    )
    ambiguity_score: float = Field(
        ge=0.0, le=1.0,
        description="意圖模糊程度，>0.7觸發clarification_tool"
    )
    query_expansion: List[str] = Field(
        default_factory=list,
        description="同義詞展開，全部繁體中文，傳給Agent2做keyword search"
    )
    raw_query: str = Field(
        description="原始user query"
    )