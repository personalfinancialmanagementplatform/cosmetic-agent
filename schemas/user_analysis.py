from pydantic import BaseModel
from typing import List, Dict


class BehaviorSummary(BaseModel):

    compare_ratio: float

    avg_decision_days: float
    
    purchase_count: int

    repeated_view_ratio: float

    discount_click_rate: float

    review_section_click_rate: float

    ingredient_section_click_rate: float

    brand_click_rate: float

    new_product_view_rate: float

    preferred_price_range: Dict

    preferred_effects: List[str]

    avoid_ingredients: List[str]


class CustomerTypeProfile(BaseModel):
    primary_type: str
    secondary_type: str

    scores: Dict[str, float]

    confidence: float


class PreferenceProfile(BaseModel):
    preference_tags: List[str]

    ranking_weights: Dict[str, float]

    presentation_strategy: Dict[str, str]