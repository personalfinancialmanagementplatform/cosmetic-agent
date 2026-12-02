"""Validated admin payloads; rejected values never reach persistence or error JSON."""

from __future__ import annotations

import json
from typing import Literal

from fastapi import HTTPException, Request
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    ValidationError,
    field_validator,
    model_validator,
)


class AdminPayload(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class UserStatusUpdate(AdminPayload):
    status: Literal["active", "suspended"]


class ProductReviewUpdate(AdminPayload):
    review_status: Literal[
        "pending_review", "approved", "needs_enrichment", "excluded", "duplicate"
    ]
    reviewer_notes: str = Field(default="", max_length=2000)
    duplicate_of: str | None = None


class DailyContentUpdate(AdminPayload):
    title: str | None = None
    summary: str | None = None
    reviewer_notes: str | None = None
    display_priority: int | None = Field(default=None, ge=0, le=1000)
    review_status: (
        Literal["pending_review", "in_review", "published", "rejected", "archived"]
        | None
    ) = None

    @field_validator(
        "title",
        "summary",
        "reviewer_notes",
        "display_priority",
        "review_status",
        mode="before",
    )
    @classmethod
    def reject_explicit_null(cls, value):
        if value is None or isinstance(value, bool):
            raise ValueError("A supplied field cannot be null or boolean")
        return value

    @field_validator("title", "summary")
    @classmethod
    def nonempty_text(cls, value):
        if not value:
            raise ValueError("Text must not be empty")
        return value

    @model_validator(mode="after")
    def require_change(self):
        if not self.model_fields_set:
            raise ValueError("No supported fields supplied")
        return self


class CostPricingUpdate(AdminPayload):
    category: Literal["ai_model", "memory", "crawler", "other"]
    provider: str = Field(min_length=1)
    service_pattern: str = "*"
    operation_pattern: str = "*"
    input_usd_per_million: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    cached_input_usd_per_million: float | None = Field(
        default=None, ge=0, allow_inf_nan=False
    )
    output_usd_per_million: float | None = Field(
        default=None, ge=0, allow_inf_nan=False
    )
    usd_per_unit: float | None = Field(default=None, ge=0, allow_inf_nan=False)

    @field_validator(
        "input_usd_per_million",
        "cached_input_usd_per_million",
        "output_usd_per_million",
        "usd_per_unit",
        mode="before",
    )
    @classmethod
    def optional_price(cls, value):
        if isinstance(value, bool):
            raise ValueError("Price must be a finite number")
        return None if value == "" else value

    @model_validator(mode="after")
    def require_price(self):
        if all(
            getattr(self, name) is None
            for name in (
                "input_usd_per_million",
                "cached_input_usd_per_million",
                "output_usd_per_million",
                "usd_per_unit",
            )
        ):
            raise ValueError("At least one price is required")
        return self


async def read_admin_body(request: Request, schema: type[AdminPayload]) -> dict:
    try:
        body = await request.json()
    except (json.JSONDecodeError, UnicodeDecodeError) as error:
        raise HTTPException(400, "Invalid JSON body") from error
    if not isinstance(body, dict):
        raise HTTPException(422, "Request body must be an object")
    try:
        return schema.model_validate(body).model_dump(exclude_unset=True)
    except ValidationError as error:
        # Raw NaN/Infinity cannot be serialized into a JSON error response, and
        # submitted text/credentials should never be echoed by validation.
        raise HTTPException(
            422,
            detail=error.errors(
                include_input=False, include_context=False, include_url=False
            ),
        ) from error
