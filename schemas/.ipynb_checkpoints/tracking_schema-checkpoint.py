from typing import Optional, Literal, List
from datetime import datetime
from pydantic import BaseModel, Field


FaceArea = Literal[
    "forehead",
    "nose",
    "left_cheek",
    "right_cheek",
    "chin",
    "eye_area",
    "mouth_area",
    "overall"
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


TrackingSource = Literal[
    "face_map",
    "chat",
    "checkin",
    "manual"
]


CheckinStatus = Literal[
    "pending",
    "completed",
    "skipped",
    "expired"
]


RewardType = Literal[
    "points",
    "coupon",
    "badge"
]


RewardStatus = Literal[
    "pending",
    "issued",
    "used",
    "expired"
]


class FaceMapRecordInput(BaseModel):
    user_id: str
    tracking_session_id: Optional[str] = None
    face_area: FaceArea
    condition: SkinCondition
    severity: int = Field(ge=1, le=5)
    note: Optional[str] = None
    linked_product_id: Optional[str] = None
    source: TrackingSource = "face_map"


class TimelineInput(BaseModel):
    user_id: str
    period_days: int = 14


class ProductUsageTrackingInput(BaseModel):
    user_id: str
    product_id: str
    product_name: Optional[str] = None
    start_date: Optional[datetime] = None
    usage_frequency: Optional[str] = None
    status: str = "active"


class CheckinSchedulerInput(BaseModel):
    user_id: str
    tracking_session_id: str
    product_id: str
    start_date: datetime
    checkpoint_days: List[int] = [3, 7, 14, 30] #檢查點
    message_type: str = "skin_record_reminder"


class CheckinReminderInput(BaseModel):
    user_id: str
    current_time: Optional[datetime] = None
    status: CheckinStatus = "pending"


class BeautyContentInput(BaseModel):
    user_id: str
    trigger: str = "after_record_skin"
    related_condition: Optional[SkinCondition] = None
    related_product_id: Optional[str] = None
    limit: int = 1


class RewardTriggerInput(BaseModel):
    user_id: str
    event_type: str
    tracking_session_id: Optional[str] = None
    product_id: Optional[str] = None
    reward_type: RewardType = "points"
    points: int = 10
    coupon_id: Optional[str] = None


class ExportSkinContextInput(BaseModel):
    user_id: str
    purpose: str = "skin_tracking"
    period_days: int = 30