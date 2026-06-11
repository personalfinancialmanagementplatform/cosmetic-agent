from typing import Optional, Literal, List, Dict, Any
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
    "overall",
    "unknown"
]


SkinCondition = Literal[
    "dryness",
    "oiliness",
    "tightness",
    "redness_feeling",
    "roughness",
    "sticky_feeling",
    "stable",
    "acne",
    "comedone",
    "peeling",
    "itchiness",
    "stinging",
    "burning_feeling",
    "dullness",
    "dark_spot",
    "unknown"
]


TrackingSource = Literal[
    "chat",
    "face_map",
    "checkin",
    "manual",
    "api",
    "agent"
]


RuntimeEnvironment = Literal[
    "production",
    "development",
    "test",
    "demo"
]


InputChannel = Literal[
    "web",
    "mobile",
    "line",
    "instagram",
    "admin",
    "internal_test",
    "unknown"
]


RecordStatus = Literal[
    "active",
    "edited",
    "deleted",
    "archived"
]


CheckinStatus = Literal[
    "pending",
    "completed",
    "skipped",
    "expired",
    "cancelled"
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
    "expired",
    "cancelled"
]


ProductUsageStatus = Literal[
    "active",
    "paused",
    "completed",
    "stopped",
    "cancelled"
]


class FaceMapRecordInput(BaseModel):
    """
    單筆膚況紀錄。
    注意：這是使用者主觀感受紀錄，不是醫療診斷。
    """

    user_id: str

    # 產品追蹤關聯
    tracking_session_id: Optional[str] = None
    linked_product_id: Optional[str] = None
    linked_product_name: Optional[str] = None

    # 膚況內容
    face_area: FaceArea
    condition: SkinCondition
    severity: int = Field(default=3, ge=1, le=5)

    # 自然語言原文與備註
    note: Optional[str] = None
    raw_user_input: Optional[str] = None

    # 語意解析資訊
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)
    need_clarification: bool = False
    parser_version: Optional[str] = None

    # 資料來源
    source: TrackingSource = "chat"
    channel: InputChannel = "unknown"
    environment: RuntimeEnvironment = "production"

    # 狀態
    status: RecordStatus = "active"

    # 額外 context
    tags: List[str] = []
    metadata: Dict[str, Any] = {}

    # 合規說明
    consent_version: Optional[str] = None
    compliance_note: str = (
        "user_reported_subjective_feeling_not_medical_diagnosis"
    )


class TimelineInput(BaseModel):
    user_id: str
    period_days: int = Field(default=14, ge=1, le=365)
    include_inactive: bool = False


class ProductUsageTrackingInput(BaseModel):
    """
    使用者產品追蹤 session。
    用於紀錄使用期間，不宣稱療效。
    """

    user_id: str
    product_id: str
    product_name: Optional[str] = None
    brand_name: Optional[str] = None
    category: Optional[str] = None

    start_date: Optional[datetime] = None
    end_date: Optional[datetime] = None

    usage_frequency: Optional[str] = None
    usage_area: Optional[str] = None
    usage_step: Optional[str] = None

    status: ProductUsageStatus = "active"

    source: TrackingSource = "chat"
    channel: InputChannel = "unknown"
    environment: RuntimeEnvironment = "production"

    metadata: Dict[str, Any] = {}
    compliance_note: str = "product_usage_tracking_only_not_efficacy_claim"


class CheckinSchedulerInput(BaseModel):
    user_id: str
    tracking_session_id: str
    product_id: str
    start_date: datetime

    checkpoint_days: List[int] = [3, 7, 14, 30]
    message_type: str = "skin_record_reminder"

    channel: InputChannel = "unknown"
    environment: RuntimeEnvironment = "production"


class CheckinReminderInput(BaseModel):
    user_id: str
    current_time: Optional[datetime] = None
    status: CheckinStatus = "pending"

    channel: InputChannel = "unknown"
    environment: RuntimeEnvironment = "production"


class BeautyContentInput(BaseModel):
    user_id: str

    trigger: str = "after_record_skin"
    related_condition: Optional[SkinCondition] = None
    related_product_id: Optional[str] = None

    limit: int = Field(default=1, ge=1, le=10)

    channel: InputChannel = "unknown"
    environment: RuntimeEnvironment = "production"


class RewardTriggerInput(BaseModel):
    user_id: str

    event_type: str
    tracking_session_id: Optional[str] = None
    product_id: Optional[str] = None

    reward_type: RewardType = "points"
    points: int = Field(default=10, ge=0)
    coupon_id: Optional[str] = None

    channel: InputChannel = "unknown"
    environment: RuntimeEnvironment = "production"


class ExportSkinContextInput(BaseModel):
    user_id: str

    purpose: str = "skin_tracking"
    period_days: int = Field(default=30, ge=1, le=365)

    include_raw_notes: bool = False
    include_product_patterns: bool = True
    include_snapshots: bool = True

    channel: InputChannel = "unknown"
    environment: RuntimeEnvironment = "production"