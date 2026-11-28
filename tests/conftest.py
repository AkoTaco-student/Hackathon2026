from datetime import datetime, timezone

import pytest

from core.schema import SecurityEvent


@pytest.fixture
def make_event():
    def _make(event_id: str, organisation: str, minutes: int = 0, indicator: str = "ioc.example", severity: str = "medium"):
        from datetime import timedelta
        timestamp = datetime(2026, 12, 4, 10, 0, tzinfo=timezone.utc) + timedelta(minutes=minutes)
        return SecurityEvent.model_validate({
            "event_id": event_id,
            "organisation_id": organisation,
            "observed_at": timestamp.isoformat(),
            "sensor_type": "firewall",
            "event_type": "suspicious_outbound_connection",
            "severity": severity,
            "confidence": 0.8,
            "summary": "A suspicious outbound connection was blocked.",
            "indicators": [
                {"type": "domain", "value": indicator, "confidence": 0.9},
                {"type": "sha256", "value": "f" * 64, "confidence": 0.85},
            ],
        })
    return _make
