"""Structured semantic extraction boundary for Skin Tracking."""
from __future__ import annotations

import os
from datetime import date as Date
from enum import Enum
from pathlib import Path
from typing import Any, Literal, Optional, Protocol

from pydantic import BaseModel, ConfigDict, Field

from schemas.tracking_schema import Issue, Zone


DEFAULT_EXTRACTION_MODEL = "gpt-5.6-terra"
DEFAULT_ENV_FILE = Path(__file__).resolve().parents[2] / ".env"

# Keep product-defined face boundaries separate from the general extraction prompt.
ZONE_EXTRACTION_RULES = """部位 zone 規則：
- 左右一律以使用者本人為準，不依鏡子、自拍畫面或螢幕方向反轉。
- t_zone：T 字、額頭、眉心、鼻樑、鼻頭、鼻翼。
- left_cheek：使用者本人的左臉頰、左顴骨、左眼周。
- right_cheek：使用者本人的右臉頰、右顴骨、右眼周。
- chin：人中、唇周、嘴周、嘴角、下巴。
- 同一句提到同一 zone 的多個部位時合併為一筆；提到不同 zone 時拆成多筆 records。
- 「兩頰、雙頰、兩邊臉頰」拆成 left_cheek 與 right_cheek 兩筆，即使 issue 相同也不可合併。
- 只說「臉頰、眼周、全臉、整張臉」而未提供可判定區域的資訊時，zone 保持 null，交由對話追問，不可猜測。
- 「鼻子旁邊、臉中央、法令紋、太陽穴、下顎線」邊界不明時，zone 保持 null；除非同一句另有明確部位資訊。
"""

EXTRACTION_INSTRUCTIONS = """你是膚況紀錄的語意抽取器。今日日期是 {today}。

只根據使用者這一則訊息明確表達的內容填值；沒有提到的欄位保持 null，不猜測、不補值。
若一句話描述多個獨立部位或問題，拆成多筆 records；沒有可抽取資訊時仍回傳一筆空 record。

映射規則：
- intent：新增紀錄 create、查詢紀錄 query、修改紀錄 update、刪除紀錄 delete、分析報告 report。只有意圖明確時才填。
- issue：痘痘/粉刺 acne、乾燥/脫皮 dryness、泛紅/紅腫 redness、出油 oiliness、搔癢 itching、斑點/痘疤/暗沉 dark_spot、其他 other。
""" + ZONE_EXTRACTION_RULES + """
- severity：只填明確分數或可直接對應的 1 到 5 程度。
- onset_date：依今日日期換算昨天、前天等相對日期，格式 YYYY-MM-DD。
- duration_days：持續天數；products：有明確提到才列入；note：只放無法歸入其他欄位的重要補充。
- stability_signal：
  - 使用者明確肯定「穩定、維持穩定、一直都很穩定」才填 stable_explicit。
  - 「還好、差不多、沒什麼變化」等可能表示穩定但不夠明確時，填 stable_ambiguous。
  - 使用者明確說不穩定、變來變去時填 not_stable，避免把否定句誤判為穩定。
  - 沒談到穩定性時保持 null。不要因為嚴重度低就推論為穩定。
"""


class StabilitySignal(str, Enum):
    """Message-local evidence; business status is decided outside the model."""

    stable_explicit = "stable_explicit"
    stable_ambiguous = "stable_ambiguous"
    not_stable = "not_stable"


class ExtractedSkinRecord(BaseModel):
    """One message-local extraction; null means the user did not state the field."""

    model_config = ConfigDict(extra="forbid")

    intent: Optional[Literal["create", "query", "update", "delete", "report"]] = None
    issue: Optional[Issue] = None
    severity: Optional[int] = Field(default=None, ge=1, le=5)
    zone: Optional[Zone] = None
    onset_date: Optional[Date] = None
    duration_days: Optional[int] = Field(default=None, ge=0)
    products: Optional[list[str]] = None
    note: Optional[str] = None
    stability_signal: Optional[StabilitySignal] = None


class SkinExtractionResult(BaseModel):
    """Top-level object required by the Responses API structured output parser."""

    model_config = ConfigDict(extra="forbid")

    records: list[ExtractedSkinRecord] = Field(min_length=1)


class SkinExtractionProvider(Protocol):
    """Provider-neutral contract consumed by the tracking state machine."""

    def extract(self, message: str, *, today: Date) -> SkinExtractionResult: ...


class SkinExtractionError(RuntimeError):
    """Base error for the extraction boundary."""


class SkinExtractionConfigurationError(SkinExtractionError):
    """Raised before a request when provider configuration is incomplete."""


class SkinExtractionProviderError(SkinExtractionError):
    """Raised when the provider cannot return validated structured output."""


class OpenAISkinExtractor:
    """OpenAI Responses API adapter using Terra Structured Outputs."""

    def __init__(
        self,
        *,
        api_key: str | None = None,
        model: str = DEFAULT_EXTRACTION_MODEL,
        client: Any | None = None,
        timeout_seconds: float = 30.0,
        env_file: str | Path | None = DEFAULT_ENV_FILE,
    ):
        self.model = model
        if client is not None:
            # Client injection keeps this boundary testable without a live API call.
            self._client = client
            return

        resolved_key = api_key or os.getenv("OPENAI_API_KEY")
        if not resolved_key and env_file is not None:
            # Load local development secrets only when the process has no explicit key.
            try:
                from dotenv import load_dotenv

                load_dotenv(dotenv_path=env_file, override=False)
                resolved_key = os.getenv("OPENAI_API_KEY")
            except ImportError:
                pass
        if not resolved_key:
            raise SkinExtractionConfigurationError(
                "Skin Tracking extraction requires OPENAI_API_KEY or an explicit api_key."
            )

        try:
            from openai import OpenAI

            self._client = OpenAI(api_key=resolved_key, timeout=timeout_seconds)
        except ImportError as exc:
            raise SkinExtractionConfigurationError(
                "The openai Python package is required for Skin Tracking extraction."
            ) from exc
        except Exception as exc:
            raise SkinExtractionConfigurationError(
                "Unable to initialize the OpenAI Skin Tracking extractor."
            ) from exc

    def extract(self, message: str, *, today: Date) -> SkinExtractionResult:
        clean_message = (message or "").strip()
        if not clean_message:
            return SkinExtractionResult(records=[ExtractedSkinRecord()])

        try:
            response = self._client.responses.parse(
                model=self.model,
                instructions=EXTRACTION_INSTRUCTIONS.format(today=today.isoformat()),
                input=clean_message,
                text_format=SkinExtractionResult,
                store=False,
            )
        except Exception as exc:
            raise SkinExtractionProviderError(
                f"Skin extraction request to {self.model} failed."
            ) from exc

        parsed = getattr(response, "output_parsed", None)
        if parsed is None:
            raise SkinExtractionProviderError(
                f"{self.model} returned no structured output for Skin Tracking."
            )
        try:
            return SkinExtractionResult.model_validate(parsed)
        except Exception as exc:
            raise SkinExtractionProviderError(
                f"{self.model} returned invalid structured output for Skin Tracking."
            ) from exc
