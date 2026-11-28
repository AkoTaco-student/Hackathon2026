from core.correlation import correlate_events


def test_requires_independent_organisations(make_event):
    only_one_org = [
        make_event("evt-corr-0001", "org-one", 0),
        make_event("evt-corr-0002", "org-one", 2),
    ]
    assert correlate_events(only_one_org) == []


def test_detects_shared_indicator_across_organisations(make_event):
    events = [
        make_event("evt-corr-1001", "org-one", 0),
        make_event("evt-corr-1002", "org-two", 6),
        make_event("evt-corr-1003", "org-three", 12),
    ]
    clusters = correlate_events(events)
    assert len(clusters) == 1
    assert clusters[0]["organisation_count"] == 3
    assert len(clusters[0]["indicators"]) == 2
    assert clusters[0]["priority_score"] > 0
    assert "not confirmation" in clusters[0]["explanation"]


def test_outside_time_window_not_correlated(make_event):
    events = [
        make_event("evt-corr-2001", "org-one", 0),
        make_event("evt-corr-2002", "org-two", 120),
    ]
    assert correlate_events(events, window_minutes=45) == []
