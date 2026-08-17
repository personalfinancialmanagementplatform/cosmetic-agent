"""Merge structured, message-local extraction into Skin Tracking drafts."""
from __future__ import annotations

from datetime import date as Date

from agents.skin_tracking.extraction import (
    ExtractedSkinRecord,
    SkinExtractionProvider,
)
from schemas.tracking_schema import RecordDraft


def _updates(record: ExtractedSkinRecord) -> dict:
    """Keep only fields explicitly stated in the latest user message."""
    return {
        key: value
        for key, value in record.model_dump(mode="json", exclude_none=True).items()
        if value not in ("", [])
    }


def merge_extracted_drafts(
    current_drafts: list[dict],
    extracted_records: list[ExtractedSkinRecord],
) -> list[dict]:
    """Apply extracted values without erasing previously collected slots."""
    if len(extracted_records) == 1 and len(current_drafts) > 1:
        # A follow-up answer belongs to the first incomplete item in a multi-zone queue.
        target_index = next(
            (
                index
                for index, draft in enumerate(current_drafts)
                if RecordDraft(**draft).missing_slots()
            ),
            0,
        )
        merged_drafts = list(current_drafts)
        merged = {**current_drafts[target_index], **_updates(extracted_records[0])}
        merged_drafts[target_index] = RecordDraft(**merged).model_dump(mode="json")
        return merged_drafts

    merged_drafts = []
    for index, record in enumerate(extracted_records):
        base_draft = current_drafts[index] if index < len(current_drafts) else {}
        merged = {**base_draft, **_updates(record)}
        merged_drafts.append(RecordDraft(**merged).model_dump(mode="json"))

    # A shorter extraction response must never discard queued records.
    if len(current_drafts) > len(merged_drafts):
        merged_drafts.extend(current_drafts[len(merged_drafts):])
    return merged_drafts


def extract_skin_drafts_from_message(
    extractor: SkinExtractionProvider,
    current_drafts: list[dict],
    message: str,
    *,
    today: Date | None = None,
) -> list[dict]:
    """Extract one message through the provider, then merge validated records."""
    result = extractor.extract(message, today=today or Date.today())
    return merge_extracted_drafts(current_drafts, result.records)
