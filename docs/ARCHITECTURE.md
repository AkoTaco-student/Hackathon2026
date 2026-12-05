# Architecture

## Processes

| Process | Start | Role |
|---|---|---|
| Hub (`python -m hub.server`) | `scripts/sentinel.sh up` or `scripts/member.sh` | One asyncio process with two uvicorn listeners: the member app and API on :8080, the Desk API on :8443 (mTLS). Analysis runs on a thread pool. The Campaign Investigator runs on its own single worker |
| TCS Intelligence Desk (`python -m app.backend.main`) | `scripts/sentinel.sh up` | PySide6/QML. `DeskBridge` reads the snapshot and an SSE event stream and posts signed actions |
| Member web app | served by the hub | Static ES modules in `app/member/` with no build step |
| Scenario runner | Desk ▶ Start or `scripts/sentinel.sh scenario` | Python twin of the browser (`simulation/member_client.py`) that sends real envelopes |

## Modules

```
analysis/      Pure functions, no I/O: indicators (IBAN mod-97, URLs, phones, amounts), privacy masking,
               vision (OpenCV QR, Swiss QR-bill parser, tesseract OCR), signals, decision (meter, NEW, reasons)
hub/           service (pipeline), knowledge (campaigns, reputation, learned rules, rescoring),
               agents (Threat Analyst = Apertus 8B + TCS fine-tune; Member Assistant, Campaign Investigator = Apertus 8B),
               ai_agent (generic agent + client for OUR model server), store (SQLite),
scripts/serve_model.py  model server: one copy of Apertus 8B, adapter on ("sentinel-threat") or off ("apertus-8b"),
               OpenAI-compatible, logprobs; Mac (MPS) or cloud GPU (CUDA)
               member_api, desk_api, server, bus (SSE fan-out), views (Desk read models)
encryption/    SSEV1 envelopes, PKI issuance, identities/TLS contexts, request signing
simulation/    Pillow media generators (real QR codes and Swiss QR-bills), adaptive WebP, scenario loader,
               member client
app/member/    Web app: crypto.js (WebCrypto SSEV1), image.js (EXIF strip, classifier, WebP), meter.js, i18n.js, app.js
app/backend/   Desk: hub_session.py (Qt-free client + evidence decryption), live_bridge.py (Qt view-model)
app/qml/       Desk UI: Overview, Cases, Event stream, Campaigns, Learning, Evidence, Security (design/ tokens)
config/        decision.json (engine), official_channels.json (TCS template)
scenarios/     tcs_member_reports.json (30 reports + expert and member steps)
video_backend/ C++ FFmpeg QML module used to render the decrypted WebP evidence
```

## One report, step by step

1. **Browser.**
   * Re-render the image (drops EXIF) and classify it: a QR code (BarcodeDetector) or text/screenshot-like content → lossless WebP; a photo → lossy q80.
   * Seal `{text, link, channel, image, nonce, ts}` to the hub key.
   * With consent, also seal the image alone to the Desk key.
   * `POST /api/member/reports`.
2. **Hub `submit`.** Open the envelope in RAM, check the timestamp window and the nonce, check that the evidence recipients are exactly `{tcs-desk}`, and queue the analysis.
3. **`analyse`.**
   * Mask the text.
   * Decode the image to PNG in memory, read QR codes and Swiss QR-bills, OCR it, then mask the OCR text and the image regions.
   * `extract_signals` runs the multilingual lexicon tactics plus checks for look-alike domains, link/brand mismatch, a foreign IBAN with a Swiss brand, a QR code to an unknown domain, and a QR-bill creditor mismatch.
   * The fine-tuned Apertus (text only: masked text, text read from the picture, decoded QR) gives the first estimate and adds the tactics it recognised.
   * `Knowledge.assess` combines the community view (known indicators, campaign match, learned rules) and `decide`.
   * Then: assign the campaign → store → assistant reply → sealed `assessment` event to the member → `report` event to the Desk → investigator if the campaign just became suspected.
4. **Desk.**
   * Review: `Knowledge.expert_review` sets reputation, learns a rule, sets the final score, rescores affected reports and notifies the member.
   * Campaign decision: `Knowledge.decide_campaign` sets reputation, sends alerts to every reporting session and rescores.

## Decision engine (`analysis/decision.py`)

* **Rules risk** = noisy-OR of signal strengths (`1 − Π(1 − s)`), multiplied by dampers for official links, genuine indicators and genuine-pattern rules, clamped to [3, 99].
* **AI first** (when the model server runs): the fine-tuned model's `risk_percent` (= its P(scam) from token probabilities when it answers with a verdict) is the starting point, bounded by the rules (`ai_first` in `config/decision.json`):
  * **floor** = what hard evidence proves (look-alike domain, known scam indicator, confirmed campaign, learned rule, credential request, remote access, gift cards, safe account, changed bank details): the AI can never go below it;
  * **ceiling** = 35% only with genuine evidence (expert-confirmed legit indicator or rule, or only official links and no hard evidence);
  * text aimed at scanners ("ignore previous instructions") switches the AI off for that report; confidence under 0.35 is ignored;
  * AI and rules 45+ points apart with a floor under 30 → NEW.
* **Reliability** grows with signals, text, indicators, community evidence and AI confidence; it drops with AI–rules disagreement and low OCR confidence.
* **NEW** applies when reliability < 0.35, on sharp AI–rules disagreement, or (rules only) when the scam type is unknown, risk ≥ 30 and no known pattern matches.
* **Top 3 reasons**, ordered by contribution, plus one action from the official-channels config.
* **Look-alike domains** (`analysis/lookalike.py`): homoglyphs and digit swaps (p0st.ch, tw1nt.ch, punycode), the official domain embedded (post.ch.secure-pay.example), typos incl. swapped letters (twnit.ch), another top-level domain (twint.cc), brand words (tcs-renouvellement.example). Seen only in OCR text → a weaker signal, since the camera may have misread a genuine address.

## Image reading (`analysis/vision.py`)

Header-checked loading (40-megapixel limit, format allow-list) → page flattening for camera photos → orientation (tesseract OSD + confidence vote) → CLAHE → small-text upscaling → tesseract → checksum-proven repairs (IBAN mod-97, broken URLs) → fields (sender line, links, IBANs, phones, amounts) and mean OCR confidence. QR codes: OpenCV WeChat detector when `opencv-contrib` is installed, classic detector otherwise. `scripts/eval_ocr.py` measures field accuracy on degraded synthetic images.

Every number lives in `config/decision.json`, so tuning is a configuration change. `scripts/sentinel.sh evaluate` shows the effect on the scenario.

## APIs

Member (public, JSON; payloads are sealed):

```
GET  /api/member/config                       hub + Desk public keys, bands, retention
POST /api/member/session                      {public_key, lang} -> {session_id, token}
POST /api/member/reports                      {analysis, evidence?, consent} (X-Session-Token)
POST /api/member/reports/{id}/messages        {sealed: {text, nonce, ts}}
POST /api/member/reports/{id}/feedback        {sealed: {kind: wrong_assessment|already_paid|gave_codes}}
GET  /api/member/stream?token=                SSE: {sealed} events (history, progress, assessment,
                                              assessment_update, message, campaign_alert)
```

Desk (mTLS `tcs-desk` + signed requests):

```
GET  /api/v1/desk/snapshot                    queues, campaigns, metrics, learning, rejections, pipeline
GET  /api/v1/desk/stream                      SSE: report / campaign / rescored / message / agent / rejection
GET  /api/v1/desk/reports/{id}                full detail incl. contributions, history, messages
GET  /api/v1/desk/reports/{id}/evidence       ciphertext (SSEV1 to tcs-desk)
POST /api/v1/desk/reports/{id}/review         {verdict, risk_percent?, scam_type?, brand?, note?, reply?}
POST /api/v1/desk/reports/{id}/reply          {text}
GET  /api/v1/desk/campaigns/{id}
POST /api/v1/desk/campaigns/{id}/decision     {decision: confirm|reject, note?}
POST /api/v1/desk/campaigns/{id}/investigate
```

## Extending

* **A new impersonated organisation:** add it to `config/official_channels.json`. Detection follows from its aliases and domains.
* **A new tactic:** add a lexicon list and a signal with a reason text to `config/decision.json`, then add its name to `TACTICS` in `analysis/signals.py`.
* **A new member language:** add a block to `app/member/js/i18n.js` and the `band_text` / `reasons` entries in `decision.json`.
* **A different storage backend:** `hub/store.py` is the only module that touches SQLite.
