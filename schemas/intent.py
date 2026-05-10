"""
Intent Parser 輸出 Schema
對應 Root Agent 文件 Tool (1) intent_parser
僅針對臉部保養品
"""
from enum import Enum
from typing import Optional, List
from pydantic import BaseModel, Field


class IntentType(str, Enum):
    SYMPTOM_SOLVING = "symptom_solving"
    FIND_PRODUCT = "find_product"
    RECOMMENDATION = "recommendation"
    PRICE_COMPARISON = "price_comparison"
    UNCLEAR = "unclear"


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
    intent_type: IntentType = Field(description="使用者意圖類型")
    skin_type: SkinType = Field(default=SkinType.UNKNOWN, description="使用者膚質")
    concern: List[str] = Field(default_factory=list, description="肌膚困擾或訴求")
    product_category: ProductCategory = Field(default=ProductCategory.UNKNOWN, description="商品品類")
    texture_preference: TexturePreference = Field(default=TexturePreference.UNKNOWN, description="質地偏好")
    budget_range: Optional[str] = Field(default=None, description="預算上限")
    brand_preference: List[str] = Field(default_factory=list, description="品牌偏好")
    urgency_flag: bool = Field(default=False, description="是否急需")
    ambiguity_score: float = Field(default=1.0, ge=0.0, le=1.0, description="意圖模糊程度，由function計算")
    query_expansion: List[str] = Field(default_factory=list, description="同義詞展開")
    raw_query: str = Field(description="原始user query")


def calculate_ambiguity_score(result: IntentParseResult) -> float:
    """
    Rule-based ambiguity score 計算
    TAIDE 只負責抽取欄位，分數由此 function 決定
    滿分 1.0（完全不知道），扣到 0.0（完全明確）
    """
    score = 1.0

    if result.intent_type != IntentType.UNCLEAR:
        score -= 0.20

    if result.skin_type != SkinType.UNKNOWN:
        score -= 0.25

    if len(result.concern) >= 1:
        score -= 0.20
    if len(result.concern) >= 2:
        score -= 0.05

    if result.product_category != ProductCategory.UNKNOWN:
        score -= 0.20

    if result.budget_range is not None:
        score -= 0.05

    if len(result.query_expansion) >= 3:
        score -= 0.05

    return round(max(0.0, min(1.0, score)), 2)