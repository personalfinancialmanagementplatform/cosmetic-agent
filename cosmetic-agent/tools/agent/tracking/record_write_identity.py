"""Stable IDs for retried confirmed writes; persisted by each repository."""
from __future__ import annotations

import hashlib
import json
from datetime import date, datetime
from uuid import UUID, uuid4, uuid5

_NAMESPACE = UUID("8eeed6e4-df26-4731-a6ba-509b277c7f4c")


class RecordWriteConflict(ValueError):
    """The same confirmed operation was reused with different data."""
    code = "record_write_conflict"


def record_write_identity(user_id: str, record: dict) -> tuple[str, str | None]:
    key = record.get("_write_key")
    if key is None:
        return str(uuid4()), None
    if not isinstance(key, str) or not key.strip() or len(key) > 256:
        raise ValueError("invalid record write key")
    def encode(value):
        if isinstance(value, (date, datetime)):
            return value.isoformat()
        raise TypeError("unsupported record value")
    payload = {k: v for k, v in record.items() if k != "_write_key"}
    encoded = json.dumps(payload, sort_keys=True, ensure_ascii=False, allow_nan=False,
                         separators=(",", ":"), default=encode)
    record_id = str(uuid5(_NAMESPACE, json.dumps([str(user_id), key], separators=(",", ":"))))
    return record_id, hashlib.sha256(encoded.encode()).hexdigest()
