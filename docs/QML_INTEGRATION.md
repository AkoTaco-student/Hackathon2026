# QML dashboard and backend bridge

The dashboard is designed to be visually useful before the live backend is ready. `DemoBridge` provides synthetic events. The QML components consume a small set of properties and slots, so a live adapter can replace the source of data without rewriting the presentation.

## View-model contract

Properties:

- `events: QVariantList`
- `organisations: QVariantList`
- `metrics: QVariantMap`
- `selectedEvent: QVariantMap`
- `selectedEventId: str`
- `page: str`
- `notice: str`

Slots:

- `setPage(str)`
- `selectEvent(str)`
- `simulateCampaign()`
- `acknowledgeSelected()`
- `resetDemo()`

## Suggested live integration

Create `LiveHubBridge` with the same property and slot contract. It can poll a local FastAPI read API initially, then use MQTT subscription/WebSockets for live updates. Keep network work off the Qt GUI thread (QNetworkAccessManager, QtConcurrent or a worker QObject moved to a QThread). Emit Qt signals when new events/incidents arrive. Never block QML while waiting for the hosted AI worker.

The current UI is an overview-first prototype. Add dedicated Incidents, Organisations, Evidence and Settings pages only after TCS confirms which actors and workflows matter. The nav already sketches those destinations.
