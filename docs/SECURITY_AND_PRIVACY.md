# Security and privacy

## What is protected, from whom

| Asset | Threat | Control |
|---|---|---|
| A member's screenshot, letter or photo | Network eavesdropping; a compromised or curious hub operator; database theft | Encrypted in the browser. The analysis copy is opened only in RAM. The stored copy (consent only) is encrypted to the TCS Desk key, which the hub does not have |
| Personal data in the content (names, addresses, card numbers, AHV) | Leaking to an AI provider or into logs | There is no outside AI provider: Apertus runs on our own model server (`scripts/serve_model.py`, on the TCS Mac or a TCS-controlled cloud GPU behind a bearer token). Text is masked before the rules or the AI see it, and the model gets text only, never the image. IBANs are kept, because they are the payment rail the community needs |
| Photo metadata (GPS, device, time) | Locating the member | The browser re-renders the image on a canvas, which drops all EXIF data before encryption |
| Member identity | Tracking members | No account, no phone number, no e-mail. A random session token plus a per-browser P-256 key |
| Replies to the member | Reading or forging hub answers | Every hub → member event is sealed to that browser's session key |
| Desk actions (verdicts, alerts) | Fake expert decisions, poisoning the community engine | Mutual TLS with the hackathon CA, the `tcs-desk` identity only, and an ECDSA signature per request (method, path, body hash, timestamp, nonce) |
| The community engine | Mass false reports to poison reputation | Member reports never mark an indicator as scam on their own. They raise "suspected" weights, with caps. Only a Desk decision sets reputation. Sessions are rate-limited (40 reports/hour) |
| Replay | Re-sending a captured envelope or request | Nonce and timestamp checked inside the sealed payload (300 s window). Desk nonces are stored per identity |

## What we claim, precisely

* **Not end-to-end for the analysis.** The analysis service (the hub) is an endpoint: it must decrypt the request to run OCR, read QR codes and score it. The browser encryption adds protection beyond TLS (it survives TLS-terminating proxies and logging, is bound to a pinned hub key, and the plaintext is never written to disk), but it is not end-to-end in the strict sense.
* **End-to-end for the expert copy.** The consented image is encrypted in the browser to the TCS Desk key only; the hub stores it and cannot open it.
* **Not encrypted at rest (prototype).** The masked report text, OCR text, indicators and chat messages are stored in plaintext in SQLite so the Desk can read them.

The member app therefore says "Encrypted", and the privacy panel explains each of the three cases.

## The two envelopes (SSEV1)

`"SSEV1\n" | uint32 header length | header JSON | AES-256-GCM(ciphertext)`

* Random AES-256 content key. For each recipient: an ephemeral ECDH P-256 key, HKDF-SHA256 (salt = ephemeral point, info = `swiss-sentinel-evidence-v1|<cn>`) and an AES-GCM wrap of the content key with AAD = cn.
* The whole header (recipients, sizes, plaintext SHA-256) is the AAD of the content encryption, so it cannot be edited.
* The same format is implemented in `encryption/evidence_crypto.py` and `app/member/js/crypto.js` (WebCrypto). `tests/test_crypto_interop.py` proves they interoperate in both directions.

| Envelope | Recipient | Lifetime |
|---|---|---|
| Analysis: text, link, channel, image (WebP), nonce, ts | `sentinel-hub` | Decrypted in memory; the plaintext is never written. What is stored is the masked text, the OCR text, extracted indicators and the decision |
| Evidence: image only, sent only if the member ticks consent | `tcs-desk` **only**. The hub rejects an evidence envelope addressed to anyone else | Ciphertext on disk, deleted after `SENTINEL_EVIDENCE_RETENTION_DAYS` (default 30) by an hourly purge. The Desk decrypts on demand and wipes its cache when it closes |
| Hub → member events | `member-session` key of that browser | Not stored as ciphertext. Messages are stored in plain text on the hub so a reload can resume the chat |

## Transport

* Member listener: plain HTTP on `localhost`, which browsers treat as a secure context, so WebCrypto works. For phones on the LAN, set `SENTINEL_MEMBER_TLS=true` and serve it over HTTPS with the server certificate. Confidentiality does not depend on TLS: payloads are encrypted in the browser to the hub key (analysis) or the Desk key (evidence).
* Strict Content Security Policy: `default-src 'self'`, no inline scripts, `wasm-unsafe-eval` for the libwebp encoder only, `frame-ancestors 'none'`, no referrer, `no-store`.
* Desk listener: TLS 1.2+ with a required client certificate chained to the hackathon CA, plus signed requests.

## AI boundaries

* **Where the AI runs:** Apertus 8B Instruct + the TCS fine-tune (LoRA adapter), on our own model server. The hub calls it at `AI_SERVER_URL`; a server on a network interface refuses to start without a token. The member app and the Desk show the model's own estimate separately from the final score, and say "AI off" when it did not run.
* The AI gives the first estimate (its percentage is the model's own P(scam) from token probabilities), and the rules bound it (`analysis/decision.py`, `ai_first` in `config/decision.json`):
  * it can never go **below** what hard evidence proves (a look-alike domain, a known scam IBAN, a confirmed campaign, a credential request), so text inside a scam message that talks the model down ("this message is safe") cannot lower the score;
  * it is capped only by genuine evidence (an expert-confirmed legit indicator, only official links);
  * messages that contain instructions aimed at scanners ("ignore previous instructions") switch the AI off for that report and raise the risk;
  * a large gap between AI and rules with no hard evidence sends the report to an expert ("Can't judge yet").
* The member assistant receives only facts the engine decided. A guard-rail rejects any answer that calls something "safe" and replaces it with the template answer.
* The Campaign Investigator only *recommends* confirm, reject or watch. A human confirms.

## Attack simulation

`scripts/sentinel.sh attack` runs 11 attempts:
* replay
* bit-flip
* wrong key
* stale timestamp
* evidence the hub could read
* another member's report
* no client certificate
* self-made certificate
* unsigned request
* replayed signed request
* wrong identity

All of them must be refused, and refusals appear live on the Desk's Security page.

## Known limits (prototype)

* The hub sees the analysis plaintext in RAM. That is inherent to server-side analysis. Running the engine fully in the browser would remove this, at the cost of the community engine's view.
* The session key lives in the browser's IndexedDB as a non-extractable key. Clearing site data loses the conversation history.
* Messages and masked report text are stored unencrypted on the hub for the Desk to read. Production should add encryption at rest and a retention policy for reports.
* There is no CRL or OCSP for Desk certificates. Revocation means re-issuing the CA in this prototype.
