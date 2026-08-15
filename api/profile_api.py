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
    birthday: str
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