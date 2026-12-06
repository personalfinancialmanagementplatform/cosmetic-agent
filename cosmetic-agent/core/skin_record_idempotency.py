"""Shared, storage-independent errors for keyed skin-record creation."""

class SkinRecordRequestConflict(ValueError):
    """A request key was reused for different input."""

class SkinRecordIdempotencyUnavailable(RuntimeError):
    """The selected store cannot guarantee keyed writes."""
