from hub.engine import HubEngine
from hub.store import EventStore


def test_hub_persists_and_correlates_across_organisations(tmp_path, make_event):
    store = EventStore(tmp_path / "sentinel.db")
    engine = HubEngine(store)
    assert engine.ingest(make_event("evt-hub-0001", "org-one")) == []
    clusters = engine.ingest(make_event("evt-hub-0002", "org-two", minutes=4))
    assert len(clusters) == 1
    assert len(store.list_events()) == 2
    assert store.list_incidents()[0]["organisation_count"] == 2
