from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from core.sanitise import sanitise_event
from core.schema import SecurityEvent


def _timestamp(value: Any) -> str:
    if value is None:
        return datetime.now(timezone.utc).isoformat()
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(value, timezone.utc).isoformat()
    parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc).isoformat()


def normalise_record(record: dict[str, Any], organisation_id: str) -> SecurityEvent:
    """Map a small set of common alert keys into the Sentinel event contract.

    Keep source-specific parsers thin: translate to this contract, do not let
    vendor-specific fields leak throughout the rest of the pipeline.
    """
    indicators = record.get("indicators") or []
    if not indicators and record.get("indicator"):
        item = record["indicator"]
        indicators = [item if isinstance(item, dict) else {"type": "unknown", "value": str(item)}]

    mapped = {
        "schema_version": "1.0",
        "event_id": str(record.get("event_id") or f"evt-{uuid4().hex[:16]}"),
        "organisation_id": str(record.get("organisation_id") or organisation_id).lower(),
        "observed_at": _timestamp(record.get("observed_at", record.get("timestamp"))),
        "sensor_type": str(record.get("sensor_type", record.get("source", "manual_report"))),
        "event_type": str(record.get("event_type", record.get("type", "suspicious_activity"))),
        "severity": str(record.get("severity", "low")).lower(),
        "confidence": float(record.get("confidence", 0.5)),
        "summary": str(record.get("summary", record.get("message", "Suspicious activity reported."))),
        "indicators": indicators,
        "attachments": [],
        "privacy": {"sanitised": False, "contains_raw_personal_data": "unknown", "policy": "pending"},
        "tags": list(record.get("tags", []))[:24],
    }
    event = SecurityEvent.model_validate(mapped)
    return sanitise_event(event)


def parse_json_file(path: Path, organisation_id: str) -> list[SecurityEvent]:
    text = path.read_text(encoding="utf-8-sig")
    if path.suffix.lower() in {".jsonl", ".ndjson"}:
        records = [json.loads(line) for line in text.splitlines() if line.strip()]
    else:
        raw = json.loads(text)
        records = raw if isinstance(raw, list) else [raw]
    return [normalise_record(record, organisation_id) for record in records]


def write_events(events: list[SecurityEvent], output: Path) -> None:
    payload = [event.as_public_dict() for event in events]
    if len(payload) == 1 and output.suffix.lower() == ".json":
        output.write_text(json.dumps(payload[0], indent=2), encoding="utf-8")
    else:
        output.write_text("\n".join(json.dumps(item) for item in payload) + "\n", encoding="utf-8")
