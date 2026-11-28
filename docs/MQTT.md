# MQTT topics, broker and access policy

This starter uses **Eclipse Mosquitto as the MQTT broker**. It is a standard, maintained broker configured for the prototype; it is not a custom MQTT server implementation. Implementing a broker from scratch would add protocol/security work without improving the challenge prototype.

## Topic layout

| Topic | Publisher | Subscribers | Purpose |
|---|---|---|---|
| `org/<org_id>/events/<event_id>` | organisation agent | central hub | Small event envelope and evidence references |
| `org/<org_id>/alerts/<cluster_id>` | central hub | that organisation | Candidate collective warning |
| `org/<org_id>/alerts/<cluster_id>/analysis` | hosted AI worker | that organisation | Optional analyst explanation |
| `hub/analysis/requests/<cluster_id>` | central hub | AI worker | Asynchronous, sanitised analysis job |
| `hub/analysis/results/<cluster_id>` | AI worker | hub/operators | Analysis result for audit/UI integration |

## Delivery semantics

The publisher uses QoS 1 (at-least-once delivery). Duplicate event IDs are expected in a distributed system; the event store uses `event_id` as a primary key and the correlation logic should remain idempotent. Add explicit expiry, message size limits, retained-message policy and replay protection before production.

## Local development

The dev listener is TCP 1883, bound by Docker to `127.0.0.1` only. It requires one shared username/password created with `scripts/init_mqtt_dev.sh`. This identity can read/write the dev topics, so it is **not tenant isolation**. Use synthetic events only.

## Intended production identity model

- An organisation certificate's subject Common Name (CN) equals the organisation's pseudonymous ID (for example, `alpine-tools`).
- Mosquitto validates the client certificate under the configured CA, requires the certificate and maps its CN to the username.
- ACL patterns restrict that client to publishing its own event topic and reading its own alert topic.
- The dedicated `sentinel-hub` certificate can subscribe to organisation event topics and publish alert/analysis request topics.
- The separate `sentinel-ai-worker` identity can consume analysis tasks and publish results/alert explanations.

This policy is represented in `acl.production`, but must be tested with actual certificates and your exact Mosquitto version. Certificate CNs alone are not a complete organisational identity lifecycle: issue, rotate, revoke and audit certificates; use a certificate revocation list or managed identity plugin as appropriate.

## Evidence transport

Do not publish large JPEG XL/JPEG XS/log archives as one MQTT payload. Upload the already-compressed evidence to the Evidence API/object store over authenticated HTTPS, verify the SHA-256 response, and publish only the storage key and hash in the MQTT event. Add per-tenant download authorisation and short-lived URLs before real use.
