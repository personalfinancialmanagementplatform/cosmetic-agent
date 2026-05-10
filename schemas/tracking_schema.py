from typing import Optional, Literal, List, Dict, Any
from pydantic import BaseModel, Field


FaceArea = Literal[
    "forehead",
    "nose",
    "left_cheek",
    "right_cheek",
    "chin",
    "eye_area",
    "mouth_area"
]

SkinCondition = Literal[
    "dryness",
    "oiliness",
    "tightness",
    "redness_feeling",
    "roughness",
    "stable",
    "sticky_feeling"
]


class FaceMapRecordInput(BaseModel):
    user_id: str
    session_id: Optional[str] = None
    face_area: FaceArea
    condition: SkinCondition
    severity: int = Field(ge=1, le=5)
    note: Optional[str] = None
    linked_product_id: Optional[str] = None
    source: str = "face_map"


class TimelineInput(BaseModel):
    user_id: str
    period_days: int = 14


class QuizAnswer(BaseModel):
    question_id: str
    answer_key: str


class CustomerTypeAnalysisInput(BaseModel):
    user_id: str
    quiz_answers: List[QuizAnswer] = []
    behavior_signals: Dict[str, Any] = {}


class PreferenceProfilingInput(BaseModel):
    user_id: str
    customer_type: str
    interaction_signals: Dict[str, Any] = {}


class ExportUserContextInput(BaseModel):
    user_id: str
    purpose: str = "product_recommendation"
    period_days: int = 30