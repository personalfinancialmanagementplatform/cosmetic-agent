from datetime import date, datetime
from typing import Callable, Optional
from uuid import NAMESPACE_URL, uuid5

from fastapi import APIRouter, HTTPException
from pydantic import (
    BaseModel,
    EmailStr,
    Field,
    field_validator,
)

class ProfileForm(BaseModel):
    name: str = Field(
        min_length=1,
        max_length=100,
    )
    gender: str = ""
    birthday: str = ""
    email: EmailStr
    lineBound: bool = False
    skinType: str = ""
    allergens: list[str] = Field(
        default_factory=list
    )
    otherAllergen: str = ""
    customerType: str = ""
    user_id: Optional[str] = None
    session_id: Optional[str] = None

    @field_validator("name")
    @classmethod
    def validate_name(
        cls,
        value: str,
    ) -> str:
        normalized = value.strip()

        if not normalized:
            raise ValueError("姓名不能為空")

        return normalized

    @field_validator("birthday")
    @classmethod
    def validate_birthday(
        cls,
        value: str,
    ) -> str:
        try:
            birthday = datetime.strptime(
                value,
                "%Y-%m-%d",
            ).date()
        except ValueError as error:
            raise ValueError(
                "生日格式必須是 YYYY-MM-DD"
            ) from error

        today = date.today()

        # 計算五年前的日期，並處理 2 月 29 日
        try:
            five_years_ago = today.replace(
                year=today.year - 5
            )
        except ValueError:
            five_years_ago = today.replace(
                year=today.year - 5,
                day=28,
            )

        if birthday > five_years_ago:
            raise ValueError(
                "使用者年齡必須滿 5 歲"
            )

        return value

def create_profile_router(get_agent: Callable) -> APIRouter:
    """
    Profile API router 工廠（api_server 以 create_profile_router(get_agent) 掛載）
    - PUT /api/user/profile：驗證(ProfileForm) → 存 user_profiles → 同步 Global Memory
    - GET /api/v1/profile：讀取個人檔案
    """
    router = APIRouter()

    _SKINTYPE_MAP = {"油性肌": "oily", "乾性肌": "dry", "中性肌": "normal",
                     "混合肌": "combination", "敏感肌": "sensitive"}

    @router.put("/api/user/profile")
    def save_profile(form: ProfileForm):
        uid = form.user_id or form.session_id or "anonymous"
        from database.profile_repository import (
            profile_repository,
        )
        
        saved_profile = profile_repository.save_profile(
            user_id=uid,
            profile=form.model_dump(),
        )
        

        # 同步 Global Memory：膚質＋過敏原→推薦過濾
        try:
            agent = get_agent(uid)
            if form.skinType:
                agent.memory.set("skin_type", _SKINTYPE_MAP.get(form.skinType, form.skinType))
            allergens = list(form.allergens)
            if form.otherAllergen:
                allergens.append(form.otherAllergen)
            if allergens:
                agent.memory.set("disliked_ingredients", allergens)
            agent.memory.save()
        except Exception as e:
            print(f"[profile_api] memory 同步失敗（不影響存檔）：{e}")
     
        return {
            "ok": True,
            "profile": saved_profile,
        }


    @router.get("/api/v1/profile")
    def get_profile(
        user_id: str = "anonymous",
    ):
        from database.profile_repository import (
            profile_repository,
        )
    
        profile = profile_repository.get_profile(
            user_id=user_id,
        )
    
        return {
            "ok": True,
            "profile": profile or {},
        }

    return router
