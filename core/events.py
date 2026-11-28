"""Small dependency-free wire contract for the first simulator milestone.

Full stream-specific JSON Schema/Pydantic validation is the next increment.
No detection scores or road ground truth belong in a position payload.
"""
from datetime import datetime
from math import isfinite


def utc_text(value):
    if value.tzinfo is None:
        raise ValueError("timestamp must be timezone-aware")
    return value.isoformat(timespec="milliseconds").replace("+00:00", "Z")


def check_time(value):
    if not isinstance(value, str) or not value.endswith("Z"):
        raise ValueError("timestamp must be ISO UTC with Z")
    datetime.fromisoformat(value.replace("Z", "+00:00"))


def validate_position(event):
    for field in ("schema_version", "event_id", "sim_run_id", "producer_id",
                  "asset_id", "trip_id", "event_type"):
        if not isinstance(event.get(field), str) or not event[field]:
            raise ValueError(f"missing string field: {field}")
    if event["schema_version"] != "1.0" or event["event_type"] != "position":
        raise ValueError("unsupported position schema/type")
    for field in ("timestamp", "event_time", "ingested_at", "processed_at"):
        check_time(event[field])
    if event["timestamp"] != event["event_time"]:
        raise ValueError("timestamp/event_time mismatch")
    if type(event.get("revision")) is not int or event["revision"] < 1:
        raise ValueError("revision must be positive integer")
    payload = event["payload"]
    if {"true_quality", "segment_id", "rqi", "quality_factor"} & payload.keys():
        raise ValueError("position input must not reveal simulator road truth/matches")
    for field, lower, upper in (("latitude", -90, 90), ("longitude", -180, 180),
                                ("heading_deg", 0, 360), ("speed_kmh", 0, 300)):
        value = payload[field]
        if type(value) not in (float, int) or not isfinite(value) or not lower <= value <= upper:
            raise ValueError(f"invalid {field}")
    return event
