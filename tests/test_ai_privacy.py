from hub.ai_adapter import HostedAIAdapter


def test_hosted_ai_default_payload_omits_indicator_values(monkeypatch):
    monkeypatch.delenv("AI_ALLOW_INDICATOR_VALUES", raising=False)
    adapter = HostedAIAdapter()
    payload = adapter._privacy_limited_payload({
        "title": "Shared domain indicator",
        "organisation_count": 2,
        "event_count": 4,
        "indicator": {"type": "domain", "value": "private-campaign.example"},
    })
    assert "indicator_value" not in payload
    assert payload["indicator_type"] == "domain"
