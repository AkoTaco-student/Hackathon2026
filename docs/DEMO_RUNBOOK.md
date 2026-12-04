# Demo runbook: mapped to the jury criteria

**Setup, before judging:**
1. Run `scripts/sentinel.sh reset && scripts/sentinel.sh up`, then `scripts/member.sh`.
2. Put the Desk and a browser (or a phone over HTTPS, see README) side by side.
3. On the Desk Overview, leave "Runner also plays the expert" **unticked**. You play the expert live.

| Time | What you show | Criterion |
|---|---|---|
| 0:00 | The member app: drop the SMS screenshot (or paste the text). You see the steps live: encrypting on your device → masking personal data → reading the image and QR codes → checking against known scams. The meter reads **"Very likely a scam"**, with three reasons, one action and the official channel | Working submission → assessment (30 %) |
| 0:30 | Click 🔒 *Encrypted*. Explain the two envelopes and say plainly: the analysis service must read the content to check it (in RAM, masked, image never stored); the expert copy is end-to-end (the server cannot open it). Point out "Image deleted after the check" vs. the consent toggle | Privacy & security (15 %) |
| 0:45 | Desk → **▶ ×3**. The customs-fee wave arrives in FR / DE / IT. It becomes **Emerging** after two reports | Community (20 %) |
| 1:05 | Campaigns → **Confirm campaign & alert members**. Back in the member app, a yellow banner appears: *"Scam campaign confirmed"*. The next report with the same domain goes straight to 99 % with *"matches a campaign confirmed by TCS"* | Community loop (20 %) |
| 1:30 | Desk queue → *Can't judge yet*: the job scam has **no needle**. On the member side: "a TCS expert checks it". Mark it as a **Scam** with a reply. The member sees the expert badge and the reply. The German report with the same phone number then lands on "Very likely" with *"already confirmed as a scam by TCS experts"* | Uncertainty (25 %) + community |
| 2:05 | The marketplace scam was under-scored at **Suspicious 30 %**, and the member pressed *"This analysis seems wrong"*. Correct it to Scam 93 %. Show the **Learning** page: before → after, learned rule `marketplace_payment|-|-`. The Italian marketplace report with a *new* domain is then scored by the learned rule | Wrong assessments (25 %) |
| 2:35 | Member presses *"I gave my codes"*. An emergency plan appears in the chat, and the Desk marks the report URGENT at the top of Disputed | Uncertainty / product |
| 2:50 | Close: TCS already has the members, the trust and the assistance network. This is TCS's patrol service for digital threats. The meter never says "safe". Experts stay in the loop and every decision protects the next member | Product potential (10 %) |

**Science-fair extras:**
* `scripts/sentinel.sh attack`: 11/11 refused. Show the Security page.
* `scripts/sentinel.sh evaluate`: the per-report table (first answer → after learning).
* Decrypt a consented image on the Desk. It is lossless WebP for QR and text and lossy for photos, decoded by the C++ FFmpeg renderer.
* The QR sticker photo: the hub decodes the QR and shows where it really leads.
* The letter: a real Swiss QR-bill whose creditor does not match the brand.

**If something fails:**
* With no network or AI key, everything above still works. It uses the rules and community engine plus the template assistant.
* If the WASM encoder is not vendored, the browser falls back to canvas WebP (photos) or PNG (lossless).
