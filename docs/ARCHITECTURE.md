# Architecture notes and interfaces

## Design boundaries

1. **Source adapter** — understands a vendor/source format; emits common event fields.
2. **Privacy gate** — filters/normalises shareable data before it leaves the organisation.
3. **Evidence packager** — treats metadata and attachments separately and adds provenance.
4. **Transport** — MQTT for small events/alerts; HTTP(S) for binary attachment transfer.
5. **Hub ingestion** — validates topic identity and schema, persists idempotently.
6. **Correlation engine** — deterministic cross-organisation matching, independent of AI.
7. **AI explanation worker** — optional, async and privacy-limited; cannot block ingestion.
8. **Qt/QML presentation** — dashboard reads a stable view-model contract; it does not own networking secrets.

## Event data contract

`core/schema.py` defines `SecurityEvent`, `Indicator` and `AttachmentReference`. Event IDs are unique; organisations use a stable pseudonymous slug; timestamps must include a timezone; severity/confidence describe the source alert, not an adjudicated verdict.

## Transport lanes

### MQTT event envelope

Topic: `org/<organisation_id>/events/<event_id>`

Payload: small JSON object containing `event`, `package_id` and `evidence_refs` with storage keys/hashes. No large binary payloads.

### MQTT collective warning

Topic: `org/<organisation_id>/alerts/<cluster_id>`

Payload: `type=collective_warning`, explainable cluster evidence and `requires_analyst_review=true`.

### HTTP(S) evidence upload

The development Evidence API accepts multipart upload and writes it to a local evidence directory. Production must replace this with an authenticated HTTPS/object-store adapter, quotas, malware scanning, access audit, encryption at rest and retention controls.

## QML interface contract

`DemoBridge` currently exposes `events`, `metrics`, `organisations`, `selectedEvent`, `page` and commands such as `selectEvent`, `simulateCampaign` and `resetDemo`. A future `LiveHubBridge` should preserve the same property names and signal behaviour while populating them from the hub API/MQTT subscription. QML should not need to know whether data is synthetic, local, MQTT-fed or API-fed; it may display the connection mode/status.

## Change deployment scope without rewriting the core

- SME network: each customer is a tenant; independent organisation identities and topic ACLs.
- TCS internal: organisation identity may be a business unit/branch; internal governance and existing SOC integrations apply.
- Hybrid/customer-managed: separate hub or tenant namespaces and explicit sharing policies.

Do not hard-code “Swiss national hub” into event contracts. Keep scope in deployment configuration and governance policy.
