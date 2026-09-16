"""Structured semantic extraction boundary for Skin Tracking."""
from __future__ import annotations

import json
import os
from datetime import date as Date
from enum import Enum
from pathlib import Path
from typing import Any, Literal, Optional, Protocol

from pydantic import BaseModel, ConfigDict, Field, field_validator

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
- 「兩頰、雙頰、雙臉、雙側臉頰、兩邊臉頰」拆成 left_cheek 與 right_cheek 兩筆；資料仍分區保存，但同一問題與程度的對話只確認一次。
- 只說「臉頰、眼周、眼睛下面、眼下、全臉、整張臉」而未提供左右或可判定區域的資訊時，zone 保持 null，交由對話追問，不可猜測。
- 「鼻子旁邊、臉中央、法令紋、太陽穴、下顎線」邊界不明時，zone 保持 null；除非同一句另有明確部位資訊。
"""

EXTRACTION_INSTRUCTIONS = """你是膚況紀錄的語意抽取器。今日日期是 {today}。

只根據使用者這一則訊息明確表達的內容填值；沒有提到的欄位保持 null，不猜測、不補值。
若一句話描述多個獨立部位或問題，拆成多筆 records；沒有可抽取資訊時仍回傳一筆空 record。

映射規則：
- intent：新增紀錄 create、查詢紀錄 query、修改紀錄 update、刪除紀錄 delete、分析報告 report。只有意圖明確時才填。
- issue：痘痘/粉刺 acne、乾燥/脫皮 dryness、泛紅/紅腫 redness、出油 oiliness、搔癢 itching、斑點/痘疤/暗沉 dark_spot。刺痛、灼熱、緊繃、粗糙、不明小顆粒或不屬於前述分類的狀況填 other，並把使用者的原始描述保留在 note。
""" + ZONE_EXTRACTION_RULES + """
- severity：只填明確分數或可直接對應的 1 到 5 程度。
- onset_date：依今日日期換算昨天、前天等相對日期，格式 YYYY-MM-DD。
- duration_days：持續天數；products：有明確提到才列入。
- 新增紀錄時，note 要保留使用者描述膚況問題的原始語句，讓後續對話能依照具體狀況判斷；不要只寫分類名稱。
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


CONCERN_ASSESSMENT_INSTRUCTIONS = """你是膚況紀錄中的理解與分級助手。你會收到使用者原話、已抽取的膚況分類與部位。

你的任務不是診斷，而是：
1. 理解口語描述，把外觀、觸感、數量與部位整理成一個可記錄的具體症狀名稱；不是照抄整句。
2. 產生一句針對缺漏資訊的自然追問。若左右位置不清楚，要問左邊、右邊或兩邊；不要只問籠統的「在哪裡」。
3. 依這個具體問題產生 1～5 級、由輕到重的五個可觀察描述。每一級都要針對本次問題，不能只寫「輕微／嚴重」。可以使用數量、範圍、持續程度、不適感與日常影響等使用者可自行判斷的線索。

安全與語氣規則：
- 不可把推測寫成診斷。若使用者說「像脂肪粒」，只能重述為「像脂肪粒的小顆粒」。
- 不新增使用者沒有描述的疾病名稱、成因或治療建議。
- concern_summary 不超過 45 個中文字，不要以「其他」作為膚況名稱，也不要保留「不知道是不是」等猶豫語句。
- 若使用者猜測疾病或名稱，concern_summary 要改寫成「外觀像⋯⋯的⋯⋯」，不可直接確認該診斷。
- 若使用者明確表示自己已有某個疾病或曾被告知診斷，保留這項背景，但必須寫成「使用者自述／曾被告知⋯⋯相關」，不可由 Agent 再次確診，也不可把疾病名稱直接當成 issue 分類。
- clarifying_question 不超過 45 個中文字；已知部位時可追問最有助於描述嚴重程度的外觀或感受。
- 每個 severity description 不超過 32 個中文字，五級必須有明確、逐步增加的差異。
- 只輸出結構化結果，不輸出思考過程。
"""


class ConcernSeverityLevel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    level: Literal[1, 2, 3, 4, 5]
    description: str = Field(min_length=2, max_length=48)


class SkinConcernAssessment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    concern_summary: str = Field(min_length=2, max_length=80)
    clarifying_question: str = Field(min_length=2, max_length=80)
    severity_levels: list[ConcernSeverityLevel] = Field(min_length=5, max_length=5)

    @field_validator("severity_levels")
    @classmethod
    def _levels_must_be_ordered(cls, value):
        if [item.level for item in value] != [1, 2, 3, 4, 5]:
            raise ValueError("severity levels must be ordered from 1 to 5")
        return value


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

    def assess_concern(
        self,
        *,
        issue_label: str,
        user_description: str,
        zone_label: str,
    ) -> SkinConcernAssessment:
        """Reason about one concrete concern and create a tailored user scale."""
        payload = {
            "issue_category": issue_label,
            "user_description": user_description or issue_label,
            "zone": zone_label or "尚未指定",
        }
        try:
            response = self._client.responses.parse(
                model=self.model,
                instructions=CONCERN_ASSESSMENT_INSTRUCTIONS,
                input=json.dumps(payload, ensure_ascii=False),
                text_format=SkinConcernAssessment,
                store=False,
            )
        except Exception as exc:
            raise SkinExtractionProviderError(
                f"Skin concern assessment request to {self.model} failed."
            ) from exc

        parsed = getattr(response, "output_parsed", None)
        if parsed is None:
            raise SkinExtractionProviderError(
                f"{self.model} returned no structured concern assessment."
            )
        try:
            return SkinConcernAssessment.model_validate(parsed)
        except Exception as exc:
            raise SkinExtractionProviderError(
                f"{self.model} returned an invalid concern assessment."
            ) from exc
