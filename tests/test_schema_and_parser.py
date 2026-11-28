from pathlib import Path

from client.parser import parse_json_file, normalise_record


def test_parser_normalises_and_sanitises_personal_data():
    event = normalise_record({
        "event_id": "evt-parser-0001",
        "timestamp": "2026-12-04T10:04:00Z",
        "source": "Firewall Gateway",
        "type": "Suspicious Outbound Connection",
        "severity": "high",
        "summary": "Contact analyst@example.org from 10.0.0.5. token=should-not-leak user=jdoe hostname=workstation-22",
        "indicators": [
            {"type": "domain", "value": "ioc.example"},
            {"type": "hostname", "value": "laptop-01.internal"},
        ],
    }, "alpine-tools")
    assert event.sensor_type == "firewall_gateway"
    assert "analyst@example.org" not in event.summary
    assert "should-not-leak" not in event.summary
    assert "jdoe" not in event.summary
    assert "workstation-22" not in event.summary
    assert "10.0.0.5" not in event.summary
    assert "token=[REDACTED]" in event.summary
    assert all(item.type not in {"ipv4", "hostname"} for item in event.indicators)
    assert event.privacy["sanitised"] is True
    assert event.privacy["human_review_required"] is True


def test_parse_sample_event():
    path = Path(__file__).parents[1] / "samples" / "events" / "raw-alert.json"
    events = parse_json_file(path, "alpine-tools")
    assert len(events) == 1
    assert events[0].event_id == "evt-sample-alpine-0001"
    assert events[0].indicators[0].value == "secure-login-check.example"
    assert all(item.type != "ipv4" for item in events[0].indicators)
