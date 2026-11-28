from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta, timezone
from hashlib import sha1
from typing import Iterable

from core.schema import SecurityEvent

# A tiny demonstration allowlist. Real deployment needs maintained threat-intel
# context and analyst feedback; no static list can identify every benign service.
LOW_SIGNAL_VALUES = {"google.com", "microsoft.com", "cloudflare.com", "example.com"}


def _event_time(event: SecurityEvent) -> datetime:
    value = event.observed_at
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def correlate_events(
    events: Iterable[SecurityEvent],
    window_minutes: int = 45,
    minimum_organisations: int = 2,
) -> list[dict]:
    """Create explainable cross-organisation candidate clusters.

    Events sharing an identical set of observations are grouped together so a
    multi-indicator campaign shows all shared indicators in one cluster.
    Priority is a triage score, not a probability of compromise.
    """
    items = list(events)
    buckets: dict[tuple[str, str], dict[str, SecurityEvent]] = defaultdict(dict)
    for event in items:
        for indicator in event.indicators:
            key = (indicator.type.lower(), indicator.value.casefold().strip())
            if key[1] and key[1] not in LOW_SIGNAL_VALUES:
                buckets[key][event.event_id] = event

    groups: dict[tuple[str, ...], dict] = {}
    for (indicator_type, indicator_value), matched in buckets.items():
        matches = list(matched.values())
        organisations = sorted({event.organisation_id for event in matches})
        if len(organisations) < minimum_organisations:
            continue
        times = [_event_time(event) for event in matches]
        if max(times) - min(times) > timedelta(minutes=window_minutes):
            continue
        event_ids = tuple(sorted(event.event_id for event in matches))
        if event_ids not in groups:
            groups[event_ids] = {
                "matches": matches,
                "organisations": organisations,
                "times": times,
                "indicators": [],
            }
        groups[event_ids]["indicators"].append({"type": indicator_type, "value": indicator_value})

    candidates: list[dict] = []
    for event_ids, group in groups.items():
        matches = group["matches"]
        organisations = group["organisations"]
        times = group["times"]
        indicators = sorted(group["indicators"], key=lambda item: (item["type"], item["value"]))
        org_score = min(len(organisations), 5) * 15
        confidence_score = int(sum(event.confidence for event in matches) / len(matches) * 20)
        severity_score = max(
            {"info": 0, "low": 3, "medium": 8, "high": 13, "critical": 15}.get(event.severity.value, 0)
            for event in matches
        )
        temporal_score = 15 if max(times) - min(times) <= timedelta(minutes=10) else 8
        indicator_score = min(len(indicators), 3) * 5
        score = min(100, org_score + confidence_score + severity_score + temporal_score + indicator_score)
        cluster_material = "|".join([
            *[f"{item['type']}:{item['value']}" for item in indicators],
            *event_ids,
        ])
        cluster_id = "clu-" + sha1(cluster_material.encode()).hexdigest()[:10]
        candidates.append({
            "cluster_id": cluster_id,
            "title": f"{len(indicators)} shared indicator(s) across {len(organisations)} organisations",
            "indicator": indicators[0],
            "indicators": indicators,
            "organisation_ids": organisations,
            "event_ids": list(event_ids),
            "organisation_count": len(organisations),
            "event_count": len(matches),
            "event_types": sorted({event.event_type for event in matches}),
            "severity_levels": sorted({event.severity.value for event in matches}),
            "first_seen": min(times).isoformat(),
            "last_seen": max(times).isoformat(),
            "priority_score": score,
            "priority": "high" if score >= 80 else "elevated" if score >= 60 else "review",
            "status": "needs_review",
            "explanation": (
                f"{len(indicators)} shared indicator(s) were reported by {len(organisations)} independent "
                f"organisations within {window_minutes} minutes. This is a correlation signal, "
                "not confirmation of compromise or common attribution."
            ),
        })
    candidates.sort(key=lambda item: (-item["priority_score"], item["first_seen"]))
    return candidates
