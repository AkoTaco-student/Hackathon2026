# Lausanne Hackathon 2026: TCS challenge notes (researched 29 Nov 2026)

* Challenge: **TCS, "Building Switzerland's Collective Digital Defense"**. The public page lists only the title; the brief comes at the TCS Q&A, **Mon 30 Nov, 16:00-17:00** (online, luma.com/qa-TCS-30Nov26).
* Fri 4 Dec: challenge pitches 10:30, team forming 11:15, hacking by 12:00, expert round 1 from 14:00.
* Sat 5 Dec: pitching briefing ~09:00, expert round 2 from 09:30, **code freeze + repo submission 14:00**, science-fair judging 15:00, final pitches 16:15 (3 min pitch + 2 min Q&A), awards 17:30.
* Judging (unweighted): technical functionality and AI · user experience · **agentic depth** · originality / fun · potential and market impact (meets the challenge objectives).
* Prizes: CHF 1,000 TCS track, CHF 1,000 Public AI track, CHF 1,000 **Best use of Apertus**.
* Tools: model-agnostic, Apertus encouraged. Free Public AI Inference Utility access via the Discord coupon channel. Keep keys in `.env` (gitignored). Event keys are revoked after the hackathon.
* Teams of 3-5.

## How this prototype maps to the criteria
* *Functionality/AI:* real mTLS pipeline, deterministic correlation, and Apertus analyst agent with tools.
* *UX:* live dashboard, explainable score, timeline, evidence viewer, and AI trace.
* *Agentic depth:* the agent chooses which tools to call (timeline, related incidents, indicator history, organisation profiles) before submitting a structured assessment. The trace is shown live.
* *Market impact:* SMEs share minimum signals and get collective warnings, with a privacy-preserving and evidence-integrity design.

## Questions to ask in the Q&A
See `TCS_SCOPE_QUESTIONS.md`. Most important: are we solving cross-organisation Swiss threat sharing, or coordination inside TCS and its customers? Which data may leave an organisation? Is Apertus/Public AI acceptable for analysis?
