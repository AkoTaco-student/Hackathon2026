# Swiss Sentinel — Collective Cyber Early-Warning Prototype

**A changeable, offline-first Qt/QML + Python starter for the Lausanne Hackathon 2026 TCS challenge.**

> Working hypothesis: independent organisations each see only part of a suspicious campaign. Swiss Sentinel lets them share small, structured security events and selected evidence through a common, authenticated hub. The hub correlates signals across organisations and can produce cautious collective warnings. An optional hosted AI worker explains already-correlated clusters; it is not on the critical ingestion path.

This repository is deliberately a **prototype scaffold**, not a finished SOC, endpoint detector, national platform or security certification. The scope of the TCS challenge is not yet known: the same pipeline can be configured for independent Swiss SMEs, TCS customer organisations, or branches of one enterprise after the partner briefing.

## What is ready, and what is deliberately left for you

### Implemented in this starter

- A detailed dark Qt Quick / QML operations dashboard with synthetic data and a replay button.
- A Python/QML bridge with a stable view-model contract.
- Versioned JSON event schema and parser for JSON/JSONL alerts.
- Basic privacy sanitisation for free-text summaries.
- A multimodal evidence packager with per-type handling and SHA-256 manifest entries.
- Lossless gzip and optional Zstandard compression for text/log files.
- A JPEG XL lossy screenshot adapter which calls the external `cjxl` encoder.
- A JPEG XS adapter contract which calls a future user-supplied C++ backend.
- An explainable cross-organisation indicator correlation engine.
- SQLite event / incident storage.
- Mosquitto broker configuration, local Docker Compose profile, development ACL and production mTLS template.
- MQTT event consumer and publisher flow; binary attachments travel over the separate HTTP(S) evidence path, not as giant MQTT payloads.
- An optional OpenAI-compatible hosted AI worker, configured only through backend environment variables.
- Tests for schema, sanitisation, parser, compression, correlation and packaging.

### Intentionally empty integration folders

These contain README files and `.gitkeep` markers only. Add your existing/selected implementations here when ready:

- `video_backend/` — your C++ / FFmpeg / JPEG XS / video-streaming implementation.
- `encryption/` — application-level encryption or other cryptographic integration you select.
- `certificates/` — local CA, broker and client certificates. **No private keys are included.**
- `legacy_reuse/` — selective code you decide to port from your earlier Hackatlon2026 / GreenPulse / Qt projects.

The QML dashboard runs with the built-in synthetic `DemoBridge`; it does not require these folders to be populated.

---

# 1. Why this solution could matter

A small company may have a firewall alert, another may have a DNS anomaly, and a third may see a suspicious endpoint connection. On their own, these signals may be ambiguous. When privacy-minimised observations from several independent organisations share an indicator or pattern inside a time window, the collective picture can become more useful.

The intended value is **not** to replace the organisations' local security products. It is a lightweight collective intelligence layer:

1. Local tools or a human operator identify a suspicious event.
2. A small client parses and normalises the observation.
3. The client removes or minimises information that should not be shared.
4. An event envelope and optional evidence package are sent to the hub.
5. The hub validates and correlates events across participating organisations.
6. A collective warning is returned to affected participants for verification.
7. An optional hosted model explains the cluster for a human analyst.

This is particularly relevant if the TCS challenge is about improving coordination between smaller organisations or a distributed enterprise. The exact deployment scope (national ecosystem, TCS customers, or internal TCS branches) must be clarified with TCS before committing to tenancy, governance or hosting assumptions.

## The core design principle

**Share the minimum useful signal first; make larger evidence available separately and deliberately.**

More data is not automatically better. Raw logs and full-resolution video can add bandwidth, noise, privacy exposure and retention obligations. Structured indicators and timestamps are usually much more efficient for initial correlation. Larger evidence is attached only when the receiving analyst has a reason and permission to request it.

---

# 2. End-to-end pipeline

```text
ORGANISATION / CLIENT SIDE
────────────────────────────────────────────────────────────────────
 Local firewall / EDR / DNS / identity system / human report
                         │
                         ▼
              Source-specific parser
       JSON, JSONL, vendor adapter, manual report
                         │
                         ▼
             Normalised SecurityEvent v1
       timestamp · organisation · event type · severity
       confidence · indicators · privacy state
                         │
                         ▼
                 Privacy gate
       redact obvious PII/secrets, allowlist fields,
       suppress internal network identifiers by policy
                         │
            ┌────────────┴────────────┐
            ▼                         ▼
       METADATA LANE             EVIDENCE LANE
       event.json                optional attachments
       UTF-8 JSON                ├─ text/logs → basic redaction → gzip or zstd
       lossless, readable        ├─ screenshots → JPEG XL
            │                   └─ high-frame-rate video → JPEG XS
            │                         │
            │                   SHA-256 + codec manifest
            │                         │
            │                   HTTPS evidence upload
            │                         │
            └────────────┬────────────┘
                         ▼
                   MQTT EVENT ENVELOPE
             small metadata + evidence references
               TLS / mTLS + topic-level ACL
                         │
                         ▼
CENTRAL HUB              │
─────────────────────────┴──────────────────────────────────────────
                  Mosquitto broker
                         │
                         ▼
              MQTT consumer / validator
                         │
                 ┌───────┴────────┐
                 ▼                ▼
          SQLite event store   Evidence API/storage
                 │                │
                 ▼                │
       Deterministic correlation  │
       shared indicators + time  │
       + organisation diversity  │
                 │                │
                 ▼                │
       Candidate collective alert│
                 │                │
           ┌─────┴─────┐          │
           ▼           ▼          │
      MQTT alerts   AI work queue │
           │           │          │
           │           ▼          │
           │     Hosted AI adapter (optional)
           │     sanitised cluster summary only
           │           │
           └─────┬─────┘
                 ▼
       Qt/QML operator dashboard
       incidents · event stream · organisations
       evidence references · health · analyst review
```

## Metadata and evidence are separate on purpose

The event JSON stays small, lossless and easy to inspect. It contains the time, source type, severity, a short sanitised summary and explicitly shareable indicators. It does not contain arbitrary raw log bodies or full video frames. Text/log derivatives are passed through the starter's basic redactor before compression; this reduces obvious accidental disclosure but is not complete DLP and must be reviewed before external sharing.

MQTT is the **control/event lane**. It carries the event envelope and references to evidence. The current prototype uploads compressed evidence to the Evidence API over HTTP(S), verifies the server-side SHA-256, and then publishes the MQTT event. In production, use HTTPS with authentication/authorisation (or a trusted object store with pre-signed URLs). Do not send large video files as single MQTT messages.

---

# 3. Information parsing and encoding policy

The parser converts source-specific alerts into `core/schema.py`. Do not make the central hub understand every vendor's log syntax. Create a thin adapter for each source which maps its fields into the common schema.

| Information type | Encoding / compression | Reason and caveat |
|---|---|---|
| Event metadata | UTF-8 JSON, lossless | Easy to inspect, validate, version and route. Do not lossy-compress metadata. |
| Text and logs | gzip or Zstandard, lossless | Text has repeated tokens and compresses well. gzip is ubiquitous; Zstandard is often faster and offers tunable ratios. |
| Screenshots | JPEG XL lossy derivative | Efficient still-image compression. Keep the original locally and record its hash. Text/UI screenshots may need lower distance or a lossless derivative to remain legible. |
| High-frame-rate video | JPEG XS through your C++ backend | Designed for low-latency, visually high-quality video transport/editing workflows. It is not a general-purpose compressor for arbitrary telemetry. |
| Other binary evidence | Original or an appropriate lossless/container-specific codec | Preserve evidentiary meaning; never apply a lossy image codec to logs, packet captures or arbitrary data. |

### A clarification about email encoding

Email MIME commonly uses Base64 or quoted-printable to represent binary/text content safely in a transport format. **Base64 is not compression**; it expands binary data by roughly one third before other overhead. The prototype therefore uses actual compression (gzip/Zstandard) for text/log attachments. The ZIP package itself stores the already-compressed attachments without trying to compress them again.

### Why JPEG XL and JPEG XS are separate paths

- JPEG XL is for **still images** such as screenshots, UI captures or static evidence previews. The `cjxl` adapter currently uses lossy mode with configurable distance. Smaller distance normally means higher quality/larger output.
- JPEG XS is for **low-latency video**. Its encoder is intentionally not implemented in this starter: your existing C++/FFmpeg pipeline will be placed in `video_backend/`. The agreed CLI contract is in `video_backend/README.md`.
- “High frequency” should mean high-frame-rate video here. If you mean high-frequency numerical telemetry, use a structured binary representation plus a lossless compressor, not JPEG XS.

### Forensic integrity rule

A lossy screenshot or video derivative must be labelled as a derivative/preview. The original should remain in the organisation's controlled evidence store under its retention policy. The package stores SHA-256 hashes of both the original and transmitted derivative, and identifies the codec/quality settings. A hash proves byte identity of a file; it does not prove that the source observation is true or that the capturing system was trustworthy.

---

# 4. Event contract

See `core/schema.py`. The top-level fields are:

- `schema_version`: contract version; currently `1.0`.
- `event_id`: unique identifier for idempotency.
- `organisation_id`: stable, pseudonymous organisation identifier (not a company name).
- `observed_at`: timezone-aware UTC timestamp.
- `sensor_type`, `event_type`: source and normalised event category.
- `severity`, `confidence`: source assessment, not final attack verdict.
- `summary`: short, sanitised plain-language summary.
- `indicators`: explicitly shareable IOCs such as domain, public IP, URL or hash.
- `attachments`: references and integrity metadata; not raw file bytes.
- `privacy`: records whether sanitisation happened and which policy ran.

Use `samples/events/` and `samples/logs/` to understand the expected shape. The parser accepts JSON and JSONL. Add a source-specific adapter rather than adding vendor-specific keys to the shared schema.

---

# 5. Correlation and the role of AI

The current correlation engine is intentionally deterministic and explainable:

1. Group observations by indicator type/value.
2. Require the same indicator to appear in at least two different organisations.
3. Require observations to fall within a configurable time window.
4. Compute an investigative priority score using organisation count, event confidence, severity and time proximity.
5. Create a candidate cluster with an explanation of the matching evidence.

A score of 82 is **not** an 82% probability of compromise. It is a priority score for triage. The dashboard and alerts therefore say “possible shared infrastructure” and “needs analyst review”, not “confirmed coordinated attack”.

The optional hosted AI worker runs separately from the ingest/correlation path. It can summarise a cluster, explain what it does and does not establish, and suggest safe verification steps. It must not block MQTT acknowledgements or event ingestion. By default, the AI adapter sends counts, times, event types and indicator types only. Sharing actual indicator values can be enabled explicitly with `AI_ALLOW_INDICATOR_VALUES=true` after a data policy decision. Raw logs, screenshots, packet captures, personal data and organisation names are never sent by this adapter.

The AI API is OpenAI-compatible and configured by `AI_API_BASE_URL`, `AI_API_KEY` and `AI_MODEL`. The API key must remain on the central server. This is an adapter contract, not an assertion that a particular provider has been approved by TCS or by participating companies.

---

# 6. Run the QML dashboard (no MQTT, certificates, codecs or AI required)

Requirements: Python 3.11+ and Qt 6 / PySide6. From the repository root:

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\\Scripts\\activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m app.backend.main
```

The dashboard starts with synthetic data. Click **Replay scenario** (or press `Ctrl+R`) to inject another synthetic event. Select an event row to inspect its organisation, indicators, sensor type and sanitised summary. The QML bridge is currently demo-only; it is deliberately separated from the real MQTT/hub pipeline so the visual application can be refined before the backend is plugged in.

No real organisations, active network traffic or cyber detections are represented by the demo data.

---

# 7. Run the processing pipeline locally

Install dependencies first. Generate synthetic event files:

```bash
python scripts/create_demo_data.py
```

Parse a sample JSON event into the common schema:

```bash
python scripts/parse_event.py samples/events/raw-alert.json \\
  --organisation-id alpine-tools \\
  --output var/spool/alpine-tools/event.json
```

Package an event with a text log:

```bash
python scripts/package_evidence.py var/spool/alpine-tools/event.json \\
  --output var/spool/alpine-tools/package \\
  --log samples/logs/firewall-sample.log \\
  --text-codec gzip
```

The result is a directory and sibling ZIP containing `event.json`, `manifest.json` and compressed attachment derivatives. JPEG XL requires the external `cjxl` CLI. JPEG XS requires your future C++ backend. If an encoder is not installed, the script fails clearly; it does not silently change codecs or claim a video has been encoded.

Start the development evidence API in one terminal:

```bash
uvicorn hub.evidence_api:app --host 127.0.0.1 --port 8080
```

The evidence API is **unauthenticated local development code**. Bind it to localhost only. It must be placed behind TLS and a proper authentication/authorisation layer before use beyond a trusted local prototype.

---

# 8. Run the MQTT broker and central receiver

The starter uses the maintained Eclipse Mosquitto broker rather than implementing a new MQTT protocol server.

1. Install Docker Compose and the Mosquitto `mosquitto_passwd` utility.
2. Create a local development password:

```bash
scripts/init_mqtt_dev.sh
```

3. Export the same credentials in the terminals running publisher and subscriber:

```bash
export SENTINEL_MQTT_USERNAME=sentinel-dev
export SENTINEL_MQTT_PASSWORD='your-local-development-password'
```

4. Start the broker (published on localhost only):

```bash
docker compose --profile mqtt up -d mosquitto
```

5. Start the central event consumer:

```bash
python -m hub.mqtt_consumer
```

6. Publish a package after running the evidence API:

```bash
python scripts/publish_package.py var/spool/alpine-tools/package
```

For a full synthetic three-organisation MQTT replay (no attachments required):

```bash
python scripts/create_demo_data.py
python scripts/replay_mqtt_scenario.py --interval 1.5
```

The publisher uploads each binary derivative first, checks the returned SHA-256, and then publishes a small JSON envelope to `org/<organisation_id>/events/<event_id>`. The hub subscribes to `org/+/events/#`, validates and sanitises the event again, stores it in SQLite, runs cross-organisation correlation, and publishes alerts to participating organisations' alert topics. Candidate clusters are also put on a separate hosted-AI work topic.

The dev broker uses one shared local account and is deliberately **not tenant-isolated**. It is only for local development and synthetic data.

## Production Mosquitto template

`infra/mosquitto/mosquitto.production.conf` and `acl.production` show the intended mTLS pattern:

- broker validates a client certificate against a trusted CA;
- `require_certificate true` and `allow_anonymous false`;
- certificate subject CN maps to MQTT username;
- an organisation can publish only to its own `org/<CN>/events/#` topic and read its own `org/<CN>/alerts/#` topic;
- the hub has a dedicated certificate identity and cross-organisation read/alert-write permissions.

The CA, broker keypair, organisation certificates, revocation process and certificate issuance policy are not included. Put material in `certificates/` only after deciding how identities are provisioned and revoked. Never commit private keys.

---

# 9. Configure a hosted AI provider (optional)

Set these on the **hub worker host only**:

```bash
export AI_API_BASE_URL='https://your-approved-provider.example/v1'
export AI_API_KEY='...'
export AI_MODEL='your-approved-model'
export AI_TIMEOUT_SECONDS=25
# Default false: share indicator types and counts only.
export AI_ALLOW_INDICATOR_VALUES=false
```

Run:

```bash
python -m hub.ai_worker
```

The AI worker subscribes to the analysis request topic and publishes an analyst note to the result topic. Configure the broker ACL for the worker identity before using the production profile. Confirm with TCS what data may leave the hub, what provider/region is allowed, and whether prompts/outputs are retained. Never put the key in QML, a client, a checked-in file or an event package.

---

# 10. Replaceable project structure

```text
app/qml/                 detailed Qt Quick dashboard and components
app/backend/             QML view-model bridge (demo now, live adapter later)
core/                    shared event contract, sanitisation, codecs, correlation
client/                  source parser and evidence packager
hub/                     MQTT ingest, SQLite, evidence API, optional hosted AI worker
infra/mosquitto/         dev and mTLS production broker configuration
scripts/                 setup, parse, package, publish and replay helpers
video_backend/           EMPTY: add your C++/FFmpeg/JPEG XS backend here
encryption/              EMPTY: add application-level cryptographic integration here
certificates/            EMPTY: no certificates/private keys are shipped
legacy_reuse/            EMPTY: selectively add code from previous projects
samples/                 synthetic JSON, logs and codec test inputs
var/                     local spool/database/evidence store (ignored by Git)
docs/                    architecture, policy, challenge and integration notes
tests/                   unit tests; no network credentials required
```

---

# 11. Known limitations and responsible use

- This starter does not detect attacks from raw network traffic. It receives alerts produced by local systems or synthetic replay.
- Regex sanitisation is not a complete DLP solution. Review the source payload before sharing; add organisation-specific allowlists and privacy review.
- The current correlation algorithm is a simple prototype, not a threat-intelligence verdict or statistically calibrated model.
- The local development broker uses a shared username/password and no TLS. Do not expose it to a network.
- The production broker configuration is a template; certificates and topic ACLs must be tested per organisation.
- The local Evidence API has no authentication and no retention policy. It is only for a localhost demo.
- The AI adapter is optional, asynchronous and privacy-limited, but still requires a provider/data-processing approval.
- JPEG XL lossy screenshots are derivative evidence. Retain originals locally and check text legibility.
- JPEG XS output is not implemented until your C++ backend is added. Do not call a raw video file JPEG XS.
- No client auto-detection agent, endpoint integration, SIEM connector, revocation service, HA broker cluster, production database or deployment automation is included.
- Avoid sharing personal data, customer records, credentials, internal hostnames or unrestricted packet captures in a hackathon demo.

See `docs/SECURITY_AND_PRIVACY.md`, `docs/CODEC_POLICY.md` and `docs/TCS_SCOPE_QUESTIONS.md` before expanding the prototype.

## Further reading on codecs and transport

The codec adapter rationale and relevant standards references are collected in [`docs/CODEC_POLICY.md`](docs/CODEC_POLICY.md). In particular, the project treats JPEG XL as an optional still-image derivative, JPEG XS as an optional low-latency video derivative, and lossless compression as the default for text/log evidence. JPEG AI is an optional research comparison, not a required implementation.
