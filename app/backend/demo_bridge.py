from __future__ import annotations

from datetime import datetime, timezone
from PySide6.QtCore import QObject, Property, Signal, Slot


class DemoBridge(QObject):
    """Synthetic UI model. Replace/extend with a live hub adapter later."""
    changed = Signal()
    eventsChanged = Signal()
    selectedEventChanged = Signal()
    metricsChanged = Signal()
    organisationsChanged = Signal()
    pageChanged = Signal()
    noticeChanged = Signal()

    def __init__(self) -> None:
        super().__init__()
        self._page = "Overview"
        self._notice = "Synthetic scenario ready. No production telemetry is connected."
        self._organisations = [
            {"id": "alpine-tools", "name": "Alpine Tools GmbH", "short_code": "AT", "region": "ZH", "event_count": 14, "online": True},
            {"id": "lacustre-legal", "name": "Lacustre Legal SA", "short_code": "LL", "region": "VD", "event_count": 9, "online": True},
            {"id": "romandie-medical", "name": "Romandie Medical Sàrl", "short_code": "RM", "region": "GE", "event_count": 7, "online": True},
            {"id": "helvetic-fabrication", "name": "Helvetic Fabrication AG", "short_code": "HF", "region": "BE", "event_count": 4, "online": False},
        ]
        self._events = self._initial_events()
        self._selected_event_id = self._events[0]["event_id"]
        self._warnings = 2
        self._scenario_count = 0

    def _initial_events(self) -> list[dict]:
        rows = [
            {"event_id":"evt-demo-alpine", "event_type":"suspicious_outbound_connection", "primary_indicator":"secure-login-check.example", "organisation_id":"alpine-tools", "organisation_short":"Alpine Tools", "severity":"high", "time_label":"10:04:12", "sensor_type":"Firewall sensor", "summary":"Outbound TLS connection to a previously unseen authentication domain. The local sensor flagged a rare destination and unusual connection timing.", "confidence":0.83, "indicators":[{"type":"DOMAIN","value":"secure-login-check.example"},{"type":"IP","value":"203.0.113.44"}], "package_state":"2 evidence items"},
            {"event_id":"evt-demo-lacustre", "event_type":"suspicious_dns_resolution", "primary_indicator":"secure-login-check.example", "organisation_id":"lacustre-legal", "organisation_short":"Lacustre Legal", "severity":"medium", "time_label":"10:11:38", "sensor_type":"DNS monitor", "summary":"Multiple endpoints queried the same unfamiliar domain. No successful authentication is established by this event alone.", "confidence":0.69, "indicators":[{"type":"DOMAIN","value":"secure-login-check.example"},{"type":"IP","value":"203.0.113.44"}], "package_state":"1 log bundle"},
            {"event_id":"evt-demo-romandie", "event_type":"suspicious_outbound_connection", "primary_indicator":"203.0.113.44", "organisation_id":"romandie-medical", "organisation_short":"Romandie Medical", "severity":"high", "time_label":"10:16:42", "sensor_type":"Endpoint telemetry", "summary":"Endpoint telemetry observed a TLS session to an address also present in two independent reports. Correlation requires analyst review.", "confidence":0.81, "indicators":[{"type":"DOMAIN","value":"secure-login-check.example"},{"type":"IP","value":"203.0.113.44"}], "package_state":"1 screenshot preview"},
            {"event_id":"evt-demo-fabrication", "event_type":"repeated_authentication_failure", "primary_indicator":"198.51.100.72", "organisation_id":"helvetic-fabrication", "organisation_short":"Helvetic Fabrication", "severity":"low", "time_label":"09:58:05", "sensor_type":"Identity provider", "summary":"Repeated failed authentication attempts from a remote address. The signal is not currently linked to the shared domain cluster.", "confidence":0.56, "indicators":[{"type":"IP","value":"198.51.100.72"}], "package_state":"Metadata only"},
        ]
        return rows

    @Property("QVariantList", notify=eventsChanged)
    def events(self):
        return self._events

    @Property("QVariantList", notify=organisationsChanged)
    def organisations(self):
        return self._organisations

    @Property("QVariantMap", notify=metricsChanged)
    def metrics(self):
        return {
            "signals": 1284 + self._scenario_count * 3,
            "organisations": len(self._organisations),
            "clusters": 2 + (1 if self._scenario_count else 0),
            "warnings": self._warnings,
        }

    @Property(str, notify=selectedEventChanged)
    def selectedEventId(self):
        return self._selected_event_id

    @Property("QVariantMap", notify=selectedEventChanged)
    def selectedEvent(self):
        for event in self._events:
            if event["event_id"] == self._selected_event_id:
                return event
        return {}

    @Property(str, notify=pageChanged)
    def page(self):
        return self._page

    @Property(str, notify=noticeChanged)
    def notice(self):
        return self._notice

    @Slot(str)
    def setPage(self, page: str) -> None:
        self._page = page
        self.pageChanged.emit()
        self._notice = f"{page} view selected. The current package ships with an overview-first demo workspace."
        self.noticeChanged.emit()

    @Slot(str)
    def selectEvent(self, event_id: str) -> None:
        if any(event["event_id"] == event_id for event in self._events):
            self._selected_event_id = event_id
            self.selectedEventChanged.emit()

    @Slot()
    def simulateCampaign(self) -> None:
        self._scenario_count += 1
        now = datetime.now(timezone.utc).strftime("%H:%M:%S")
        event = {
            "event_id": f"evt-replay-{self._scenario_count:03d}",
            "event_type": "shared_indicator_replay_signal",
            "primary_indicator": "secure-login-check.example",
            "organisation_id": "alpine-tools",
            "organisation_short": "Alpine Tools",
            "severity": "high",
            "time_label": now,
            "sensor_type": "Scenario replay",
            "summary": "A synthetic replay signal was injected into the demo workspace. The real MQTT ingestion and correlation pipeline can be connected without changing this QML view model contract.",
            "confidence": 0.91,
            "indicators": [{"type":"DOMAIN", "value":"secure-login-check.example"}, {"type":"SHA256", "value":"demo-campaign-indicator"}],
            "package_state": "Replay event",
        }
        self._events = [event] + self._events[:9]
        self._selected_event_id = event["event_id"]
        self._warnings += 1
        self._notice = "Synthetic replay signal added. This illustrates the UI workflow only; it is not a real detection."
        self.eventsChanged.emit()
        self.selectedEventChanged.emit()
        self.metricsChanged.emit()
        self.noticeChanged.emit()

    @Slot()
    def acknowledgeSelected(self) -> None:
        self._notice = f"Analyst acknowledgement recorded locally for {self._selected_event_id}. Not synced to a production hub."
        self.noticeChanged.emit()

    @Slot()
    def resetDemo(self) -> None:
        self._events = self._initial_events()
        self._selected_event_id = self._events[0]["event_id"]
        self._warnings = 2
        self._scenario_count = 0
        self._notice = "Synthetic scenario reset."
        self.eventsChanged.emit()
        self.selectedEventChanged.emit()
        self.metricsChanged.emit()
        self.noticeChanged.emit()
