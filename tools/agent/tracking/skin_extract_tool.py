"""Merge structured, message-local extraction into Skin Tracking drafts."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date as Date

from agents.skin_tracking.extraction import (
    ExtractedSkinRecord,
    SkinExtractionProvider,
    StabilitySignal,
)
from schemas.tracking_schema import RecordDraft, RecordStatus, StabilitySource


@dataclass(frozen=True)
class DraftExtraction:
    """Merged drafts plus transient stability questions for the state machine."""

    drafts: list[dict]
    ambiguous_stability_indexes: list[int]


def _target_indexes(current_drafts: list[dict], record_count: int) -> list[int]:
    if record_count == 1 and len(current_drafts) > 1:
        target = next(
            (
                index
                for index, draft in enumerate(current_drafts)
                if RecordDraft(**draft).missing_slots()
            ),
            0,
        )
        return [target]
    return list(range(record_count))


def _updates(record: ExtractedSkinRecord) -> dict:
    """Translate model evidence into validated domain fields."""
    updates = record.model_dump(
        mode="json",
        exclude_none=True,
        exclude={"stability_signal"},
    )
    updates = {key: value for key, value in updates.items() if value not in ("", [])}

    if record.stability_signal == StabilitySignal.stable_explicit:
        updates["record_status"] = RecordStatus.stable.value
        updates["stability_source"] = StabilitySource.user_reported.value
    elif record.stability_signal == StabilitySignal.not_stable:
        updates["record_status"] = RecordStatus.recorded.value
    return updates


def merge_extraction(
    current_drafts: list[dict],
    extracted_records: list[ExtractedSkinRecord],
) -> DraftExtraction:
    """Apply extracted fields while retaining queued drafts and transient metadata."""
    target_indexes = _target_indexes(current_drafts, len(extracted_records))
    merged_drafts = list(current_drafts)
    ambiguous_indexes = []

    for record, target_index in zip(extracted_records, target_indexes):
        while len(merged_drafts) <= target_index:
            merged_drafts.append({})
        merged = {**merged_drafts[target_index], **_updates(record)}
        merged_drafts[target_index] = RecordDraft(**merged).model_dump(mode="json")
        if record.stability_signal == StabilitySignal.stable_ambiguous:
            ambiguous_indexes.append(target_index)

    return DraftExtraction(
        drafts=merged_drafts,
        ambiguous_stability_indexes=ambiguous_indexes,
    )


def merge_extracted_drafts(
    current_drafts: list[dict],
    extracted_records: list[ExtractedSkinRecord],
) -> list[dict]:
    """Compatibility helper for callers that only need merged drafts."""
    return merge_extraction(current_drafts, extracted_records).drafts


def extract_skin_drafts_with_metadata(
    extractor: SkinExtractionProvider,
    current_drafts: list[dict],
    message: str,
    *,
    today: Date | None = None,
) -> DraftExtraction:
    """Extract one message and preserve transient confirmation metadata."""
    result = extractor.extract(message, today=today or Date.today())
    return merge_extraction(current_drafts, result.records)


def extract_skin_drafts_from_message(
    extractor: SkinExtractionProvider,
    current_drafts: list[dict],
    message: str,
    *,
    today: Date | None = None,
) -> list[dict]:
    """Compatibility wrapper returning drafts without transient metadata."""
    return extract_skin_drafts_with_metadata(
        extractor,
        current_drafts,
        message,
        today=today,
    ).drafts
