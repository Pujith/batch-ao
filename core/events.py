"""Position event validation through the formal JSON Schema contract.
No detection scores or road ground truth belong in a position payload.
"""
from datetime import datetime, timezone
import re


def utc_text(value):
    if value.tzinfo is None:
        raise ValueError("timestamp must be timezone-aware")
    return value.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def check_time(value):
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?Z", value):
        raise ValueError("timestamp must be ISO UTC with Z")
    datetime.fromisoformat(value.replace("Z", "+00:00"))


def validate_position(event):
    from core.contracts import validate
    return validate(event, 'position')
