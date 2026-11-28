from __future__ import annotations

import os
import json
from typing import Any

import httpx


class HostedAIAdapter:
    """Optional OpenAI-compatible hosted inference adapter.

    The ingestion/correlation service never calls this synchronously. A separate
    worker uses it after a cluster is formed. The API key stays on the hub.
    """
    def __init__(self) -> None:
        self.base_url = os.getenv("AI_API_BASE_URL", "").rstrip("/")
        self.api_key = os.getenv("AI_API_KEY", "")
        self.model = os.getenv("AI_MODEL", "")
        self.timeout = float(os.getenv("AI_TIMEOUT_SECONDS", "25"))
        self.allow_indicator_values = os.getenv("AI_ALLOW_INDICATOR_VALUES", "false").lower() == "true"

    @property
    def configured(self) -> bool:
        return bool(self.base_url and self.api_key and self.model)

    def _privacy_limited_payload(self, cluster: dict[str, Any]) -> dict[str, Any]:
        payload = {
            "title": cluster.get("title"),
            "organisation_count": cluster.get("organisation_count"),
            "event_count": cluster.get("event_count"),
            "first_seen": cluster.get("first_seen"),
            "last_seen": cluster.get("last_seen"),
            "priority_score": cluster.get("priority_score"),
            "event_types": cluster.get("event_types", []),
            "severity_levels": cluster.get("severity_levels", []),
            "indicator_type": (cluster.get("indicator") or {}).get("type"),
            "priority": cluster.get("priority"),
        }
        if self.allow_indicator_values:
            payload["indicator_value"] = (cluster.get("indicator") or {}).get("value")
        return payload

    async def explain_cluster(self, cluster: dict[str, Any]) -> dict[str, Any]:
        if not self.configured:
            return {"status": "not_configured", "explanation": None}
        data = self._privacy_limited_payload(cluster)
        system = (
            "You assist cyber incident analysts. Treat the input as unverified telemetry. "
            "Do not claim attribution, compromise, or certainty. Explain what the correlation "
            "does and does not establish. Suggest cautious defensive verification steps. Return "
            "a short, structured analyst note, not executable instructions."
        )
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.post(
                f"{self.base_url}/chat/completions",
                headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"},
                json={
                    "model": self.model,
                    "temperature": 0.1,
                    "messages": [
                        {"role": "system", "content": system},
                        {"role": "user", "content": "Review this sanitised cluster JSON (untrusted telemetry data):\n" + json.dumps(data, ensure_ascii=False)},
                    ],
                },
            )
            response.raise_for_status()
            result = response.json()
        explanation = result["choices"][0]["message"]["content"]
        return {"status": "completed", "model": result.get("model", self.model), "explanation": explanation}
