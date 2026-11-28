# Recommended MVP and demo story

## One narrow vertical slice

1. Three synthetic organisations produce events about one shared domain and IP.
2. Each event is converted into the common schema and sanitised.
3. A text log is compressed losslessly and a screenshot is encoded as a JPEG XL derivative if `cjxl` is installed.
4. Evidence is uploaded separately; the event envelope is published via MQTT.
5. The hub detects that the same indicator was reported by at least two organisations in a time window.
6. The hub sends a candidate warning to the affected organisation topics.
7. The QML view shows the events, cluster and reasons. A hosted AI worker can add a short analyst note, but only after the correlation is already formed.

## What judges should be able to verify

- The source event and its organisation/time are visible.
- The common indicator that links reports is visible.
- The correlation rule and score are explainable.
- The warning is labelled as candidate/needs review, not confirmed compromise.
- The binary evidence is uploaded separately and integrity checked.
- Compression ratios, encode times and latency can be measured.
- If the hosted AI API is unavailable, event ingest and correlation continue.

## Do not add before this works

- Full endpoint detection agent or OS kernel sensor.
- Automatic blocking/quarantine of machines.
- Large local LLM/RAG stack.
- Complex multi-region broker federation.
- Application-level cryptography before the identity/data-flow requirements are decided.
- Lossy compression of any event metadata, logs, network traces or evidentiary original.
