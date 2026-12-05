# v6.1 (5 Dec 2026): benchmarks

* `scripts/benchmark.py` (`scripts/sentinel.sh benchmark [--with-model]`) → `docs/BENCHMARKS.md` + `benchmarks/results/`:
  masking (600 generated + 20 hand-written messages), encryption (round trips, bit-flip tampering, wrong key, leakage,
  hub envelope policy, speed), risk assessment (52 held-out labelled messages in `benchmarks/messages_heldout.json` + the
  scenario texts; rules only / fine-tuned model alone / shipped pipeline; recall, false alarms, precision, AUC, Brier, latency).
* Masking gaps found by the benchmark and closed: names in introductions ("my name is…", "c'est…") and sign-offs, honorific
  chains ("Frau Dr."), the member's own phone number ("call me back on…"), birth dates (numeric and written out), postcodes
  inside an IBAN no longer masked. Organisation names and family words ("Hi Mum") are never masked. Free-form recall: 59 % blind → 97 % after.

# v6 (5 Dec 2026): the TCS fine-tune of Apertus 8B, on our own model server

* **Public API removed.** The AI is Apertus 8B Instruct (`swiss-ai/Apertus-8B-Instruct-2509`) with the TCS LoRA adapter (r=16, trained on 8,531 messages), served by `scripts/serve_model.py` on the Mac (Apple Silicon, MPS) or a cloud GPU (CUDA; vLLM also works). One copy of the weights serves two names: `sentinel-threat` (adapter on) for the first risk assessment, `apertus-8b` (adapter off) for member questions, the per-case analyst and the Campaign Investigator. Settings: `AI_SERVER_URL`, `AI_SERVER_TOKEN`, `AI_THREAT_MODEL`, `AI_CHAT_MODEL`, `AI_ON_SCENARIO`, `AI_AUTO_INVESTIGATE`, `AI_THREAT_PROMPT_FILE`.
* **The model's own probability.** The server returns token log-probabilities; when the model answers with a verdict, the AI's risk = P(scam) at that token. JSON with `risk_percent`, `{verdict, tactics}` and plain text are all understood (`parse_threat_output`). Text only: the image reader turns pictures into text first.
* **AI first, rules bound it (unchanged):** hard evidence sets a floor the model cannot go under; genuine evidence caps it; text aimed at scanners switches it off.
* **Member app:** the Diagnosis card says "Checked by Apertus AI (92%) and our rules" (or "Checked by our rules"); the pop-up has a violet box "What Apertus, the Swiss AI, found": its estimate, how sure it was, the signs it noticed, and whether our rules agreed, raised or limited the score.
* **Desk:** violet **Engine decision** box on each case (1 Apertus → 2 rules → 3 what the member sees, with P(scam), latency, model and adapter), "AI 92%" / "AI off" chip on queue cards, "Apertus 8B · TCS" in Pipeline health. Selecting a case shows the quick rules recommendation; ↻ asks Apertus.
* **Scripts:** `scripts/sentinel.sh model-setup | model | model-start | model-stop`, `requirements-model.txt`, `scripts/sentinel.sh evaluate --with-model` (prints the model's own score per report). `apertus-8b/`, `models/` and `.venv-model/` are git-ignored.
* Tests: 92 (the model server code runs with a fake engine; offline, token, base-model jobs, "cannot talk a hard scam down").

# v5 (4 Dec 2026): member app rebuilt as the chat from the design handoff

* **Member chat** (`app/member/`, after `design/screens/member-chat-flow-v7.html`): yellow header, wave bar with three pins (Diagnosis, Help, What's next) and update dots, pinned cards in the chat (newest is "Latest", older ones "Replaced · hh:mm"), pin pop-ups (swipe up to close, sideways for the next pin, Esc / arrow keys on desktop), SOS button, menu, close-case sheet, "Case closed" + optional "What did you do?", welcome screen with suggestion chips, My cases, "How your data is protected". Fonts, icons and logo bundled from `design/`; `js/gauge.js` is the design's meter. `js/meter.js` removed.
* **One case = one conversation**: every follow-up (text, or a new picture via `POST /api/member/reports/{id}/add`) re-assesses the same case on everything said so far. A change produces a new Diagnosis card (v2…) with "before: 62 % Suspicious". Chat context can raise the risk, never lower it; expert verdicts stand. "I entered my card number" / "I paid" count as evidence (the page asked for card details / money) and bring the Help card.
* **Close / reopen** (`kind: "close"` feedback): the member's case shows as closed; writing reopens it under the same number. An urgent case stays urgent for the experts.
* **Demo sign-in**: clearly labelled, no password; unlocks My cases (`GET /api/member/cases`, with the members-warned counter from confirmed campaigns), Call TCS and Technical help (numbers from `config/official_channels.json` → `tcs`).
* **Microphone**: on-device speech recognition only (`js/stt.js`, Chrome/Edge `processLocally`); the button is hidden where the browser would send audio to a cloud service. `Permissions-Policy` now allows the microphone for the page itself.
* **Official links only**: the What's next links come from `official_channels.json` (official URL, or the first official domain), never from the message.
* Expert review and community rescoring post a new Diagnosis card in the member's chat. The Desk conversation shows the cards readably.
* Tests: 86.

# v4 (4 Dec 2026): Expert Desk after the design handoff

The backend now supplies everything `design/screens/expert-desk-v2.html` shows, and the QML Desk follows that design.

* **Case numbers** `TCS-XXXX-XXXX` for every member case (no 0/O/1/I), shown to the member and on the Desk.
* **"What did you do?"** (member app chips + `kind: "action"` feedback, or detected in chat: "I already paid", "I entered my card"…). Paid / gave details → urgent + emergency plan. Counts feed the Overview panel. Scenario has `member_action` steps.
* **Triage priority** 0–100 (`hub/views.py:triage`, weights in `config/decision.json → triage`): member harm, engine risk, campaign, community reports, recency, low confidence. Explicitly *not* a probability. Queues: Expert / Disputed / All, sorted by priority, with URGENT / CAN'T JUDGE / DISPUTED tags and statuses Urgent · paid / Expert / Open / Closed.
* **Overview read model** (`snapshot.overview`): cases this hour vs previous, waiting/urgent/paid, campaigns, members warned, corrections this week, agreement over the last 100 reviews, correlated-activity graph, member actions, languages, incoming cases.
* **Report detail**: diagnosis versions (v1 → v2), member online / signed out, last message time, latest analyst result.
* **Per-case AI analyst** (`hub/analyst.py`, `POST /api/v1/desk/reports/{id}/analyst`): recommendation, confidence, trace and a draft reply from structured facts only. Without a key a rules recommendation; with Apertus, bounded (never "genuine" when the member paid, a hard tactic is present or the campaign is confirmed).
* **Pattern AI privacy**: `_report_for_ai` (Campaign Investigator and analyst) no longer gets the summary or OCR text; URLs reduced to hosts, e-mails to domains, IBANs to the country, phones to the prefix.
* **Uncertainty floor** (design rule): when something was found but confidence is low, risk ≥ (1 − reliability) × 50. Never lowers a score; genuine evidence and "nothing found" are exempt. Scenario still 24/24 scams, 6/6 genuine.
* **Desk QML**: tokens from `design/tokens/tokens.json` (light + dark, Ctrl+D), Roboto Slab + Nunito Sans bundled, TCS logo; 7 pages (Overview, Cases, Event stream, Campaigns, Learning, Evidence, Security); risk grey/yellow/red, never green; violet only for AI. `DeskPage.qml` replaced by `CasesPage.qml`.
* Tests: 83.

# v3 (4 Dec 2026): AI-first scoring, image reader, two image copies

* **AI first, bounded by rules** (`analysis/decision.py`, `config/decision.json` → `ai_first`): the Threat Analyst returns a risk estimate and confidence; rule evidence sets a floor it cannot go below and, only with genuine evidence, a ceiling. Prompt-injection text switches the AI off for that report; sharp AI–rules disagreement goes to an expert. No key: rules only, as before.
* **Look-alike domains** (`analysis/lookalike.py`): homoglyphs/digit swaps, embedded official domains, typos with transpositions, TLD swaps, brand words; OCR-only hits weighed lower.
* **Image reader v3** (`analysis/vision.py`): decompression-bomb guard, page flattening, orientation, contrast, small-text upscaling, IBAN/URL repair, sender line, OCR confidence. Synthetic field accuracy 31/52 → 50/52 (`scripts/eval_ocr.py`, `simulation/degrade.py`).
* **Two image copies** (`app/member/js/image.js`, `simulation/webp.py`): a sharp analysis copy (≤2800 px, never stored) and a smaller evidence copy (≤1600 px, consent only). Camera files count as photos; oversized PNG fallbacks switch to near-lossless WebP.
* **Desk**: the report page shows AI estimate vs rules, floor/ceiling, and the image reader's findings.
* **Wording**: "Encrypted" instead of "End-to-end encrypted"; only the expert copy is called end to end.
* **Launcher**: `scripts/sentinel.sh` detects a stale or foreign hub on the ports; new `start` command.
* Tests: 76 (AI-first bounds, look-alikes, bomb guard, repairs, sideways letter photo, fake-Apertus through the service).

# v2 (1 Dec 2026): TCS scam check

Moves from the SME early-warning prototype to TCS Digital Assistance (member app) plus the TCS Intelligence Desk (the existing QML dashboard, reworked).

**New**
* `app/member/`: member web app, served by the hub.
  * WebCrypto SSEV1 envelopes
  * EXIF strip
  * Adaptive WebP: lossless for QR codes and text, lossy for photos; libwebp WASM via `scripts/fetch_vendor.sh`
  * Risk meter with a no-needle NEW state
  * Chat, feedback buttons, campaign alerts
  * EN by default, FR fallback
* `analysis/`: indicators, privacy masking, OCR, QR and Swiss QR-bill reading, multilingual signals, the decision engine.
* `hub/knowledge.py`: campaigns (single → suspected → confirmed/rejected), indicator reputation, learned pattern rules, rescoring, learning log.
* `hub/agents.py`: Apertus Threat Analyst (vision), Member Assistant (with a "never safe" guard-rail), Campaign Investigator. All are optional.
* `hub/member_api.py`, `hub/desk_api.py`, `hub/server.py`, `hub/bus.py`: two HTTP listeners in one process, with SSE.
* `config/official_channels.json`: the template for TCS. `config/decision.json`: the engine configuration.
* `scenarios/tcs_member_reports.json`: 30 FR/DE/IT/EN member reports plus expert and member steps. Media generated by `simulation/media.py`.
* Scripts:
  * `scripts/member.sh`, `scripts/fetch_vendor.sh`
  * new `scripts/run_scenario.py`, `scripts/evaluate_scenario.py`, `scripts/attack_simulation.py`
* Desk pages: Overview, Desk queue, Campaigns, Learning, Security. New components: `RiskMeter`, `ReportRow`, `CampaignRow`, `BandBars`. The evidence viewer decrypts WebP with the `tcs-desk` key.
* 39 tests, including JS↔Python crypto interop, the HTTP end-to-end flow and the scenario guard-rails.

**Changed**
* MQTT is replaced by HTTP. `core/transport.py` is now the signed Desk client, including an SSE reader.
* PKI identities are now `sentinel-server`, `sentinel-hub` and `tcs-desk` (`python scripts/pki.py bootstrap`).
* `scripts/sentinel.sh` starts the hub and the Desk. There is no broker and no AI worker.
* `requirements.txt` now has Pillow, opencv-python-headless and numpy, and no longer has paho-mqtt or zstandard. OCR uses the `tesseract` binary.

**Removed**
* The MQTT broker setup (`infra/mosquitto`, docker-compose, broker scripts).
* The SME scenario, correlation engine, organisation agents (`client/`), event schema pipeline, JPEG XL/XS benchmarks and the old dashboard pages (Incidents, Events, Organisations, Evidence packages).

**Kept from v1**
* The QML fix in `OverviewPage.qml` (`topIncident`). The page is rewritten and no longer has a root ScrollView property clash.
* The signing and PKI modules, the generic tool-using agent, and the C++ FFmpeg renderer.
