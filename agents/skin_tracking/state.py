from typing import Optional, List, Dict, Any, Literal
from pydantic import BaseModel, Field
from datetime import datetime


SkinConcern = Literal[
    "acne",
    "redness",
    "dryness",
    "oiliness",
    "sensitivity",
    "itchiness",
    "peeling",
    "dark_spots",
    "dullness",
    "pores",
    "blackheads",
    "whiteheads",
    "unknown"
]

SkinArea = Literal[
    "forehead",
    "left_cheek",
    "right_cheek",
    "chin",
    "nose",
    "jawline",
    "around_mouth",
    "around_eyes",
    "full_face",
    "unknown"
]

SessionStatus = Literal[
    "collecting",
    "ready_to_confirm",
    "confirmed",
    "cancelled"
]


class SkinConcernDraft(BaseModel):
    concern: SkinConcern = "unknown"
    areas: List[SkinArea] = Field(default_factory=list)
    severity: Optional[int] = None
    duration: Optional[str] = None
    symptoms: List[str] = Field(default_factory=list)
    user_description: Optional[str] = None


class ProductUsageDraft(BaseModel):
    product_source: Optional[Literal["platform_product", "manual_product", "unknown_product"]] = None
    platform_product_id: Optional[str] = None
    product_name: Optional[str] = None
    brand: Optional[str] = None
    usage_status: Optional[Literal["using", "stopped", "newly_started", "unknown"]] = None
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    linked_order_id: Optional[str] = None
    notes: Optional[str] = None


class SkinRecordDraft(BaseModel):
    user_id: str
    record_date: str
    concerns: List[SkinConcernDraft] = Field(default_factory=list)
    related_products: List[ProductUsageDraft] = Field(default_factory=list)
    lifestyle_factors: List[str] = Field(default_factory=list)
    confidence_score: float = 0.0
    missing_fields: List[str] = Field(default_factory=list)
    status: SessionStatus = "collecting"


class SkinTrackingState(BaseModel):
    user_id: str
    session_id: str
    current_date: str = Field(default_factory=lambda: datetime.now().strftime("%Y-%m-%d"))
    status: SessionStatus = "collecting"

    conversation_history: List[Dict[str, str]] = Field(default_factory=list)
    draft: Optional[SkinRecordDraft] = None

    last_user_message: Optional[str] = None
    last_agent_message: Optional[str] = None

    intent: Optional[str] = None
    should_write_log: bool = False