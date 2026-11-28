# Security, trust and privacy boundaries

## Data classification before sharing

Default to a compact, sanitised event: event type, time window, severity, confidence and selected external indicators. Do not automatically share raw employee names, email addresses, internal IPs, hostnames, usernames, credentials, full packet captures, unrestricted screenshots or customer data.

The current `core/sanitise.py` is only a demonstrator. Regular expressions detect a few common patterns; they do not replace source-specific allowlists, DLP, a human approval step or a legal/privacy review.

## Transport security

- Local developer broker: localhost-only, shared dev credentials, no TLS. Use only synthetic data.
- Production target: TLS server authentication plus mutual TLS client certificates, `require_certificate true`, `allow_anonymous false`, identity-to-topic ACLs and certificate revocation/rotation.
- Keep private keys out of Git. No certificates are included.
- MQTT QoS 1 means at-least-once delivery: consumers must be idempotent by `event_id` and tolerate duplicates.

## Encryption at rest and application-level encryption

The starter does not implement application-layer encryption. Add your selected design in `encryption/`. TLS protects a connection; it does not automatically protect data in the broker's persistence, database, logs or evidence store. Add encryption at rest and access control appropriate to the deployment. If you need the broker itself to be unable to read payloads, use application-level encryption and decide how the hub receives authorised decryption capability.

## Hosted AI boundary

The optional hosted AI worker is separate from the ingest path. It receives cluster aggregates, not raw evidence. By default, indicator values are omitted. The operator must approve provider, region, retention, training policy, DPA, key management and data categories before enabling it. Do not send secrets or personal data.

## Evidence handling

Originals remain under the local organisation's control by default. The transmitted derivative has its own hash; the manifest also records the original hash and says that the original is retained locally. Keep an audit trail of collection time, source system, operator/agent and any transformation. Lossy screenshots/video are marked as previews.

## Threats to consider before real deployment

- forged or compromised client identities;
- malicious or malformed event payloads;
- replay, duplicate or out-of-order event delivery;
- poisoned indicators and false-report campaigns;
- cross-tenant data disclosure;
- malicious attachments and parser vulnerabilities;
- AI prompt injection contained in untrusted log/document text;
- retention and discovery obligations;
- denial-of-service via oversized evidence or event floods;
- correlation false positives and reputational damage.

A candidate cluster should remain a triage signal until validated by an analyst or local security process.
