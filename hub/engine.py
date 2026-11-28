from __future__ import annotations

from core.correlation import correlate_events
from core.sanitise import sanitise_event
from core.schema import SecurityEvent
from hub.store import EventStore


class HubEngine:
    def __init__(self, store: EventStore | None = None) -> None:
        self.store = store or EventStore()

    def ingest(self, event: SecurityEvent) -> list[dict]:
        # Enforce a second privacy gate at the hub; do not trust client-side
        # sanitisation flags or assume every producer uses the supplied parser.
        event = sanitise_event(event)
        self.store.add_event(event)
        clusters = correlate_events(self.store.list_events(limit=1000))
        self.store.upsert_incidents(clusters)
        return clusters
