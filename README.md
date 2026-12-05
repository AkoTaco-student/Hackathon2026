# Swiss Sentinel · TCS Digital Assistance

A scam check for TCS members, built for the Lausanne Hackathon 2026 TCS challenge.

* **Members** use **TCS Digital Assistance**, a chat-style web app. They send a screenshot, a photo of a letter or QR code, a link or the text, and get a **Risk level** meter, the top three reasons, one action, the official channel to check, and a conversation with the Apertus assistant and TCS experts.
* **TCS experts** use the **TCS Intelligence Desk**, a Qt/QML desktop app. They work the queues of reports the engine cannot judge yet ("NEW") and reports members disputed, confirm campaigns, correct scores and reply to members. Every decision feeds the next member's answer.

The meter has four states and **never says "safe"**:

| State | Shown to the member |
|---|---|
| 0–30 % | "No indications found" |
| 30–70 % | "Suspicious" |
| 70–100 % | "Very likely a scam" |
| NEW | "Can't judge yet": no needle, no number; a TCS expert checks it and replies in the chat |

## Quick start (macOS)

```bash
scripts/setup_macos.sh        # once: brew packages, .venv, certificates, WASM encoder, C++ renderer, tests
scripts/sentinel.sh up        # hub (member app + Desk API) in the background, TCS Intelligence Desk in front
scripts/member.sh             # opens TCS Digital Assistance in the browser (http://localhost:8080)
```

To run the demo, go to the Desk's **Overview** page and press **▶ Start**. You play the TCS expert, and the runner tells you when it is your turn. Tick "Runner also plays the expert" to automate that. From the terminal, `scripts/sentinel.sh scenario --speed 3` plays the expert steps itself; add `--manual-expert` to do them in the Desk.

* **The AI runs on our side.** Apertus 8B Instruct with the TCS fine-tune (a LoRA adapter trained on 8,531 labelled
  messages) runs on our own model server, on the Mac or on a cloud GPU. No message goes to an outside AI service.
  ```bash
  hf download swiss-ai/Apertus-8B-Instruct-2509 --local-dir ./apertus-8b   # once, 16 GB
  scripts/sentinel.sh model-setup                                          # once: .venv-model + copies the adapter
  scripts/sentinel.sh model-start                                          # 1-3 min to load; then start the hub
  ```
  * **Fine-tuned model (`sentinel-threat`)**: the first risk assessment of every report. Its percentage comes from its
    own token probabilities (P(scam)); the rules then set a floor (hard evidence) and a ceiling (genuine evidence).
  * **Plain Apertus 8B (`apertus-8b`, same weights, adapter off)**: answers members' questions, the per-case analyst
    and the Campaign Investigator.
  * **Without the model server** everything still works: rules + community decide, and both apps say "AI off".
  * **Where you see it:** member app, Diagnosis card ("Checked by Apertus AI (92%) and our rules") and the violet
    "What Apertus found" box in the Diagnosis pop-up; Desk, the violet "Engine decision" box on each case, the "AI 92%"
    chip on queue cards, and "Apertus 8B · TCS" in Pipeline health.
* **Linux:** `scripts/sentinel.sh` and `scripts/member.sh` also work. Use `video_backend/build_linux.sh` for the renderer.

## Commands

| Command | What it does |
|---|---|
| `scripts/sentinel.sh up / down / status / reset` | Starts, stops or wipes the TCS backend (hub + Desk) |
| `scripts/member.sh [--url]` | Opens the member app, starting the hub first if needed |
| `scripts/sentinel.sh scenario [--speed N] [--manual-expert]` | Sends 30 multilingual member reports through the real member API |
| `scripts/sentinel.sh evaluate [--with-model]` | Offline evaluation of the engine on the scenario; `--with-model` also asks the fine-tuned Apertus and prints its own score |
| `scripts/sentinel.sh benchmark [--with-model]` | Masking, encryption and risk-assessment benchmarks; writes `docs/BENCHMARKS.md` |
| `scripts/sentinel.sh model-setup / model-start / model-stop` | Apertus 8B + TCS fine-tune server (port 8090) |
| `python scripts/eval_ocr.py` | Field accuracy of the image reader on degraded synthetic photos and screenshots |
| `scripts/sentinel.sh attack` | Replay, tamper, wrong-key and rogue-certificate attempts. All 11 must be refused |
| `python -m pytest -q` | Runs 95 tests, including Python↔browser crypto interop, HTTP end-to-end and the AI-first bounds |
| `scripts/fetch_vendor.sh` | Vendors the libwebp WebAssembly encoder for the browser (needs npm, run once) |

## How it works

```
Browser (member)                         Hub (one process, two listeners)                       TCS Intelligence Desk
────────────────                         ────────────────────────────────                       ────────────────────
strip EXIF, classify image ──┐           member API :8080 (public)        Desk API :8443 (mTLS + signed requests)
QR/text → lossless WebP      │           ┌──────────────────────────┐     ┌──────────────────────────────┐
photo   → lossy WebP q80     ├─analysis─▶│ open in RAM (hub key)    │     │ queues · campaigns · learning│◀── review, reply,
seal analysis → hub key      │ envelope  │ mask PII → OCR, QR, QR-bill│    │ evidence ciphertext only     │    confirm/reject
seal evidence → Desk key ────┴─evidence─▶│ rules + community engine │────▶│ SSE live events              │──▶ decrypt image
   (only with consent)         envelope  │ (+ Apertus agents)       │     └──────────────────────────────┘    locally (Desk key)
◀── sealed to session key ── SSE ────────│ campaigns · reputation · rules · rescoring                         
```

* **Transport is HTTP, not MQTT.** The member API is public; payloads are encrypted in the browser at the application layer (to the hub's analysis key, and the consented image copy end to end to the TCS Desk key). The Desk API needs a client certificate issued by the hackathon CA plus an ECDSA signature on every request.
* **The AI judges first; the rules bound it.** With a key, Apertus gives the first estimate; rule evidence sets a floor a scam message cannot talk it below. Without a key, the transparent rules engine decides alone. See `config/decision.json`, which contains:
  * signal strengths
  * community weights
  * NEW rules
  * multilingual lexicon
  * reasons and band texts in EN and FR
* **Community loop.**
  1. Two similar reports form an *emerging* campaign.
  2. An expert confirms it. Its IBANs, domains and phone numbers become known scam indicators.
  3. Every member who reported it gets an encrypted campaign alert.
  4. Open reports are rescored.
  5. The next member with the same indicator gets "Very likely" immediately.
* **Learning from wrong assessments.** When an expert corrects a score:
  * the indicators' reputation is updated;
  * a pattern rule is learned (scam type, brand, payment rail), which applies to new domains too;
  * the change is logged with the score before and after.
  You can watch this happen on the Desk's *Learning* page.
* **Official channels.** `config/official_channels.json` is the template for TCS to fill in. Fields left as `TODO` fall back to neutral advice. See [docs/OFFICIAL_CHANNELS.md](docs/OFFICIAL_CHANNELS.md).

## Documentation

* [docs/DEMO_RUNBOOK.md](docs/DEMO_RUNBOOK.md): pitch script mapped to the jury criteria
* [docs/SECURITY_AND_PRIVACY.md](docs/SECURITY_AND_PRIVACY.md): threat model, envelopes, retention
* [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md): modules, data model, APIs, how to extend
* [docs/OFFICIAL_CHANNELS.md](docs/OFFICIAL_CHANNELS.md): the template for TCS
* [docs/QML_INTEGRATION.md](docs/QML_INTEGRATION.md): Desk bridge contract
* [docs/VIDEO_BACKEND_CONTRACT.md](docs/VIDEO_BACKEND_CONTRACT.md): the C++ FFmpeg renderer that decodes the WebP evidence
* [docs/CHANGES.md](docs/CHANGES.md): what changed in v2

All scenario content is synthetic. It uses `.example` domains, test IBANs and phone numbers, and every image is marked "SYNTHETIC TEST SAMPLE".
